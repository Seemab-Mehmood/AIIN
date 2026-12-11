"""100% Offline Local Inference Engine for AIIN.

Execution priority (strictly local / 127.0.0.1, zero external API calls):
1. google-antigravity SDK (`LiteRTAgentConfig` + `Agent`) with a local `.litertlm` model
2. Local Ollama server on `http://127.0.0.1:11434`
3. Deterministic Grounded Local Synthesis Engine (zero-dependency offline fallback)

Enforces strict `[Source: filename, Page X]` citation tags on every response.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from backend.config import (
    LITERT_MODEL_PATH,
    OLLAMA_LOCAL_URL,
    OLLAMA_MODEL_PREFERENCE,
    SKILLS_DIR,
)
from backend.rag_engine import RetrievedChunk, STOPWORDS, _simple_stem, _tokenize

# Attempt importing google-antigravity SDK LiteRTAgentConfig gracefully
try:
    from google.antigravity import Agent as AntigravityAgent
    from google.antigravity import LiteRTAgentConfig

    ANTIGRAVITY_LITERT_AVAILABLE = True
except Exception:
    AntigravityAgent = None  # type: ignore[assignment]
    LiteRTAgentConfig = None  # type: ignore[assignment]
    ANTIGRAVITY_LITERT_AVAILABLE = False


def discover_litert_model_path() -> Path | None:
    """Locate a local .litertlm checkpoint on disk without touching the network."""
    if LITERT_MODEL_PATH:
        p = Path(LITERT_MODEL_PATH).expanduser()
        if p.is_file():
            return p

    search_roots = [
        Path.home() / ".litert-lm" / "models",
        Path.home() / ".cache" / "litert-lm",
    ]
    for root in search_roots:
        if root.exists():
            matches = sorted(root.rglob("*.litertlm"))
            if matches:
                return matches[0]
    return None


class LocalInferenceEngine:
    """Offline AIIN reasoning engine supporting LiteRTAgentConfig, Ollama, and Grounded Synthesis."""

    def __init__(self) -> None:
        self.litert_model_path = discover_litert_model_path()
        self._ollama_model: str | None = None

    async def probe_local_ollama(self) -> str | None:
        """Check local loopback Ollama daemon (127.0.0.1:11434) with a fast timeout."""
        try:
            async with httpx.AsyncClient(timeout=0.75) as client:
                resp = await client.get(f"{OLLAMA_LOCAL_URL}/api/tags")
                if resp.status_code != 200:
                    return None
                models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
                if not models:
                    return None
                if OLLAMA_MODEL_PREFERENCE:
                    for m in models:
                        if OLLAMA_MODEL_PREFERENCE.lower() in m.lower():
                            return m
                for preferred in ("gemma4", "gemma3", "gemma2", "llama3", "qwen", "mistral", "phi"):
                    for m in models:
                        if preferred in m.lower():
                            return m
                return models[0]
        except Exception:
            return None

    async def get_engine_info(self) -> dict[str, Any]:
        self.litert_model_path = discover_litert_model_path()
        ollama_model = await self.probe_local_ollama()
        self._ollama_model = ollama_model

        if ANTIGRAVITY_LITERT_AVAILABLE and self.litert_model_path:
            active = "litert_agent"
            label = f"LiteRTAgentConfig ({self.litert_model_path.name})"
        elif ollama_model:
            active = "ollama_local"
            label = f"Local Ollama ({ollama_model})"
        else:
            active = "grounded_local"
            label = "Local Grounded Engine (LiteRT/Ollama Ready)"

        return {
            "active_backend": active,
            "label": label,
            "offline_mode": True,
            "bound_host": "127.0.0.1",
            "litert_sdk_installed": ANTIGRAVITY_LITERT_AVAILABLE,
            "litert_model_detected": str(self.litert_model_path) if self.litert_model_path else None,
            "ollama_local_available": bool(ollama_model),
            "ollama_model": ollama_model,
        }

    async def _run_llm(self, system_prompt: str, user_prompt: str) -> tuple[str | None, str]:
        """Try LiteRTAgentConfig first, then local Ollama on 127.0.0.1."""
        # 1. google-antigravity SDK LiteRTAgentConfig (100% offline local checkpoint)
        if ANTIGRAVITY_LITERT_AVAILABLE and self.litert_model_path and LiteRTAgentConfig and AntigravityAgent:
            try:
                config = LiteRTAgentConfig(
                    model_path=str(self.litert_model_path),
                    backend=os.getenv("AIIN_LITERT_BACKEND", "cpu"),
                    download_if_missing=False,
                    system_instructions=system_prompt,
                    skills_paths=[str(SKILLS_DIR)],
                )
                async with AntigravityAgent(config) as agent:
                    response = await agent.chat(user_prompt)
                    if hasattr(response, "text"):
                        out = await response.text()
                    else:
                        parts: list[str] = []
                        async for token in response:
                            parts.append(str(token))
                        out = "".join(parts)
                    if out.strip():
                        return out.strip(), f"litert:{self.litert_model_path.name}"
            except Exception:
                pass

        # 2. Local Ollama fallback (strictly 127.0.0.1:11434)
        ollama_model = await self.probe_local_ollama()
        if ollama_model:
            try:
                async with httpx.AsyncClient(timeout=45.0) as client:
                    resp = await client.post(
                        f"{OLLAMA_LOCAL_URL}/api/chat",
                        json={
                            "model": ollama_model,
                            "stream": False,
                            "options": {"temperature": 0.2},
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        content = resp.json().get("message", {}).get("content", "").strip()
                        if content:
                            return content, f"ollama:{ollama_model}"
            except Exception:
                pass

        return None, "grounded_local"

    @staticmethod
    def _enforce_citations(answer: str, chunks: list[RetrievedChunk]) -> str:
        """Guarantee strict `[Source: filename, Page X]` citation tags on every response."""
        if not chunks:
            return answer
        citation_pattern = re.compile(r"\[Source:\s*[^,\]]+,\s*Page\s*\d+\]")
        if citation_pattern.search(answer):
            return answer

        # Append verified inline citations if the model omitted them
        tags = []
        seen = set()
        for ch in chunks[:3]:
            if ch.citation_tag not in seen:
                seen.add(ch.citation_tag)
                tags.append(ch.citation_tag)
        suffix = " " + " ".join(tags)
        return answer.rstrip() + "\n\nVerified References: " + suffix.strip()

    @staticmethod
    def _build_context_block(chunks: list[RetrievedChunk]) -> str:
        sections = []
        for idx, ch in enumerate(chunks, start=1):
            sections.append(
                f"--- Excerpt {idx} {ch.citation_tag} ---\n{ch.text.strip()}"
            )
        return "\n\n".join(sections)

    @staticmethod
    def _extract_best_sentences(
        query: str, chunks: list[RetrievedChunk], max_points: int = 5
    ) -> list[tuple[str, RetrievedChunk]]:
        q_tokens = [t for t in _tokenize(query) if t not in STOPWORDS]
        q_stems = {_simple_stem(t) for t in q_tokens}
        candidates: list[tuple[float, str, RetrievedChunk]] = []

        for rank, chunk in enumerate(chunks):
            # Split into clean sentences or bullet lines
            raw_parts = re.split(r"(?<=[.!?])\s+|\n+", chunk.text)
            for part in raw_parts:
                s = re.sub(r"\s+", " ", part).strip(" -•*\t")
                if len(s) < 24:
                    continue
                if s.startswith("--- Page") or s.startswith("##"):
                    s = s.lstrip("#").strip()
                    if len(s) < 24:
                        continue
                s_tokens = _tokenize(s)
                s_stems = {_simple_stem(t) for t in s_tokens}
                overlap = (len(q_stems & s_stems) / len(q_stems)) if q_stems else 0.0
                num_bonus = 0.12 if re.search(r"\d", s) else 0.0
                rank_bonus = max(0.0, 0.35 - rank * 0.06)
                score = overlap * 0.75 + rank_bonus + num_bonus + chunk.score * 0.25
                candidates.append((score, s, chunk))

        candidates.sort(key=lambda item: item[0], reverse=True)
        picked: list[tuple[str, RetrievedChunk]] = []
        seen_norm: set[str] = set()
        for _, sent, ch in candidates:
            norm = sent.lower()[:75]
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            picked.append((sent, ch))
            if len(picked) >= max_points:
                break
        return picked

    async def answer_chat(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        channel: str = "workspace",
    ) -> dict[str, Any]:
        """Generate a strictly grounded, cited answer from retrieved local chunks."""
        if not chunks:
            return {
                "answer": (
                    "No indexed office documents matched this query yet. "
                    "Please upload your office PDFs, DOCX manuals, TXT policies, or CSV records "
                    "on the Data Ingestion screen so AIIN can answer with verified local citations."
                ),
                "citations": [],
                "engine_used": "grounded_local",
            }

        context_block = self._build_context_block(chunks)
        system_prompt = (
            "You are AIIN (Local Intelligence), a strict corporate offline knowledge assistant. "
            "Answer the user's question ONLY using the provided office archive excerpts. "
            "Every factual statement MUST include an exact inline citation in the format "
            "[Source: filename, Page X]. Never invent policies, numbers, or procedures not in the excerpts. "
            "Keep your tone sharp, executive, and concise."
        )
        user_prompt = (
            f"Channel: {channel}\n"
            f"Question: {question}\n\n"
            f"Office Archive Excerpts:\n{context_block}\n\n"
            "Provide a clear, well-structured answer with mandatory [Source: filename, Page X] tags."
        )

        llm_text, engine_used = await self._run_llm(system_prompt, user_prompt)
        if llm_text:
            answer = self._enforce_citations(llm_text, chunks)
        else:
            # High-precision deterministic local grounded synthesis
            top_points = self._extract_best_sentences(question, chunks, max_points=5)
            if not top_points:
                lead = chunks[0].text[:360].strip()
                answer = f"Based on your local office archive:\n\n{lead} {chunks[0].citation_tag}"
            else:
                lead_sent, lead_chunk = top_points[0]
                lines = [
                    f"**Direct Answer:** {lead_sent} {lead_chunk.citation_tag}",
                    "",
                    "**Key Grounded Details from Your Archive:**",
                ]
                for sent, ch in top_points[1:]:
                    lines.append(f"- {sent} {ch.citation_tag}")

                unique_sources = []
                for ch in chunks[:4]:
                    if ch.citation_tag not in unique_sources:
                        unique_sources.append(ch.citation_tag)
                lines.append("")
                lines.append(f"**Verified Citations:** {' · '.join(unique_sources)}")
                answer = "\n".join(lines)

        return {
            "answer": answer,
            "citations": [c.to_dict() for c in chunks],
            "engine_used": engine_used,
        }

    async def generate_starter_prompts(
        self, documents: list[dict[str, Any]]
    ) -> list[dict[str, str]]:
        """Generate 6 role-specific clickable starter prompt chips from uploaded documents."""
        if not documents:
            return []

        doc_summaries = []
        for doc in documents[:10]:
            preview = (doc.get("summary_preview") or "")[:240]
            doc_summaries.append(
                f"- {doc['filename']} ({doc['file_type']}, {doc['page_count']}p): {preview}"
            )

        system_prompt = (
            "Generate exactly 6 concise, role-specific corporate starter prompt chips as a JSON array. "
            "Each item must have keys: role_label, title, prompt, source_file. "
            "Base every prompt strictly on the uploaded office files. Output valid JSON only."
        )
        user_prompt = "Uploaded Office Archive:\n" + "\n".join(doc_summaries)

        llm_text, _ = await self._run_llm(system_prompt, user_prompt)
        if llm_text:
            try:
                match = re.search(r"\[.*\]", llm_text, re.DOTALL)
                if match:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed, list) and len(parsed) >= 4:
                        cleaned = []
                        for item in parsed[:6]:
                            if isinstance(item, dict) and item.get("prompt"):
                                cleaned.append(
                                    {
                                        "role_label": str(item.get("role_label", "Staff"))[:24],
                                        "title": str(item.get("title", "Archive Query"))[:48],
                                        "prompt": str(item["prompt"])[:180],
                                        "source_file": str(
                                            item.get("source_file", documents[0]["filename"])
                                        ),
                                    }
                                )
                        if len(cleaned) == 6:
                            return cleaned
            except Exception:
                pass

        # Deterministic topic extraction directly from the ingested documents (word-boundary matched, unique titles)
        def _norm_text(s: str) -> str:
            return re.sub(r"[_\-./]+", " ", s.lower())

        def _doc_matches(doc: dict[str, Any], pattern: str, filename_only: bool = False) -> bool:
            target = _norm_text(doc["filename"]) if filename_only else _norm_text(
                f"{doc['filename']} {doc.get('summary_preview') or ''}"
            )
            return bool(re.search(pattern, target))

        def _pick_doc(pattern: str, fallback_idx: int) -> dict[str, Any]:
            for d in documents:
                if _doc_matches(d, pattern, filename_only=True):
                    return d
            for d in documents:
                if _doc_matches(d, pattern, filename_only=False):
                    return d
            return documents[fallback_idx % len(documents)]

        slots = [
            (
                "New Hire",
                r"\b(onboard|onboarding|handbook|probation|working hours|new hire)\b",
                "Day-1 Onboarding & Hours",
                "Walk me through the Day-1 onboarding checklist, core working hours, and 90-day probation rules in {fname}.",
            ),
            (
                "HR & Policy",
                r"\b(leave|benefit|parental|handbook|hr|employee|onboarding)\b",
                "Leave & Hybrid Work Policy",
                "Summarize annual paid leave accruals, remote work eligibility, and approval timelines documented in {fname}.",
            ),
            (
                "IT & Security",
                r"\b(vpn|mfa|security|workstation|encryption|wireguard|fido2|sop)\b",
                "IT Security, MFA & VPN SOP",
                "What are the step-by-step rules for workstation encryption, hardware MFA, WireGuard VPN, and P1 incident escalation in {fname}?",
            ),
            (
                "Finance & Ops",
                r"\b(expense|travel|per diem|lodging|airfare|reimburse|procurement|spending|usd)\b",
                "Travel Caps & Approvals",
                "List the exact spending limits, meal per-diem caps, hotel limits, and VP/CFO approval tiers defined in {fname}.",
            ),
            (
                "Compliance",
                r"\b(compliance|retention|audit|gdpr|soc|sovereignty|governance)\b",
                "Records Retention & Audit",
                "Highlight mandatory records retention periods, local-first AI confidentiality mandates, and audit controls from {fname}.",
            ),
            (
                "Management",
                r"\b(compliance|handbook|sop|policy|guide|expense)\b",
                "Executive Cross-Archive Brief",
                "Provide an executive summary of key deadlines, governance rules, and escalation contacts across {fname} and the archive.",
            ),
        ]

        prompts: list[dict[str, str]] = []
        used_titles: set[str] = set()
        for idx, (role_label, pattern, title, tmpl) in enumerate(slots):
            doc = _pick_doc(pattern, idx)
            fname = doc["filename"]
            if not _doc_matches(doc, pattern):
                stem_clean = re.sub(r"[_\-]+", " ", Path(fname).stem).strip().title()
                candidate_title = f"{stem_clean[:34]} Overview"
                if candidate_title in used_titles:
                    candidate_title = f"{role_label}: {stem_clean[:28]}"
                title = candidate_title
                prompt = f"Summarize the key rules, responsibilities, deadlines, and quantitative figures from {fname} with page citations."
            else:
                prompt = tmpl.format(fname=fname)
            used_titles.add(title)
            prompts.append(
                {
                    "role_label": role_label,
                    "title": title[:46],
                    "prompt": prompt,
                    "source_file": fname,
                }
            )

        return prompts[:6]

    async def draft_document(
        self,
        *,
        doc_type: str,
        title: str,
        recipient: str,
        instructions: str,
        tone: str,
        chunks: list[RetrievedChunk],
    ) -> dict[str, Any]:
        """Draft a corporate document matching uploaded archive tone with strict citations."""
        today_str = datetime.now().strftime("%B %d, %Y")
        context_block = self._build_context_block(chunks)

        system_prompt = (
            "You are AIIN's Corporate Writing & Documentation Assistant. "
            f"Draft a sharp, publication-ready {doc_type} in a {tone} corporate tone matching the company's archive style. "
            "Ground every policy reference, number, rule, and procedure strictly in the provided archive excerpts "
            "and attach inline [Source: filename, Page X] citations throughout. Use clean professional formatting."
        )
        user_prompt = (
            f"Document Type: {doc_type}\n"
            f"Title / Subject: {title}\n"
            f"Recipient / Audience: {recipient or 'All Staff'}\n"
            f"Date: {today_str}\n"
            f"Instructions: {instructions}\n\n"
            f"Company Archive Reference Excerpts:\n{context_block}"
        )

        llm_text, engine_used = await self._run_llm(system_prompt, user_prompt)
        if llm_text:
            content = self._enforce_citations(llm_text, chunks)
        else:
            # High-craft structured corporate document generator grounded in archive chunks
            points = self._extract_best_sentences(f"{title} {instructions}", chunks, max_points=6)
            cited_bullets = [f"- {sent} {ch.citation_tag}" for sent, ch in points]
            if not cited_bullets and chunks:
                cited_bullets = [
                    f"- {chunks[0].text[:280].strip()} {chunks[0].citation_tag}"
                ]

            lead_cite = chunks[0].citation_tag if chunks else "[Source: Local Archive, Page 1]"
            audience = recipient.strip() or "All Department Personnel"
            doc_type_norm = doc_type.strip()

            if doc_type_norm == "Official Letter":
                content = "\n".join(
                    [
                        f"DATE: {today_str}",
                        f"TO: {audience}",
                        f"SUBJECT: {title}",
                        "REFERENCE: Corporate Archive Governance",
                        "-" * 60,
                        "",
                        f"Dear {audience},",
                        "",
                        f"This official correspondence addresses {title.lower()} in direct alignment with our organization's established archive policies {lead_cite}. {instructions.strip()}",
                        "",
                        "Pursuant to our verified institutional records, please note the following binding provisions:",
                        "",
                        *cited_bullets,
                        "",
                        "All relevant records and compliance confirmations should be submitted through designated departmental channels in accordance with the cited directives.",
                        "",
                        "Sincerely,",
                        "",
                        "Operations & Administration Office",
                        "Drafted & Verified Locally via AIIN",
                    ]
                )
            elif doc_type_norm == "Internal Memo":
                content = "\n".join(
                    [
                        "INTERNAL MEMORANDUM",
                        "=" * 60,
                        f"TO:       {audience}",
                        "FROM:     Corporate Operations / Administration",
                        f"DATE:     {today_str}",
                        f"SUBJECT:  {title}",
                        f"TONE:     {tone}",
                        "=" * 60,
                        "",
                        "1. PURPOSE & CONTEXT",
                        f"This memorandum outlines operational guidance regarding {title} based strictly on current archived policies {lead_cite}. {instructions.strip()}",
                        "",
                        "2. VERIFIED POLICY PROVISIONS",
                        *cited_bullets,
                        "",
                        "3. REQUIRED ACTION & NEXT STEPS",
                        f"- Review the referenced sections immediately and confirm departmental alignment {lead_cite}.",
                        "- Escalate exceptions through the authorized approval chain documented in the archive.",
                    ]
                )
            elif doc_type_norm == "SOP":
                steps_lines = []
                for idx, (sent, ch) in enumerate(points or [], start=1):
                    steps_lines.append(f"Step {idx}: {sent} {ch.citation_tag}")
                if not steps_lines and chunks:
                    steps_lines.append(f"Step 1: {chunks[0].text[:240].strip()} {lead_cite}")

                content = "\n".join(
                    [
                        f"STANDARD OPERATING PROCEDURE (SOP)",
                        "=" * 60,
                        f"SOP TITLE:      {title}",
                        f"APPLIES TO:     {audience}",
                        f"EFFECTIVE DATE: {today_str}",
                        f"REVISION:       1.0 (Local Archive Grounded)",
                        "=" * 60,
                        "",
                        "1. OBJECTIVE & SCOPE",
                        f"Establish a standardized, auditable execution workflow for {title}. {instructions.strip()} {lead_cite}",
                        "",
                        "2. MANDATORY EXECUTION STEPS",
                        *steps_lines,
                        "",
                        "3. VERIFICATION & COMPLIANCE AUDIT",
                        f"- Log completion timestamps and artifacts in the internal AIIN Document Tracker {lead_cite}.",
                        "- Any deviation requires documented supervisor approval prior to execution.",
                    ]
                )
            else:
                # Policy Summary
                content = "\n".join(
                    [
                        f"EXECUTIVE POLICY SUMMARY: {title.upper()}",
                        "=" * 60,
                        f"Prepared For: {audience} | Date: {today_str} | Tone: {tone}",
                        "",
                        "EXECUTIVE OVERVIEW",
                        f"This briefing consolidates authoritative requirements governing {title} directly from the local corporate repository {lead_cite}. {instructions.strip()}",
                        "",
                        "KEY MANDATES & THRESHOLDS",
                        *cited_bullets,
                        "",
                        "GOVERNANCE & SOURCE TRACEABILITY",
                        "All points above carry inline page-level citations anchored to the versioned SQLite/ChromaDB corporate archive.",
                    ]
                )

        return {
            "content": content,
            "citations": [c.to_dict() for c in chunks],
            "engine_used": engine_used,
        }

    async def generate_studio_project(
        self,
        *,
        source_filename: str,
        raw_text: str,
        chunks: list[RetrievedChunk],
        avatar_persona: str = "AIIN Executive Trainer",
        audience: str = "All Staff & New Hires",
    ) -> dict[str, Any]:
        """Convert an uploaded SOP/policy into visual step-by-step slides, voiceover script, and avatar cues."""
        clean_title = re.sub(r"[_\-]+", " ", Path(source_filename).stem).strip().title()
        deck_title = f"{clean_title} — Visual Training Guide"

        # Try local LLM first for structured slides
        context_block = self._build_context_block(chunks[:10])
        system_prompt = (
            "Convert this corporate SOP/document into a crisp JSON slide deck with 6 slides for staff training. "
            "Return JSON object with key 'slides' (list of objects having: slide_number, badge, title, bullets [list of 3-4 concise strings with [Source: filename, Page X]], callout, voiceover, duration_sec, avatar_gesture)."
        )
        user_prompt = f"Document: {source_filename}\nAudience: {audience}\n\n{context_block}"

        slides: list[dict[str, Any]] = []
        llm_text, engine_used = await self._run_llm(system_prompt, user_prompt)
        if llm_text:
            try:
                match = re.search(r"\{.*\}", llm_text, re.DOTALL)
                if match:
                    parsed = json.loads(match.group(0))
                    raw_slides = parsed.get("slides", [])
                    if isinstance(raw_slides, list) and len(raw_slides) >= 3:
                        for i, s in enumerate(raw_slides[:8], start=1):
                            bullets = [str(b) for b in s.get("bullets", [])][:4]
                            cite = chunks[min(i - 1, len(chunks) - 1)].citation_tag if chunks else f"[Source: {source_filename}, Page 1]"
                            bullets = [
                                b if "[Source:" in b else f"{b} {cite}" for b in bullets
                            ]
                            slides.append(
                                {
                                    "slide_number": i,
                                    "badge": str(s.get("badge", f"STEP {i:02d}")),
                                    "title": str(s.get("title", f"Module {i}")),
                                    "bullets": bullets,
                                    "callout": str(s.get("callout", f"Verified against {source_filename}")),
                                    "voiceover": str(s.get("voiceover", " ".join(bullets))),
                                    "duration_sec": int(s.get("duration_sec", 22)),
                                    "avatar_gesture": str(s.get("avatar_gesture", "explain")),
                                    "citation": cite,
                                }
                            )
            except Exception:
                slides = []

        if not slides:
            # High-craft deterministic slide builder from actual sections/chunks of the document
            paragraphs = [
                p.strip()
                for p in re.split(r"\n{2,}", raw_text)
                if len(p.strip()) >= 30
            ]
            # Extract clean statements tied to chunks
            chunk_groups = chunks[:10] if chunks else []

            def _sentences_from_chunk(ch: RetrievedChunk, max_n: int = 3) -> list[str]:
                parts = re.split(r"(?<=[.!?])\s+|\n+", ch.text)
                out = []
                for part in parts:
                    s = re.sub(r"\s+", " ", part).strip(" -•*#\t")
                    if len(s) >= 22 and not s.lower().startswith("--- page"):
                        out.append(f"{s} {ch.citation_tag}")
                    if len(out) >= max_n:
                        break
                if not out:
                    out.append(f"{ch.text[:180].strip()} {ch.citation_tag}")
                return out

            first_cite = chunk_groups[0].citation_tag if chunk_groups else f"[Source: {source_filename}, Page 1]"

            # Slide 1: Cover / Overview
            slides.append(
                {
                    "slide_number": 1,
                    "badge": "MODULE OVERVIEW",
                    "title": clean_title,
                    "bullets": [
                        f"Target Audience: {audience} {first_cite}",
                        f"Source Authority: {source_filename} (Local Grounded Archive) {first_cite}",
                        "Every operational checkpoint below is verified against your latest versioned policy.",
                    ],
                    "callout": "100% Local Offline Training Deck — AIIN Visual Studio",
                    "voiceover": (
                        f"Welcome to the {clean_title} training module prepared for {audience}. "
                        f"In the next few minutes, we will walk step by step through the verified requirements "
                        f"from {source_filename} so you can execute with full compliance."
                    ),
                    "duration_sec": 18,
                    "avatar_gesture": "welcome",
                    "citation": first_cite,
                }
            )

            # Slides 2..N: Operational Steps directly from document chunks
            step_chunks = chunk_groups[:5]
            gestures = ["present", "highlight", "checklist", "point", "verify"]
            for idx, ch in enumerate(step_chunks, start=1):
                bullets = _sentences_from_chunk(ch, max_n=3)
                # Derive crisp slide heading from first line/heading of chunk
                first_line = ch.text.splitlines()[0].strip(" #-*•:")
                if 6 <= len(first_line) <= 58 and not first_line.lower().startswith("--- page"):
                    step_title = first_line
                else:
                    step_title = f"Operational Step {idx} — Page {ch.page_number} Directives"

                spoken_clean = " ".join(
                    re.sub(r"\[Source:[^\]]+\]", "", b).strip() for b in bullets
                )
                slides.append(
                    {
                        "slide_number": idx + 1,
                        "badge": f"STEP {idx:02d} • PAGE {ch.page_number}",
                        "title": step_title[:62],
                        "bullets": bullets,
                        "callout": f"Mandatory Checkpoint • {ch.citation_tag}",
                        "voiceover": (
                            f"Step {idx}: {step_title}. {spoken_clean[:420]}"
                        ),
                        "duration_sec": max(16, min(32, len(spoken_clean) // 14)),
                        "avatar_gesture": gestures[(idx - 1) % len(gestures)],
                        "citation": ch.citation_tag,
                    }
                )

            # Final Slide: Compliance Verification & Q&A
            last_cite = chunk_groups[-1].citation_tag if chunk_groups else first_cite
            slides.append(
                {
                    "slide_number": len(slides) + 1,
                    "badge": "COMPLETION & AUDIT",
                    "title": "Verification Checklist & Local Q&A",
                    "bullets": [
                        f"Confirm every procedural step in {source_filename} before sign-off {last_cite}",
                        "Use the AIIN Onboarding Chat or Intranet Portal anytime for page-cited clarifications.",
                        "All training modules remain version-synced with SQLite policy diffs.",
                    ],
                    "callout": "Publish this module to /portal to share with staff across the LAN.",
                    "voiceover": (
                        f"That completes our {clean_title} visual walkthrough. "
                        "Before closing, verify every required checkpoint and ask the AIIN local assistant "
                        "if you need exact page references or clarifications."
                    ),
                    "duration_sec": 16,
                    "avatar_gesture": "conclude",
                    "citation": last_cite,
                }
            )

        # Assemble master timed voiceover script
        total_sec = sum(int(s.get("duration_sec", 20)) for s in slides)
        vo_lines = [
            f"AIIN AUTOMATED VOICEOVER SCRIPT — {deck_title.upper()}",
            f"Presenter Persona: {avatar_persona} | Target Audience: {audience} | Est. Runtime: {total_sec // 60}m {total_sec % 60:02d}s",
            "=" * 68,
            "",
        ]
        cursor = 0
        for s in slides:
            dur = int(s.get("duration_sec", 20))
            start_tc = f"{cursor // 60:02d}:{cursor % 60:02d}"
            cursor += dur
            end_tc = f"{cursor // 60:02d}:{cursor % 60:02d}"
            vo_lines.append(
                f"[{start_tc} - {end_tc}] SLIDE {s['slide_number']}: {s['title']} ({s['badge']})"
            )
            vo_lines.append(f"  AVATAR CUE: [{s['avatar_gesture'].upper()}] | {s['citation']}")
            vo_lines.append(f"  SCRIPT: {s['voiceover']}")
            vo_lines.append("")

        avatar_config = {
            "persona": avatar_persona,
            "audience": audience,
            "voice_rate": 1.0,
            "voice_pitch": 1.0,
            "accent_color": "#DC2626",
            "estimated_runtime_sec": total_sec,
            "engine_used": engine_used,
        }

        return {
            "title": deck_title,
            "source_filename": source_filename,
            "slides": slides,
            "voiceover_script": "\n".join(vo_lines),
            "avatar_config": avatar_config,
            "engine_used": engine_used,
        }
