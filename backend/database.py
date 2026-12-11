"""SQLite persistence layer for AIIN (aiin_history.db).

Tracks ingested documents with SHA-256 versioning, unified policy update diffs,
AI-generated documents, chat logs, auto-generated starter prompts, Visual & Video
Bot Studio projects, and a unified chronological audit timeline.
"""

from __future__ import annotations

import difflib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import SQLITE_DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AIINDatabase:
    """Thread-safe SQLite manager for AIIN history and archive tracking."""

    def __init__(self, db_path: Path = SQLITE_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL UNIQUE,
                    file_type TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    sha256_hash TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    page_count INTEGER NOT NULL DEFAULT 1,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    summary_preview TEXT NOT NULL DEFAULT '',
                    raw_text TEXT NOT NULL DEFAULT '',
                    stored_path TEXT NOT NULL DEFAULT '',
                    published_to_portal INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS document_diffs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    old_version INTEGER NOT NULL,
                    new_version INTEGER NOT NULL,
                    old_hash TEXT NOT NULL,
                    new_hash TEXT NOT NULL,
                    diff_text TEXT NOT NULL,
                    added_lines INTEGER NOT NULL DEFAULT 0,
                    removed_lines INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS generated_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    recipient TEXT NOT NULL DEFAULT '',
                    prompt TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    engine_used TEXT NOT NULL DEFAULT 'grounded_local',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL DEFAULT 'default',
                    channel TEXT NOT NULL DEFAULT 'workspace',
                    role TEXT NOT NULL,
                    message TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    engine_used TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS starter_prompts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role_label TEXT NOT NULL,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    source_file TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS studio_projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    source_filename TEXT NOT NULL,
                    slide_count INTEGER NOT NULL DEFAULT 0,
                    slides_json TEXT NOT NULL DEFAULT '[]',
                    voiceover_script TEXT NOT NULL DEFAULT '',
                    avatar_config_json TEXT NOT NULL DEFAULT '{}',
                    published_to_portal INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS subscription_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_ref TEXT NOT NULL UNIQUE,
                    tier TEXT NOT NULL,
                    billing_cycle TEXT NOT NULL,
                    amount_usd INTEGER NOT NULL,
                    organization TEXT NOT NULL,
                    email TEXT NOT NULL,
                    payment_method TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending_payment',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_docs_updated ON documents(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_chat_channel ON chat_history(channel, id DESC);
                """
            )

    def log_audit(
        self,
        event_type: str,
        category: str,
        title: str,
        details: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> int:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_events (event_type, category, title, details, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_type, category, title, details, json.dumps(metadata or {}), now),
            )
            return int(cur.lastrowid)

    def upsert_document(
        self,
        *,
        filename: str,
        file_type: str,
        file_size: int,
        sha256_hash: str,
        page_count: int,
        chunk_count: int,
        summary_preview: str,
        raw_text: str,
        stored_path: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM documents WHERE filename = ?", (filename,)
            ).fetchone()

            diff_record: dict[str, Any] | None = None

            if existing is None:
                cur = conn.execute(
                    """
                    INSERT INTO documents (
                        filename, file_type, file_size, sha256_hash, version,
                        page_count, chunk_count, summary_preview, raw_text,
                        stored_path, published_to_portal, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        filename,
                        file_type,
                        file_size,
                        sha256_hash,
                        page_count,
                        chunk_count,
                        summary_preview,
                        raw_text,
                        stored_path,
                        now,
                        now,
                    ),
                )
                doc_id = int(cur.lastrowid)
                version = 1
                action = "ingested"
                conn.execute(
                    """
                    INSERT INTO audit_events (event_type, category, title, details, metadata_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "document_ingested",
                        "Ingestion",
                        f"Ingested {filename} (v1)",
                        f"{file_type} • {page_count} page(s) • {chunk_count} indexed chunks • SHA256 {sha256_hash[:12]}",
                        json.dumps(
                            {
                                "doc_id": doc_id,
                                "filename": filename,
                                "version": 1,
                                "sha256": sha256_hash,
                                "page_count": page_count,
                                "chunk_count": chunk_count,
                            }
                        ),
                        now,
                    ),
                )
            else:
                doc_id = int(existing["id"])
                old_version = int(existing["version"])
                old_hash = str(existing["sha256_hash"])
                old_text = str(existing["raw_text"] or "")

                if old_hash != sha256_hash:
                    version = old_version + 1
                    action = "updated"
                    diff_lines = list(
                        difflib.unified_diff(
                            old_text.splitlines(),
                            raw_text.splitlines(),
                            fromfile=f"{filename} (v{old_version})",
                            tofile=f"{filename} (v{version})",
                            lineterm="",
                            n=2,
                        )
                    )
                    added = sum(
                        1
                        for line in diff_lines
                        if line.startswith("+") and not line.startswith("+++")
                    )
                    removed = sum(
                        1
                        for line in diff_lines
                        if line.startswith("-") and not line.startswith("---")
                    )
                    diff_text = "\n".join(diff_lines[:300]) or "Binary or formatting update detected."

                    cur_diff = conn.execute(
                        """
                        INSERT INTO document_diffs (
                            filename, old_version, new_version, old_hash, new_hash,
                            diff_text, added_lines, removed_lines, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            filename,
                            old_version,
                            version,
                            old_hash,
                            sha256_hash,
                            diff_text,
                            added,
                            removed,
                            now,
                        ),
                    )
                    diff_record = {
                        "id": int(cur_diff.lastrowid),
                        "filename": filename,
                        "old_version": old_version,
                        "new_version": version,
                        "added_lines": added,
                        "removed_lines": removed,
                        "diff_text": diff_text,
                        "created_at": now,
                    }

                    conn.execute(
                        """
                        UPDATE documents
                        SET file_type = ?, file_size = ?, sha256_hash = ?, version = ?,
                            page_count = ?, chunk_count = ?, summary_preview = ?,
                            raw_text = ?, stored_path = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            file_type,
                            file_size,
                            sha256_hash,
                            version,
                            page_count,
                            chunk_count,
                            summary_preview,
                            raw_text,
                            stored_path,
                            now,
                            doc_id,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO audit_events (event_type, category, title, details, metadata_json, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            "policy_diff",
                            "Policy Update",
                            f"Updated {filename} (v{old_version} → v{version})",
                            f"+{added} / -{removed} lines changed • SHA256 {sha256_hash[:12]}",
                            json.dumps(
                                {
                                    "doc_id": doc_id,
                                    "diff_id": diff_record["id"],
                                    "filename": filename,
                                    "old_version": old_version,
                                    "new_version": version,
                                    "added_lines": added,
                                    "removed_lines": removed,
                                }
                            ),
                            now,
                        ),
                    )
                else:
                    version = old_version
                    action = "unchanged"
                    conn.execute(
                        """
                        UPDATE documents
                        SET chunk_count = ?, stored_path = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (chunk_count, stored_path, now, doc_id),
                    )

        return {
            "id": doc_id,
            "filename": filename,
            "file_type": file_type,
            "file_size": file_size,
            "sha256_hash": sha256_hash,
            "version": version,
            "page_count": page_count,
            "chunk_count": chunk_count,
            "summary_preview": summary_preview,
            "action": action,
            "diff": diff_record,
            "updated_at": now,
        }

    def list_documents(self, only_published: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT id, filename, file_type, file_size, sha256_hash, version,
                   page_count, chunk_count, summary_preview, stored_path,
                   published_to_portal, created_at, updated_at
            FROM documents
        """
        if only_published:
            query += " WHERE published_to_portal = 1"
        query += " ORDER BY updated_at DESC, id DESC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
            return [dict(r) for r in rows]

    def get_document_by_id(self, doc_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return dict(row) if row else None

    def get_document_by_name(self, filename: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE filename = ?", (filename,)
            ).fetchone()
            return dict(row) if row else None

    def set_document_published(self, doc_id: int, published: bool) -> dict[str, Any] | None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE documents SET published_to_portal = ? WHERE id = ?",
                (1 if published else 0, doc_id),
            )
            row = conn.execute(
                """
                SELECT id, filename, file_type, file_size, sha256_hash, version,
                       page_count, chunk_count, summary_preview, published_to_portal,
                       created_at, updated_at
                FROM documents WHERE id = ?
                """,
                (doc_id,),
            ).fetchone()
            return dict(row) if row else None

    def delete_document(self, doc_id: int) -> dict[str, Any] | None:
        """Permanently delete a document record and its policy diffs from SQLite."""
        now = _utc_now()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            if not row:
                return None
            doc = dict(row)
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            conn.execute("DELETE FROM document_diffs WHERE filename = ?", (doc["filename"],))
            conn.execute(
                """
                INSERT INTO audit_events (event_type, category, title, details, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "document_deleted",
                    "Document Management",
                    f"Deleted {doc['filename']} (v{doc['version']})",
                    f"Removed SQLite metadata, {doc['chunk_count']} vector chunk(s), and stored source file.",
                    json.dumps({"doc_id": doc_id, "filename": doc["filename"]}),
                    now,
                ),
            )
            return doc

    def delete_generated_doc(self, gen_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM generated_docs WHERE id = ?", (gen_id,))
            return cur.rowcount > 0

    def delete_studio_project(self, project_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM studio_projects WHERE id = ?", (project_id,))
            return cur.rowcount > 0

    def clear_all_data(self) -> None:
        """Wipe all user documents, diffs, drafts, studio decks, chat logs, and starter prompts."""
        with self._connect() as conn:
            for tbl in (
                "documents",
                "document_diffs",
                "generated_docs",
                "chat_history",
                "starter_prompts",
                "studio_projects",
                "audit_events",
            ):
                conn.execute(f"DELETE FROM {tbl}")

    def create_subscription_order(
        self,
        *,
        order_ref: str,
        tier: str,
        billing_cycle: str,
        amount_usd: int,
        organization: str,
        email: str,
        payment_method: str,
        notes: str = "",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO subscription_orders (
                    order_ref, tier, billing_cycle, amount_usd, organization,
                    email, payment_method, status, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_verification', ?, ?)
                """,
                (
                    order_ref,
                    tier,
                    billing_cycle,
                    amount_usd,
                    organization,
                    email,
                    payment_method,
                    notes,
                    now,
                ),
            )
            return {
                "id": int(cur.lastrowid),
                "order_ref": order_ref,
                "tier": tier,
                "billing_cycle": billing_cycle,
                "amount_usd": amount_usd,
                "organization": organization,
                "email": email,
                "payment_method": payment_method,
                "status": "pending_verification",
                "notes": notes,
                "created_at": now,
            }

    def list_subscription_orders(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM subscription_orders ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def replace_starter_prompts(self, prompts: list[dict[str, str]]) -> list[dict[str, Any]]:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute("DELETE FROM starter_prompts")
            results: list[dict[str, Any]] = []
            for item in prompts[:6]:
                cur = conn.execute(
                    """
                    INSERT INTO starter_prompts (role_label, title, prompt, source_file, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        item.get("role_label", "Staff"),
                        item.get("title", "Quick Query"),
                        item.get("prompt", ""),
                        item.get("source_file", ""),
                        now,
                    ),
                )
                results.append(
                    {
                        "id": int(cur.lastrowid),
                        "role_label": item.get("role_label", "Staff"),
                        "title": item.get("title", "Quick Query"),
                        "prompt": item.get("prompt", ""),
                        "source_file": item.get("source_file", ""),
                        "created_at": now,
                    }
                )
            return results

    def list_starter_prompts(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM starter_prompts ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def save_chat_message(
        self,
        *,
        session_id: str,
        channel: str,
        role: str,
        message: str,
        citations: list[dict[str, Any]] | None = None,
        engine_used: str = "",
    ) -> int:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_history (session_id, channel, role, message, citations_json, engine_used, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    channel,
                    role,
                    message,
                    json.dumps(citations or []),
                    engine_used,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def list_chat_history(
        self, channel: str = "workspace", limit: int = 40
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM chat_history
                WHERE channel = ?
                ORDER BY id DESC LIMIT ?
                """,
                (channel, limit),
            ).fetchall()
            out = []
            for r in reversed(rows):
                item = dict(r)
                item["citations"] = json.loads(item.pop("citations_json", "[]") or "[]")
                out.append(item)
            return out

    def save_generated_doc(
        self,
        *,
        doc_type: str,
        title: str,
        recipient: str,
        prompt: str,
        content: str,
        citations: list[dict[str, Any]],
        engine_used: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO generated_docs (
                    doc_type, title, recipient, prompt, content, citations_json, engine_used, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_type,
                    title,
                    recipient,
                    prompt,
                    content,
                    json.dumps(citations),
                    engine_used,
                    now,
                ),
            )
            doc_id = int(cur.lastrowid)
            conn.execute(
                """
                INSERT INTO audit_events (event_type, category, title, details, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "document_drafted",
                    "Writing Assistant",
                    f"Drafted {doc_type}: {title}",
                    f"Recipient: {recipient or 'Internal Archive'} • {len(citations)} verified citation(s)",
                    json.dumps({"generated_doc_id": doc_id, "doc_type": doc_type}),
                    now,
                ),
            )
        return {
            "id": doc_id,
            "doc_type": doc_type,
            "title": title,
            "recipient": recipient,
            "prompt": prompt,
            "content": content,
            "citations": citations,
            "engine_used": engine_used,
            "created_at": now,
        }

    def list_generated_docs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM generated_docs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            out = []
            for r in rows:
                item = dict(r)
                item["citations"] = json.loads(item.pop("citations_json", "[]") or "[]")
                out.append(item)
            return out

    def save_studio_project(
        self,
        *,
        title: str,
        source_filename: str,
        slides: list[dict[str, Any]],
        voiceover_script: str,
        avatar_config: dict[str, Any],
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO studio_projects (
                    title, source_filename, slide_count, slides_json,
                    voiceover_script, avatar_config_json, published_to_portal, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    title,
                    source_filename,
                    len(slides),
                    json.dumps(slides),
                    voiceover_script,
                    json.dumps(avatar_config),
                    now,
                ),
            )
            proj_id = int(cur.lastrowid)
            conn.execute(
                """
                INSERT INTO audit_events (event_type, category, title, details, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "studio_created",
                    "Visual Studio",
                    f"Created Visual SOP Deck: {title}",
                    f"Source: {source_filename} • {len(slides)} slides + voiceover & avatar trainer",
                    json.dumps({"studio_project_id": proj_id, "source_filename": source_filename}),
                    now,
                ),
            )
        return {
            "id": proj_id,
            "title": title,
            "source_filename": source_filename,
            "slide_count": len(slides),
            "slides": slides,
            "voiceover_script": voiceover_script,
            "avatar_config": avatar_config,
            "published_to_portal": 1,
            "created_at": now,
        }

    def list_studio_projects(self, only_published: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM studio_projects"
        if only_published:
            query += " WHERE published_to_portal = 1"
        query += " ORDER BY id DESC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
            out = []
            for r in rows:
                item = dict(r)
                item["slides"] = json.loads(item.pop("slides_json", "[]") or "[]")
                item["avatar_config"] = json.loads(item.pop("avatar_config_json", "{}") or "{}")
                out.append(item)
            return out

    def set_studio_published(self, project_id: int, published: bool) -> dict[str, Any] | None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE studio_projects SET published_to_portal = ? WHERE id = ?",
                (1 if published else 0, project_id),
            )
            row = conn.execute(
                "SELECT * FROM studio_projects WHERE id = ?", (project_id,)
            ).fetchone()
            if not row:
                return None
            item = dict(row)
            item["slides"] = json.loads(item.pop("slides_json", "[]") or "[]")
            item["avatar_config"] = json.loads(item.pop("avatar_config_json", "{}") or "{}")
            return item

    def list_diffs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM document_diffs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_history_bundle(
        self, search: str = "", category: str = ""
    ) -> dict[str, Any]:
        q = search.strip().lower()
        cat = category.strip().lower()

        with self._connect() as conn:
            events_rows = conn.execute(
                "SELECT * FROM audit_events ORDER BY id DESC LIMIT 200"
            ).fetchall()
            events = []
            for r in events_rows:
                item = dict(r)
                item["metadata"] = json.loads(item.pop("metadata_json", "{}") or "{}")
                if cat and cat != "all" and item["category"].lower() != cat:
                    continue
                if q and q not in (item["title"] + " " + item["details"] + " " + item["category"]).lower():
                    continue
                events.append(item)

        docs = self.list_documents()
        diffs = self.list_diffs()
        generated = self.list_generated_docs()

        if q:
            docs = [
                d
                for d in docs
                if q in (d["filename"] + " " + d["summary_preview"] + " " + d["file_type"]).lower()
            ]
            diffs = [
                d for d in diffs if q in (d["filename"] + " " + d["diff_text"]).lower()
            ]
            generated = [
                g
                for g in generated
                if q in (g["title"] + " " + g["doc_type"] + " " + g["content"]).lower()
            ]

        return {
            "timeline": events,
            "documents": docs,
            "diffs": diffs,
            "generated_docs": generated,
            "counts": {
                "documents": len(self.list_documents()),
                "diffs": len(self.list_diffs()),
                "generated_docs": len(self.list_generated_docs()),
                "events": len(events),
            },
        }

    def get_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            chunk_sum = conn.execute("SELECT COALESCE(SUM(chunk_count), 0) FROM documents").fetchone()[0]
            diff_count = conn.execute("SELECT COUNT(*) FROM document_diffs").fetchone()[0]
            gen_count = conn.execute("SELECT COUNT(*) FROM generated_docs").fetchone()[0]
            studio_count = conn.execute("SELECT COUNT(*) FROM studio_projects").fetchone()[0]
            chat_count = conn.execute("SELECT COUNT(*) FROM chat_history").fetchone()[0]
        return {
            "documents": int(doc_count),
            "chunks": int(chunk_sum),
            "diffs": int(diff_count),
            "generated_docs": int(gen_count),
            "studio_projects": int(studio_count),
            "chat_messages": int(chat_count),
        }

    def backup_to(self, target_path: Path) -> None:
        """Create a consistent atomic SQLite backup snapshot for .brain export."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as src:
            dst = sqlite3.connect(str(target_path))
            try:
                src.backup(dst)
            finally:
                dst.close()
