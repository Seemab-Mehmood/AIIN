"""Portable .brain archive Export & Import (ChromaDB + SQLite + SKILL.md + Uploads).

Allows offices to package a fully trained local AIIN knowledge base into a single
`.brain` zip file, transfer it over USB / air-gapped networks, and restore it on
another workstation with zero cloud dependencies.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import (
    APP_VERSION,
    CHROMA_DIR,
    DATA_DIR,
    EXPORTS_DIR,
    SKILL_MD_PATH,
    SQLITE_DB_PATH,
    UPLOADS_DIR,
)
from backend.database import AIINDatabase
from backend.rag_engine import OfflineRAGEngine


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_skill_markdown(db: AIINDatabase) -> Path:
    """Keep skills/SKILL.md updated with the live corporate document inventory."""
    docs = db.list_documents()
    stats = db.get_stats()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    lines = [
        "---",
        "name: aiin-corporate-brain",
        'description: Portable offline corporate knowledge skill bundled with AIIN ("ARTIFICAL INTELLIGENCEI In") .brain archives.',
        f"version: {APP_VERSION}",
        f"updated_at: {now}",
        "runtime: local-first (LiteRTAgentConfig / Local Ollama / Grounded Offline Engine)",
        "---",
        "",
        "# AIIN Corporate Knowledge Skill",
        "",
        "## Core Directives",
        "1. **100% Local Grounding**: Answer every query and drafting task strictly from the indexed corporate archive stored in local ChromaDB and SQLite (`aiin_history.db`).",
        "2. **Mandatory Citations**: Every factual answer MUST include explicit `[Source: <filename>, Page <X>]` tags.",
        "3. **Institutional Tone Alignment**: Match the vocabulary and formality of the organization's indexed archive.",
        "4. **Air-Gapped Sovereignty**: All retrieval, embeddings, and inference execute strictly locally (`127.0.0.1`).",
        "",
        "## Archive Metrics",
        f"- **Indexed Documents:** {stats['documents']}",
        f"- **Vector Chunks (ChromaDB):** {stats['chunks']}",
        f"- **Policy Update Diffs:** {stats['diffs']}",
        f"- **Generated Corporate Drafts:** {stats['generated_docs']}",
        f"- **Visual Studio Training Decks:** {stats['studio_projects']}",
        "",
        "## Indexed Knowledge Inventory",
    ]

    if not docs:
        lines.append("- _No documents ingested yet._")
    else:
        for d in docs:
            lines.append(
                f"- **{d['filename']}** (v{d['version']}, {d['file_type']}, {d['page_count']}p, {d['chunk_count']} chunks, SHA256 `{d['sha256_hash'][:12]}`): {d['summary_preview']}"
            )

    SKILL_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    SKILL_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return SKILL_MD_PATH


def export_brain_archive(db: AIINDatabase, rag: OfflineRAGEngine) -> dict[str, Any]:
    """Bundle ChromaDB, SQLite snapshot, skills/SKILL.md, and uploads into exports/*.brain."""
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    sync_skill_markdown(db)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    archive_name = f"aiin_brain_{stamp}.brain"
    archive_path = EXPORTS_DIR / archive_name

    checksums: dict[str, str] = {}
    stats = db.get_stats()

    with tempfile.TemporaryDirectory(prefix="aiin_export_") as tmpdir:
        tmp_path = Path(tmpdir)
        db_snapshot = tmp_path / "aiin_history.db"
        db.backup_to(db_snapshot)

        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 1. SQLite consistent backup
            zf.write(db_snapshot, arcname="aiin_history.db")
            checksums["aiin_history.db"] = _sha256_file(db_snapshot)

            # 2. SKILL.md
            if SKILL_MD_PATH.exists():
                zf.write(SKILL_MD_PATH, arcname="skills/SKILL.md")
                checksums["skills/SKILL.md"] = _sha256_file(SKILL_MD_PATH)

            # 3. Persistent ChromaDB vector directory
            if CHROMA_DIR.exists():
                for file_path in sorted(CHROMA_DIR.rglob("*")):
                    if file_path.is_file():
                        rel = file_path.relative_to(CHROMA_DIR).as_posix()
                        arc = f"chroma_db/{rel}"
                        zf.write(file_path, arcname=arc)
                        checksums[arc] = _sha256_file(file_path)

            # 4. Approved uploaded source files (for portal downloads & re-diffs)
            if UPLOADS_DIR.exists():
                for file_path in sorted(UPLOADS_DIR.rglob("*")):
                    if file_path.is_file():
                        rel = file_path.relative_to(UPLOADS_DIR).as_posix()
                        arc = f"uploads/{rel}"
                        zf.write(file_path, arcname=arc)
                        checksums[arc] = _sha256_file(file_path)

            # 5. Manifest with checksums
            manifest = {
                "format": "aiin-brain-v1",
                "app_version": APP_VERSION,
                "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "stats": stats,
                "file_count": len(checksums),
                "checksums": checksums,
            }
            zf.writestr("brain_manifest.json", json.dumps(manifest, indent=2))

    db.log_audit(
        event_type="brain_exported",
        category="Portable Brain",
        title=f"Exported {archive_name}",
        details=f"{stats['documents']} docs • {stats['chunks']} vector chunks • {archive_path.stat().st_size:,} bytes",
        metadata={"archive_name": archive_name, "size_bytes": archive_path.stat().st_size},
    )

    return {
        "archive_name": archive_name,
        "archive_path": str(archive_path),
        "size_bytes": archive_path.stat().st_size,
        "stats": stats,
    }


def _safe_extract_zip(zf: zipfile.ZipFile, dest_dir: Path) -> None:
    """Extract zip safely preventing Zip Slip path traversal."""
    dest_resolved = dest_dir.resolve()
    for member in zf.infolist():
        if member.is_dir():
            continue
        target = (dest_dir / member.filename).resolve()
        if not str(target).startswith(str(dest_resolved)):
            raise ValueError(f"Unsafe path detected inside .brain archive: {member.filename}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(member, "r") as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)


def import_brain_archive(
    raw_bytes: bytes, db: AIINDatabase, rag: OfflineRAGEngine
) -> dict[str, Any]:
    """Validate and restore a portable .brain zip archive into local ChromaDB + SQLite + SKILL.md."""
    with tempfile.TemporaryDirectory(prefix="aiin_import_") as tmpdir:
        tmp_path = Path(tmpdir)
        zip_path = tmp_path / "incoming.brain"
        zip_path.write_bytes(raw_bytes)

        if not zipfile.is_zipfile(zip_path):
            raise ValueError("Uploaded file is not a valid .brain ZIP archive.")

        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(zip_path, "r") as zf:
            names = set(zf.namelist())
            if "aiin_history.db" not in names:
                raise ValueError("Invalid .brain archive: missing aiin_history.db.")
            _safe_extract_zip(zf, extract_dir)

        manifest_path = extract_dir / "brain_manifest.json"
        manifest: dict[str, Any] = {}
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        # Close active ChromaDB file handles before replacing on Windows
        rag.close()

        # Replace SQLite DB
        SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(extract_dir / "aiin_history.db", SQLITE_DB_PATH)

        # Replace ChromaDB directory
        imported_chroma = extract_dir / "chroma_db"
        if imported_chroma.exists():
            if CHROMA_DIR.exists():
                shutil.rmtree(CHROMA_DIR, ignore_errors=True)
            CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copytree(imported_chroma, CHROMA_DIR, dirs_exist_ok=True)

        # Restore SKILL.md
        imported_skill = extract_dir / "skills" / "SKILL.md"
        if imported_skill.exists():
            SKILL_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(imported_skill, SKILL_MD_PATH)

        # Restore uploaded files
        imported_uploads = extract_dir / "uploads"
        if imported_uploads.exists():
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copytree(imported_uploads, UPLOADS_DIR, dirs_exist_ok=True)

        # Re-initialize database and ChromaDB
        db.init_schema()
        rag.reload()
        stats = db.get_stats()

        # If chroma_db had 0 chunks (e.g. partial brain), rebuild vectors from SQLite documents
        if rag.total_chunks() == 0 and stats["documents"] > 0:
            from backend.parsers import PageContent, ParsedDocument

            for doc in db.list_documents():
                full_doc = db.get_document_by_id(doc["id"])
                if full_doc and full_doc.get("raw_text"):
                    parsed = ParsedDocument(
                        filename=full_doc["filename"],
                        file_type=full_doc["file_type"],
                        page_count=full_doc["page_count"],
                        pages=[PageContent(page_number=1, text=full_doc["raw_text"])],
                        full_text=full_doc["raw_text"],
                        summary_preview=full_doc["summary_preview"],
                    )
                    rag.index_document(parsed, version=full_doc["version"])

        sync_skill_markdown(db)
        db.log_audit(
            event_type="brain_imported",
            category="Portable Brain",
            title="Imported Portable .brain Archive",
            details=f"Restored {stats['documents']} document(s) & {rag.total_chunks()} vector chunk(s)",
            metadata={"manifest_exported_at": manifest.get("exported_at")},
        )

        return {
            "imported": True,
            "manifest": manifest,
            "stats": db.get_stats(),
            "documents": db.list_documents(),
            "starter_prompts": db.list_starter_prompts(),
        }
