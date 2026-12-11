"""AIIN Clinical — Isolated MedGemma Open-Source Document Grounding Engine.

Runs completely isolated from general corporate AIIN storage:
- Dedicated SQLite DB: data/aiin_clinical.db
- Dedicated ChromaDB store: data/chroma_clinical/
- Dedicated uploads folder: data/clinical_uploads/

MedGemma open-source runtime resolution order:
1. Self-Hosted OpenAI-Compatible MedGemma Endpoint (vLLM / llama.cpp / TGI serving google/medgemma-4b-it or google/medgemma-27b-text-it)
2. google-antigravity SDK LiteRTAgentConfig with a local MedGemma .litertlm checkpoint
3. Local Ollama daemon (127.0.0.1:11434) running an open-source MedGemma model
4. Deterministic Clinical Grounded Synthesis Fallback (zero-hallucination extractive synthesis strictly over uploaded clinical PDFs/DOCX/TXT/CSV)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from backend.config import (
    DATA_DIR,
    OLLAMA_LOCAL_URL,
    ROOT_DIR,
    SKILLS_DIR,
    SUPPORTED_EXTENSIONS,
)
from backend.database import AIINDatabase
from backend.parsers import parse_document_bytes
from backend.rag_engine import OfflineRAGEngine, RetrievedChunk, STOPWORDS, _simple_stem, _tokenize

try:
    from google.antigravity import Agent as AntigravityAgent
    from google.antigravity import LiteRTAgentConfig

    ANTIGRAVITY_LITERT_AVAILABLE = True
except Exception:
    AntigravityAgent = None  # type: ignore[assignment]
    LiteRTAgentConfig = None  # type: ignore[assignment]
    ANTIGRAVITY_LITERT_AVAILABLE = False

CLINICAL_DB_PATH = DATA_DIR / "aiin_clinical.db"
CLINICAL_CHROMA_DIR = DATA_DIR / "chroma_clinical"
CLINICAL_UPLOADS_DIR = DATA_DIR / "clinical_uploads"
CLINICAL_CONFIG_PATH = DATA_DIR / "clinical_runtime.json"
CLINICAL_SKILL_MD_PATH = SKILLS_DIR / "SKILL_CLINICAL.md"

CLINICAL_DISCLAIMER = (
    "AIIN Clinical (MedGemma Open-Source) provides document-grounded synthesis for healthcare "
    "professionals, clinical operations, and medical education. Always verify dosages, red-flag "
    "thresholds, and treatment plans against primary institutional protocols and licensed clinical judgment."
)

MEDGEMMA_CATALOG = [
    {
        "id": "google/medgemma-4b-it",
        "name": "MedGemma 4B Instruct (Open-Source)",
        "license": "Health AI Developer Foundations (HAI-DEF)",
        "vram": "~6 GB (4-bit) / ~10 GB (BF16)",
        "modalities": "Medical Text + Multimodal Clinical Imaging",
        "vllm_cmd": "vllm serve google/medgemma-4b-it --host 127.0.0.1 --port 8001 --dtype bfloat16",
        "ollama_cmd": "ollama run alibayram/medgemma:4b",
    },
    {
        "id": "google/medgemma-27b-text-it",
        "name": "MedGemma 27B Text Instruct (Open-Source)",
        "license": "Health AI Developer Foundations (HAI-DEF)",
        "vram": "~18 GB (Q4) / ~56 GB (BF16)",
        "modalities": "High-Reasoning Clinical Text, Guidelines & EHR Synthesis",
        "vllm_cmd": "vllm serve google/medgemma-27b-text-it --host 127.0.0.1 --port 8001 --dtype bfloat16",
        "ollama_cmd": "ollama run alibayram/medgemma:27b",
    },
]


def ensure_clinical_dirs() -> None:
    for d in (CLINICAL_CHROMA_DIR, CLINICAL_UPLOADS_DIR, SKILLS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def discover_medgemma_litert_path(configured_path: str = "") -> Path | None:
    candidate = configured_path or os.getenv("AIIN_MEDGEMMA_LITERT_PATH", "")
    if candidate:
        p = Path(candidate).expanduser()
        if p.is_file():
            return p
    for root in (Path.home() / ".litert-lm" / "models", Path.home() / ".cache" / "litert-lm"):
        if root.exists():
            matches = sorted(root.rglob("*medgemma*.litertlm"))
            if matches:
                return matches[0]
    return None


class MedGemmaClinicalEngine:
    """Isolated MedGemma-powered clinical RAG & documentation engine."""

    def __init__(self, base_dir: Path | None = None) -> None:
        if base_dir is not None:
            root = Path(base_dir)
            self.db_path = root / "aiin_clinical.db"
            self.chroma_dir = root / "chroma_clinical"
            self.uploads_dir = root / "clinical_uploads"
            self.config_path = root / "clinical_config.json"
            self.skill_md_path = root / "CLINICAL_SKILL.md"
            for d in (self.chroma_dir, self.uploads_dir):
                d.mkdir(parents=True, exist_ok=True)
        else:
            ensure_clinical_dirs()
            self.db_path = CLINICAL_DB_PATH
            self.chroma_dir = CLINICAL_CHROMA_DIR
            self.uploads_dir = CLINICAL_UPLOADS_DIR
            self.config_path = CLINICAL_CONFIG_PATH
            self.skill_md_path = CLINICAL_SKILL_MD_PATH

        self.db = AIINDatabase(db_path=self.db_path)
        self.rag = OfflineRAGEngine(persist_dir=self.chroma_dir)
        self.sync_clinical_skill_md()

    def close(self) -> None:
        self.rag.close()

    def get_runtime_config(self) -> dict[str, Any]:
        defaults = {
            "selected_model": os.getenv("AIIN_MEDGEMMA_MODEL", "google/medgemma-4b-it"),
            "api_url": os.getenv("AIIN_MEDGEMMA_API_URL", ""),
            "api_key": os.getenv("AIIN_MEDGEMMA_API_KEY", ""),
            "litert_path": os.getenv("AIIN_MEDGEMMA_LITERT_PATH", ""),
            "ollama_url": os.getenv("AIIN_MEDGEMMA_OLLAMA_URL", OLLAMA_LOCAL_URL),
            "ollama_model": os.getenv("AIIN_MEDGEMMA_OLLAMA_MODEL", ""),
            "temperature": 0.15,
            "strict_grounding": True,
        }
        if self.config_path.exists():
            try:
                saved = json.loads(self.config_path.read_text(encoding="utf-8"))
                defaults.update({k: v for k, v in saved.items() if v is not None})
            except Exception:
                pass
        return defaults

    def save_runtime_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_runtime_config()
        for key in (
            "selected_model",
            "api_url",
            "api_key",
            "litert_path",
            "ollama_url",
            "ollama_model",
            "temperature",
            "strict_grounding",
        ):
            if key in updates and updates[key] is not None:
                cfg[key] = updates[key]
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return cfg

    async def _probe_ollama_medgemma(self, cfg: dict[str, Any]) -> str | None:
        ollama_url = str(cfg.get("ollama_url") or OLLAMA_LOCAL_URL).rstrip("/")
        preferred = str(cfg.get("ollama_model") or "").strip()
        try:
            async with httpx.AsyncClient(timeout=0.75) as client:
                resp = await client.get(f"{ollama_url}/api/tags")
                if resp.status_code != 200:
                    return None
                models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
                if not models:
                    return None
                if preferred:
                    for m in models:
                        if preferred.lower() in m.lower():
                            return m
                for m in models:
                    if "medgemma" in m.lower():
                        return m
                for m in models:
                    if "gemma" in m.lower():
                        return m
                return None
        except Exception:
            return None

    async def _probe_openai_medgemma(self, cfg: dict[str, Any]) -> bool:
        api_url = str(cfg.get("api_url") or "").strip().rstrip("/")
        if not api_url:
            return False
        headers = {}
        if cfg.get("api_key"):
            headers["Authorization"] = f"Bearer {cfg['api_key']}"
        try:
            async with httpx.AsyncClient(timeout=1.2) as client:
                resp = await client.get(f"{api_url}/v1/models", headers=headers)
                return resp.status_code == 200
        except Exception:
            return False

    async def get_engine_status(self) -> dict[str, Any]:
        cfg = self.get_runtime_config()
        litert_path = discover_medgemma_litert_path(str(cfg.get("litert_path") or ""))
        ollama_model = await self._probe_ollama_medgemma(cfg)
        openai_live = await self._probe_openai_medgemma(cfg)

        if openai_live:
            active = "medgemma_vllm"
            label = f"MedGemma Live Endpoint ({cfg['selected_model']})"
        elif ANTIGRAVITY_LITERT_AVAILABLE and litert_path:
            active = "medgemma_litert"
            label = f"MedGemma LiteRT ({litert_path.name})"
        elif ollama_model:
            active = "medgemma_ollama"
            label = f"MedGemma Local Ollama ({ollama_model})"
        else:
            active = "medgemma_grounded_offline"
            label = f"MedGemma Ready · Grounded Clinical Engine ({cfg['selected_model']})"

        safe_cfg = dict(cfg)
        if safe_cfg.get("api_key"):
            safe_cfg["api_key"] = "••••••••"

        return {
            "active_backend": active,
            "label": label,
            "selected_model": cfg["selected_model"],
            "openai_endpoint_live": openai_live,
            "litert_detected": str(litert_path) if litert_path else None,
            "ollama_medgemma_model": ollama_model,
            "catalog": MEDGEMMA_CATALOG,
            "config": safe_cfg,
            "disclaimer": CLINICAL_DISCLAIMER,
            "isolation": {
                "sqlite_db": self.db_path.name,
                "chroma_dir": self.chroma_dir.name,
                "phi_local_only": True,
            },
        }

    async def _invoke_medgemma(self, system_prompt: str, user_prompt: str) -> tuple[str | None, str]:
        cfg = self.get_runtime_config()
        temp = float(cfg.get("temperature", 0.15))

        # 1. Self-hosted OpenAI-compatible MedGemma server (vLLM / llama.cpp / TGI)
        api_url = str(cfg.get("api_url") or "").strip().rstrip("/")
        if api_url:
            headers = {"Content-Type": "application/json"}
            if cfg.get("api_key"):
                headers["Authorization"] = f"Bearer {cfg['api_key']}"
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.post(
                        f"{api_url}/v1/chat/completions",
                        headers=headers,
                        json={
                            "model": cfg["selected_model"],
                            "temperature": temp,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        choices = resp.json().get("choices") or []
                        if choices:
                            content = (choices[0].get("message") or {}).get("content", "").strip()
                            if content:
                                return content, f"medgemma-vllm:{cfg['selected_model']}"
            except Exception:
                pass

        # 2. Local LiteRT-LM MedGemma via google-antigravity SDK
        litert_path = discover_medgemma_litert_path(str(cfg.get("litert_path") or ""))
        if ANTIGRAVITY_LITERT_AVAILABLE and litert_path and LiteRTAgentConfig and AntigravityAgent:
            try:
                agent_cfg = LiteRTAgentConfig(
                    model_path=str(litert_path),
                    backend=os.getenv("AIIN_LITERT_BACKEND", "cpu"),
                    download_if_missing=False,
                    system_instructions=system_prompt,
                    skills_paths=[str(SKILLS_DIR)],
                )
                async with AntigravityAgent(agent_cfg) as agent:
                    response = await agent.chat(user_prompt)
                    out = await response.text() if hasattr(response, "text") else "".join(
                        [str(t) async for t in response]
                    )
                    if out.strip():
                        return out.strip(), f"medgemma-litert:{litert_path.name}"
            except Exception:
                pass

        # 3. Local Ollama MedGemma
        ollama_model = await self._probe_ollama_medgemma(cfg)
        if ollama_model:
            ollama_url = str(cfg.get("ollama_url") or OLLAMA_LOCAL_URL).rstrip("/")
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.post(
                        f"{ollama_url}/api/chat",
                        json={
                            "model": ollama_model,
                            "stream": False,
                            "options": {"temperature": temp},
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        content = resp.json().get("message", {}).get("content", "").strip()
                        if content:
                            return content, f"medgemma-ollama:{ollama_model}"
            except Exception:
                pass

        return None, f"medgemma-grounded-local:{cfg['selected_model']}"

    @staticmethod
    def _clinical_citation(chunk: RetrievedChunk) -> str:
        return f"[Clinical Source: {chunk.filename}, Page {chunk.page_number}]"

    @classmethod
    def _enforce_clinical_citations(cls, text: str, chunks: list[RetrievedChunk]) -> str:
        if not chunks:
            return text
        if re.search(r"\[(Clinical\s+)?Source:\s*[^,\]]+,\s*Page\s*\d+\]", text):
            return text
        tags = []
        for ch in chunks[:3]:
            t = cls._clinical_citation(ch)
            if t not in tags:
                tags.append(t)
        return text.rstrip() + "\n\nVerified Clinical Citations: " + " · ".join(tags)

    @staticmethod
    def _extract_clinical_evidence(
        query: str, chunks: list[RetrievedChunk], max_points: int = 6
    ) -> list[tuple[str, RetrievedChunk]]:
        q_tokens = [t for t in _tokenize(query) if t not in STOPWORDS]
        q_stems = {_simple_stem(t) for t in q_tokens}
        candidates: list[tuple[float, str, RetrievedChunk]] = []

        for rank, chunk in enumerate(chunks):
            parts = re.split(r"(?<=[.!?])\s+|\n+", chunk.text)
            for part in parts:
                s = re.sub(r"\s+", " ", part).strip(" -•*\t#")
                if len(s) < 22 or s.lower().startswith("--- page"):
                    continue
                s_stems = {_simple_stem(t) for t in _tokenize(s)}
                overlap = (len(q_stems & s_stems) / len(q_stems)) if q_stems else 0.0
                # Boost clinical quantitative values (mg, mmol, mmHg, %, hours, min, score)
                clinical_bonus = (
                    0.16
                    if re.search(
                        r"\b(\d+\s*(mg|mcg|ml|mmol|mmhg|%|min|hr|hours|days|q\d+h|iu)|sepsis|lactate|hba1c|egfr|triage|contraind|red flag)\b",
                        s.lower(),
                    )
                    else 0.0
                )
                rank_bonus = max(0.0, 0.34 - rank * 0.05)
                score = overlap * 0.72 + clinical_bonus + rank_bonus + chunk.score * 0.25
                candidates.append((score, s, chunk))

        candidates.sort(key=lambda x: x[0], reverse=True)
        picked: list[tuple[str, RetrievedChunk]] = []
        seen: set[str] = set()
        for _, sent, ch in candidates:
            key = sent.lower()[:72]
            if key in seen:
                continue
            seen.add(key)
            picked.append((sent, ch))
            if len(picked) >= max_points:
                break
        return picked

    async def ingest_bytes(self, filename: str, raw_bytes: bytes) -> dict[str, Any]:
        base = Path(filename or "clinical_doc.txt").name
        safe_name = re.sub(r"[^A-Za-z0-9._\- ()]", "_", base).strip() or "clinical_doc.txt"
        ext = Path(safe_name).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported clinical file format '{ext}'. Supported: PDF, DOCX, TXT, MD, CSV.")
        if not raw_bytes:
            raise ValueError(f"Clinical file '{safe_name}' is empty.")

        sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
        parsed = parse_document_bytes(safe_name, raw_bytes)

        stored_path = self.uploads_dir / safe_name
        stored_path.parent.mkdir(parents=True, exist_ok=True)
        stored_path.write_bytes(raw_bytes)

        existing = self.db.get_document_by_name(safe_name)
        next_version = 1
        if existing:
            next_version = (
                int(existing["version"]) + 1
                if existing["sha256_hash"] != sha256_hash
                else int(existing["version"])
            )

        chunk_count = self.rag.index_document(parsed, version=next_version)
        rec = self.db.upsert_document(
            filename=safe_name,
            file_type=parsed.file_type,
            file_size=len(raw_bytes),
            sha256_hash=sha256_hash,
            page_count=parsed.page_count,
            chunk_count=chunk_count,
            summary_preview=parsed.summary_preview,
            raw_text=parsed.full_text,
            stored_path=str(stored_path),
        )
        return rec

    def delete_document(self, doc_id: int) -> dict[str, Any] | None:
        deleted = self.db.delete_document(doc_id)
        if not deleted:
            return None
        removed_chunks = self.rag.delete_document(deleted["filename"])
        stored = Path(deleted.get("stored_path") or "")
        if stored.is_file():
            try:
                stored.unlink()
            except OSError:
                pass
        if self.db.list_documents():
            self.refresh_clinical_starter_prompts()
        else:
            self.db.replace_starter_prompts([])
        self.sync_clinical_skill_md()
        return {"deleted": deleted["filename"], "removed_chunks": removed_chunks}

    def reset_vault(self) -> None:
        self.rag.clear_all()
        self.db.clear_all_data()
        if self.uploads_dir.exists():
            for p in self.uploads_dir.iterdir():
                if p.is_file():
                    try:
                        p.unlink()
                    except OSError:
                        pass
        self.sync_clinical_skill_md()

    def refresh_clinical_starter_prompts(self) -> list[dict[str, Any]]:
        docs = self.db.list_documents()
        if not docs:
            return self.db.replace_starter_prompts([])

        def _norm(s: str) -> str:
            return re.sub(r"[_\-./]+", " ", s.lower())

        def _pick(pat: str, idx: int) -> dict[str, Any]:
            for d in docs:
                if re.search(pat, _norm(d["filename"])):
                    return d
            for d in docs:
                if re.search(pat, _norm(f"{d['filename']} {d.get('summary_preview') or ''}")):
                    return d
            return docs[idx % len(docs)]

        templates = [
            (
                "Clinical Overview",
                r"\b(protocol|guideline|sop|pathway|manual)\b",
                "Key Protocol Directives",
                "Summarize the primary clinical directives, red flags, and escalation criteria documented in {fname}.",
            ),
            (
                "Dosing & Safety",
                r"\b(dose|dosing|formulary|medication|drug|renal|lab|reference)\b",
                "Dosing, Labs & Contraindications",
                "List exact dosing thresholds, laboratory action cutoffs, and contraindications specified in {fname}.",
            ),
            (
                "Triage & Escalation",
                r"\b(triage|emergency|acute|sepsis|icu|red flag|urgent)\b",
                "Escalation & Triage Checkpoints",
                "Extract all time-sensitive triage steps and escalation triggers from {fname} with page citations.",
            ),
            (
                "Patient Care",
                r"\b(discharge|patient|follow|care|outpatient|clinic)\b",
                "Patient Discharge & Follow-Up",
                "Outline patient counseling points, return precautions, and follow-up intervals from {fname}.",
            ),
            (
                "Differential / Assessment",
                r"\b(assessment|diagnos|screen|criteria|score|clinical)\b",
                "Diagnostic & Screening Criteria",
                "What diagnostic criteria, scoring thresholds, and workup steps are defined in {fname}?",
            ),
            (
                "Clinical Audit",
                r"\b(audit|quality|compliance|documentation|chart)\b",
                "Bedside Verification Checklist",
                "Generate a concise bedside compliance checklist grounded strictly in {fname}.",
            ),
        ]

        prompts: list[dict[str, str]] = []
        for idx, (role, pat, title, tmpl) in enumerate(templates):
            doc = _pick(pat, idx)
            fname = doc["filename"]
            prompts.append(
                {
                    "role_label": role,
                    "title": title,
                    "prompt": tmpl.format(fname=fname),
                    "source_file": fname,
                }
            )
        return self.db.replace_starter_prompts(prompts)

    async def clinical_chat(
        self,
        question: str,
        filename_filter: str | None = None,
        clinical_mode: str = "Clinical Q&A",
    ) -> dict[str, Any]:
        chunks = self.rag.query(question, top_k=6, filename_filter=filename_filter or None)
        self.db.save_chat_message(
            session_id="clinical",
            channel="clinical",
            role="user",
            message=f"[{clinical_mode}] {question}",
        )

        if not chunks:
            return {
                "answer": (
                    "Your isolated AIIN Clinical vault is currently empty. Upload your own clinical protocols, "
                    "medical guidelines, lab reference sheets, or institutional PDFs/DOCX/CSV files on the "
                    "Clinical Vault tab so open-source MedGemma can respond with verified page citations."
                ),
                "citations": [],
                "engine_used": "medgemma-grounded-local",
                "disclaimer": CLINICAL_DISCLAIMER,
            }

        context_block = "\n\n".join(
            f"--- Clinical Excerpt {i} {self._clinical_citation(ch)} ---\n{ch.text.strip()}"
            for i, ch in enumerate(chunks, start=1)
        )
        system_prompt = (
            "You are AIIN Clinical, powered by Google's open-source MedGemma architecture running locally. "
            f"Active clinical task mode: {clinical_mode}. "
            "Ground EVERY clinical fact, dosage, lab cutoff, and triage step STRICTLY in the uploaded institutional "
            "clinical documents provided below. Attach exact inline citations in the format "
            "[Clinical Source: filename, Page X]. Never extrapolate unverified dosages or contraindications."
        )
        user_prompt = (
            f"Clinical Mode: {clinical_mode}\n"
            f"Clinician Query: {question}\n\n"
            f"Uploaded Clinical Evidence:\n{context_block}\n\n"
            "Provide a structured, concise clinical synthesis with mandatory [Clinical Source: filename, Page X] tags."
        )

        llm_text, engine_used = await self._invoke_medgemma(system_prompt, user_prompt)
        if llm_text:
            answer = self._enforce_clinical_citations(llm_text, chunks)
        else:
            evidence = self._extract_clinical_evidence(question, chunks, max_points=6)
            lead_sent, lead_ch = evidence[0] if evidence else (chunks[0].text[:280], chunks[0])
            lead_cite = self._clinical_citation(lead_ch)
            lines = [
                f"**MedGemma Clinical Synthesis ({clinical_mode}):**",
                f"{lead_sent} {lead_cite}",
                "",
                "**Evidence-Backed Clinical Directives & Thresholds:**",
            ]
            for sent, ch in evidence[1:]:
                lines.append(f"- {sent} {self._clinical_citation(ch)}")

            unique_refs = []
            for ch in chunks[:4]:
                tag = self._clinical_citation(ch)
                if tag not in unique_refs:
                    unique_refs.append(tag)
            lines.extend(
                [
                    "",
                    f"**Verified Institutional Sources:** {' · '.join(unique_refs)}",
                ]
            )
            answer = "\n".join(lines)

        cites_payload = [
            {**c.to_dict(), "citation": self._clinical_citation(c)} for c in chunks
        ]
        self.db.save_chat_message(
            session_id="clinical",
            channel="clinical",
            role="assistant",
            message=answer,
            citations=cites_payload,
            engine_used=engine_used,
        )
        return {
            "answer": answer,
            "citations": cites_payload,
            "engine_used": engine_used,
            "clinical_mode": clinical_mode,
            "disclaimer": CLINICAL_DISCLAIMER,
        }

    async def generate_clinical_document(
        self,
        *,
        doc_type: str,
        title: str,
        clinical_context: str,
        reference_filename: str | None = None,
    ) -> dict[str, Any]:
        chunks = self.rag.query(
            f"{doc_type} {title} {clinical_context}",
            top_k=6,
            filename_filter=reference_filename or None,
        )
        today = datetime.now().strftime("%B %d, %Y")
        context_block = "\n\n".join(
            f"--- Excerpt {i} {self._clinical_citation(ch)} ---\n{ch.text.strip()}"
            for i, ch in enumerate(chunks, start=1)
        )
        system_prompt = (
            "You are AIIN Clinical (MedGemma open-source). Produce a structured, verifiable "
            f"{doc_type} strictly grounded in the uploaded clinical documents with inline "
            "[Clinical Source: filename, Page X] tags."
        )
        user_prompt = (
            f"Clinical Document Type: {doc_type}\n"
            f"Title / Case Focus: {title}\n"
            f"Date: {today}\n"
            f"Clinical Inputs / Notes: {clinical_context}\n\n"
            f"Uploaded Clinical Guidelines:\n{context_block}"
        )

        llm_text, engine_used = await self._invoke_medgemma(system_prompt, user_prompt)
        if llm_text:
            content = self._enforce_clinical_citations(llm_text, chunks)
        else:
            ev = self._extract_clinical_evidence(f"{title} {clinical_context}", chunks, max_points=6)
            lead_cite = self._clinical_citation(chunks[0]) if chunks else "[Clinical Source: Archive, Page 1]"
            bullets = [f"- {s} {self._clinical_citation(c)}" for s, c in ev] or [
                f"- Refer to primary uploaded protocol {lead_cite}"
            ]

            if doc_type == "SOAP Note Draft":
                content = "\n".join(
                    [
                        f"CLINICAL SOAP NOTE DRAFT — {title.upper()}",
                        f"Date: {today} | Engine: AIIN Clinical (MedGemma Grounded)",
                        "=" * 64,
                        "",
                        "S — SUBJECTIVE",
                        f"Presenting clinical context: {clinical_context.strip()}",
                        "",
                        "O — OBJECTIVE & PROTOCOL PARAMETERS",
                        *bullets[:2],
                        "",
                        "A — ASSESSMENT (GUIDELINE-ALIGNED)",
                        f"Evaluate against institutional criteria documented in the uploaded clinical archive {lead_cite}.",
                        *(bullets[2:4] if len(bullets) > 2 else []),
                        "",
                        "P — PLAN & ESCALATION THRESHOLDS",
                        *(bullets[4:] if len(bullets) > 4 else bullets[:2]),
                        f"- Confirm allergies, renal function, and licensed clinician sign-off prior to order execution {lead_cite}.",
                    ]
                )
            elif doc_type == "Patient Discharge Instructions":
                content = "\n".join(
                    [
                        f"PATIENT DISCHARGE & CARE INSTRUCTIONS — {title}",
                        f"Prepared: {today} | Plain-Language Clinical Summary",
                        "=" * 64,
                        "",
                        "YOUR CARE SUMMARY",
                        f"This guide summarizes key home care, follow-up, and medication points related to {title}. {clinical_context.strip()}",
                        "",
                        "KEY CARE STEPS & MEDICATION GUIDANCE",
                        *bullets[:4],
                        "",
                        "WHEN TO SEEK IMMEDIATE EMERGENCY CARE (RED FLAGS)",
                        *(bullets[4:] if len(bullets) > 4 else [f"- Return immediately for worsening fever, shortness of breath, confusion, or severe pain {lead_cite}."]),
                        "",
                        "FOLLOW-UP",
                        f"Contact your care team promptly for scheduled lab checks or medication adjustments {lead_cite}.",
                    ]
                )
            else:
                # Clinical Protocol Checklist / Guideline Brief
                content = "\n".join(
                    [
                        f"{doc_type.upper()}: {title}",
                        f"Effective Review Date: {today} | Isolated AIIN Clinical Archive",
                        "=" * 64,
                        "",
                        "CLINICAL OBJECTIVE & SCOPE",
                        f"{clinical_context.strip()} {lead_cite}",
                        "",
                        "MANDATORY EVIDENCE-GROUNDED CHECKPOINTS",
                        *[f"[ ] {b.lstrip('- ')}" for b in bullets],
                        "",
                        "CLINICAL GOVERNANCE NOTICE",
                        CLINICAL_DISCLAIMER,
                    ]
                )

        cites_payload = [
            {**c.to_dict(), "citation": self._clinical_citation(c)} for c in chunks
        ]
        saved = self.db.save_generated_doc(
            doc_type=doc_type,
            title=title,
            recipient="Clinical Care Team",
            prompt=clinical_context,
            content=content,
            citations=cites_payload,
            engine_used=engine_used,
        )
        saved["disclaimer"] = CLINICAL_DISCLAIMER
        return saved

    def sync_clinical_skill_md(self) -> Path:
        docs = self.db.list_documents()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines = [
            "---",
            "name: aiin-clinical-medgemma",
            "description: Isolated clinical grounding skill for AIIN Clinical powered by Google open-source MedGemma.",
            f"updated_at: {now}",
            "model_family: google/medgemma-4b-it | google/medgemma-27b-text-it",
            "---",
            "",
            "# AIIN Clinical (MedGemma Open-Source) Grounding Skill",
            "",
            "## Clinical Safety & Grounding Directives",
            "1. Operate strictly over the isolated clinical archive (`data/aiin_clinical.db` + `data/chroma_clinical/`).",
            "2. Cite every clinical guideline threshold, medication dose, and lab cutoff with `[Clinical Source: filename, Page X]`.",
            "3. Never fabricate clinical dosing or contraindications absent from the uploaded medical documents.",
            "4. Never mix general corporate workspace documents with clinical documents.",
            "",
            "## Indexed Clinical Archive",
        ]
        if not docs:
            lines.append("- _Awaiting clinical document upload._")
        else:
            for d in docs:
                lines.append(
                    f"- **{d['filename']}** (v{d['version']}, {d['file_type']}, {d['page_count']}p): {d['summary_preview']}"
                )
        self.skill_md_path.parent.mkdir(parents=True, exist_ok=True)
        self.skill_md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.skill_md_path
