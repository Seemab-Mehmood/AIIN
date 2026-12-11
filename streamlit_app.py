"""AIIN ("AI IN") & AIIN Clinical (MOLAB PAKISTAN) — Streamlit Community Cloud App.

Clean, first-time-visitor-friendly web experience featuring:
- Tab 1: Welcome & Narrated Explainer Video ("AIIN = AI IN — AI Into Your Home")
- Tab 2: AIIN Workspace (100% custom data, Upload & Delete any doc, Cited Chat, Writer, Diffs, Studio)
- Tab 3: Isolated AIIN Clinical · MOLAB PAKISTAN (Open-Source MedGemma over your clinical files)
- Tab 4: Simple Plans, Fee Payment, Automated License Activation & Native Desktop App Download
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import inspect
import os
import re
import secrets
import shutil
import tempfile
import time
import uuid
from pathlib import Path

import streamlit as st

import backend.clinical_engine as _clinical_mod
if "base_dir" not in inspect.signature(_clinical_mod.MedGemmaClinicalEngine.__init__).parameters:
    _clinical_mod = importlib.reload(_clinical_mod)
MedGemmaClinicalEngine = _clinical_mod.MedGemmaClinicalEngine

from backend.config import (
    FRONTEND_DIR,
    SUPPORTED_EXTENSIONS,
    ensure_directories,
)
from backend.database import AIINDatabase
import backend.license as _license_mod

if (
    not hasattr(_license_mod, "POLAR_CHECKOUT_STANDARD_URL")
    or not hasattr(_license_mod, "DEV_MODE")
    or not hasattr(_license_mod.LicenseManager, "activate_polar_key")
):
    _license_mod = importlib.reload(_license_mod)

LicenseManager = _license_mod.LicenseManager
POLAR_CHECKOUT_STANDARD_URL = getattr(
    _license_mod,
    "POLAR_CHECKOUT_STANDARD_URL",
    "https://buy.polar.sh/polar_cl_IhTGKeIv7euB6R2V3f3mZotTUEwnztqij4vyP4Mq7jW",
)
POLAR_CHECKOUT_PREMIUM_URL = getattr(
    _license_mod,
    "POLAR_CHECKOUT_PREMIUM_URL",
    "https://buy.polar.sh/polar_cl_wUt0r9oHz6LjKLQDNPKmFnZlDrYgRBseuXtJc291sX9",
)
from backend.llm_engine import LocalInferenceEngine
from backend.parsers import parse_document_bytes
from backend.rag_engine import OfflineRAGEngine

# ---------------------------------------------------------------------------
# Page Setup & Luxury MOLAB PAKISTAN Theme CSS
# ---------------------------------------------------------------------------
ensure_directories()

st.set_page_config(
    page_title="AIIN (AI IN) & AIIN Clinical — MOLAB PAKISTAN",
    page_icon=str(FRONTEND_DIR / "assets" / "molab-logo.jpg")
    if (FRONTEND_DIR / "assets" / "molab-logo.jpg").is_file()
    else "💎",
    layout="wide",
    initial_sidebar_state="expanded",
)

MOLAB_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@700;800&display=swap');

  html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  }
  h1, h2, h3, h4 {
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
    color: #0A2463 !important;
    letter-spacing: -0.02em;
  }
  .stApp {
    background: radial-gradient(circle at 12% 0%, rgba(13,148,115,0.08) 0%, rgba(18,91,154,0.05) 36%, #F6F9FB 72%);
  }
  #MainMenu, footer { visibility: hidden; }

  .molab-hero {
    background: linear-gradient(140deg, #071947 0%, #0A2463 38%, #0A5E56 80%, #0D9473 100%);
    color: #FFFFFF;
    border-radius: 22px;
    padding: 36px 38px;
    margin-bottom: 22px;
    box-shadow: 0 20px 50px -18px rgba(10, 36, 99, 0.45);
  }
  .molab-hero h1 {
    color: #FFFFFF !important;
    font-size: 2.3rem !important;
    line-height: 1.15 !important;
    margin: 8px 0 12px 0 !important;
  }
  .molab-hero p {
    color: rgba(241, 250, 248, 0.92);
    font-size: 1.04rem;
    line-height: 1.62;
    margin: 0;
  }
  .molab-pill {
    display: inline-block;
    padding: 5px 13px;
    border-radius: 999px;
    background: rgba(255,255,255,0.14);
    border: 1px solid rgba(255,255,255,0.26);
    color: #D1FAE5;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.14em;
    text-transform: uppercase;
  }
  .clinical-banner {
    background: linear-gradient(135deg, #054A3D 0%, #0D9473 55%, #0A2463 100%);
    color: #FFFFFF;
    border-radius: 18px;
    padding: 22px 26px;
    margin-bottom: 18px;
    box-shadow: 0 14px 32px -12px rgba(5, 74, 61, 0.45);
  }
  .clinical-banner h2 {
    color: #FFFFFF !important;
    margin: 4px 0 6px 0 !important;
  }
  .molab-card {
    background: #FFFFFF;
    border: 1px solid rgba(10, 36, 99, 0.10);
    border-radius: 16px;
    padding: 20px 22px;
    box-shadow: 0 4px 16px -6px rgba(10, 36, 99, 0.08);
    height: 100%;
  }
  .molab-card-emerald {
    background: linear-gradient(180deg, #FFFFFF 0%, #F0FBF7 100%);
    border: 1.5px solid #0D9473;
    border-radius: 16px;
    padding: 20px 22px;
    box-shadow: 0 10px 28px -10px rgba(13, 148, 115, 0.25);
    height: 100%;
  }
  .price-big {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 2.1rem;
    font-weight: 800;
    color: #0A2463;
    margin: 8px 0;
  }
  .cite-badge {
    display: inline-block;
    padding: 2px 8px;
    margin: 2px;
    border-radius: 6px;
    background: #E8F8F3;
    border: 1px solid #A7E3D1;
    color: #054A3D;
    font-size: 12px;
    font-weight: 700;
  }
  .stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background: #FFFFFF;
    padding: 6px 10px;
    border-radius: 14px;
    border: 1px solid rgba(10, 36, 99, 0.10);
    flex-wrap: wrap;
  }
  .stTabs [data-baseweb="tab"] {
    border-radius: 10px !important;
    padding: 10px 20px !important;
    font-weight: 700;
    color: #475569;
    white-space: nowrap !important;
    flex-shrink: 0 !important;
  }
  .stTabs [data-baseweb="tab"] p {
    padding: 0 4px;
    margin: 0;
  }
  .stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, #0A2463 0%, #0D9473 100%) !important;
    color: #FFFFFF !important;
  }
  .stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #0D9473 0%, #056955 100%);
    border: none;
    border-radius: 10px;
    font-weight: 700;
  }
</style>
"""
st.markdown(MOLAB_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Per-Visitor Isolated Backends (Zero Shared Uploads Across Web Visitors!)
# ---------------------------------------------------------------------------
SESSIONS_ROOT = Path(tempfile.gettempdir()) / "aiin_streamlit_sessions"


def _cleanup_stale_sessions(current_sid: str, max_age_seconds: int = 6 * 3600) -> None:
    try:
        if not SESSIONS_ROOT.exists():
            return
        now = time.time()
        for child in SESSIONS_ROOT.iterdir():
            if child.is_dir() and child.name != current_sid:
                if now - child.stat().st_mtime > max_age_seconds:
                    shutil.rmtree(child, ignore_errors=True)
    except Exception:
        pass


@st.cache_resource
def get_shared_llm():
    return LocalInferenceEngine()


def get_session_engines():
    """Create a private, completely isolated vault per browser session on Streamlit Cloud."""
    if "aiin_session_id" not in st.session_state:
        st.session_state["aiin_session_id"] = uuid.uuid4().hex[:16]
    sid = st.session_state["aiin_session_id"]
    if "aiin_session_bundle" not in st.session_state:
        session_dir = SESSIONS_ROOT / sid
        uploads_dir = session_dir / "uploads"
        chroma_dir = session_dir / "chroma_db"
        clinical_dir = session_dir / "clinical"
        for d in (uploads_dir, chroma_dir, clinical_dir):
            d.mkdir(parents=True, exist_ok=True)
        _cleanup_stale_sessions(sid)
        st.session_state["aiin_session_bundle"] = (
            AIINDatabase(db_path=session_dir / "aiin_history.db"),
            OfflineRAGEngine(persist_dir=chroma_dir),
            LicenseManager(
                key_path=session_dir / "license.key",
                state_path=session_dir / "license_state.json",
            ),
            MedGemmaClinicalEngine(base_dir=clinical_dir),
            uploads_dir,
        )
    return st.session_state["aiin_session_bundle"]


llm = get_shared_llm()
db, rag, license_mgr, clinical_engine, session_uploads_dir = get_session_engines()


def run_async(coro):
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            new_loop = asyncio.new_event_loop()
            try:
                return new_loop.run_until_complete(coro)
            finally:
                new_loop.close()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


def get_secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, os.getenv(key, default)))
    except Exception:
        return os.getenv(key, default)


def ingest_custom_corporate_file(name: str, raw: bytes) -> dict:
    safe_name = re.sub(r"[^A-Za-z0-9._\- ()]", "_", Path(name).name).strip() or "document.txt"
    sha = hashlib.sha256(raw).hexdigest()
    parsed = parse_document_bytes(safe_name, raw)
    stored_path = session_uploads_dir / safe_name
    stored_path.parent.mkdir(parents=True, exist_ok=True)
    stored_path.write_bytes(raw)

    existing = db.get_document_by_name(safe_name)
    next_ver = 1
    if existing:
        next_ver = int(existing["version"]) + 1 if existing["sha256_hash"] != sha else int(existing["version"])

    chunks = rag.index_document(parsed, version=next_ver)
    return db.upsert_document(
        filename=safe_name,
        file_type=parsed.file_type,
        file_size=len(raw),
        sha256_hash=sha,
        page_count=parsed.page_count,
        chunk_count=chunks,
        summary_preview=parsed.summary_preview,
        raw_text=parsed.full_text,
        stored_path=str(stored_path),
    )


# ---------------------------------------------------------------------------
# Sidebar — MOLAB PAKISTAN Brand Identity & Offline License Manager
# ---------------------------------------------------------------------------
with st.sidebar:
    logo_jpg = FRONTEND_DIR / "assets" / "molab-logo.jpg"
    if logo_jpg.is_file():
        col_l, col_r = st.columns([1, 2.2])
        with col_l:
            st.image(str(logo_jpg), width=64)
        with col_r:
            st.markdown(
                "<div style='padding-top:4px;'><strong style='color:#0A2463;font-size:17px;'>AIIN (AI IN)</strong><br/>"
                "<span style='color:#0D9473;font-size:11px;font-weight:700;letter-spacing:0.08em;'>BY MOLAB PAKISTAN</span></div>",
                unsafe_allow_html=True,
            )

    st.divider()
    lic_status = license_mgr.get_status()
    eff_tier = lic_status["effective_tier"]
    st.markdown(f"**Current Plan:** `{eff_tier}`")
    st.caption("🔒 Private browser session — your uploaded files are isolated and never visible to other visitors.")

    with st.expander("🔑 Upgrade / Activate License Key", expanded=False):
        st.caption("Purchased on Polar.sh? Paste your `AIIN-STD-...` or `AIIN-PRO-...` license key:")
        polar_key_in = st.text_input(
            "Polar License Key",
            placeholder="AIIN-STD-... or AIIN-PRO-...",
            key="sidebar_polar_key",
            label_visibility="collapsed",
        )
        if st.button("Activate License Key", type="primary", use_container_width=True, key="btn_activate_polar"):
            if not polar_key_in.strip():
                st.warning("Paste your Polar license key first.")
            else:
                res = license_mgr.activate_polar_key(polar_key_in.strip(), label="AIIN Web")
                if res["accepted"]:
                    st.success(f"Activated **{res['tier']}** plan via Polar.sh!")
                    st.rerun()
                else:
                    st.error(res["error"])

        st.markdown("---")
        st.caption("Or upload an offline signed `license.key` file (Raast / Bank Transfer / Air-Gapped):")
        uploaded_key = st.file_uploader("Upload license.key", type=["key", "json", "txt"], key="sidebar_key_up")
        if uploaded_key is not None:
            res = license_mgr.install_key_bytes(uploaded_key.getvalue())
            if res["accepted"]:
                st.success(f"Activated {res['verified']['tier']} plan offline!")
                st.rerun()
            else:
                st.error(res["error"])

    st.divider()
    installer_url = get_secret(
        "AIIN_INSTALLER_URL",
        "https://github.com/Seemab-Mehmood/AIIN/releases/download/v2.1.0/AIIN-Setup.exe",
    )
    st.markdown("**Run Privately on Your Computer**")
    st.caption("Download the click-to-install Windows app so all files stay 100% inside your own home, office, or clinic.")
    if installer_url:
        st.link_button("⬇️ Download AIIN Desktop App (.exe)", installer_url, use_container_width=True, type="primary")
    else:
        local_exe = Path(__file__).resolve().parent / "dist" / "AIIN-Setup.exe"
        if local_exe.is_file():
            st.download_button(
                "⬇️ Download AIIN Desktop App (.exe)",
                data=local_exe.read_bytes(),
                file_name="AIIN-Setup.exe",
                mime="application/octet-stream",
                use_container_width=True,
                type="primary",
            )
        else:
            st.info("See the **Plans & Download App** tab for the desktop installer.")


# ---------------------------------------------------------------------------
# Main Clean 4-Tab Navigation (Zero Promotional / Developer Clutter)
# ---------------------------------------------------------------------------
tab_home, tab_app, tab_clinical, tab_pricing = st.tabs(
    [
        "🏠 Welcome & Video",
        "📂 AIIN Workspace",
        "🩺 AIIN Clinical (MedGemma)",
        "💳 Plans, Upgrade & Desktop App",
    ]
)

# ===========================================================================
# TAB 1 — WELCOME & VIDEO ("AIIN = AI IN — AI Into Your Home")
# ===========================================================================
with tab_home:
    st.markdown(
        """
        <div class="molab-hero">
          <div class="molab-pill">AIIN = AI IN · BRINGING AI INTO YOUR HOME</div>
          <h1>AI Into Your Home, Office &amp; Clinic — Safely On Your Own Computer.</h1>
          <p>
            New to <strong>AIIN</strong>? It simply means <strong>"AI IN."</strong> Instead of sending your private family papers,
            business files, or medical records <em>out</em> to someone else's cloud, AIIN brings smart, helpful AI
            <strong>safely inside your own device</strong>. Add only your own files, get clear answers showing the exact page number,
            and delete anything in one click.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            """<div class="molab-card">
            <div style="color:#0D9473;font-size:11px;font-weight:800;letter-spacing:0.12em;">AI INTO YOUR HOME</div>
            <h4 style="margin:6px 0;">Keep Personal Papers Private</h4>
            <p style="font-size:13.5px;color:#475569;">Organize study notes, personal records, receipts, or manuals privately without uploading your life to external servers.</p>
            </div>""",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """<div class="molab-card">
            <div style="color:#0D9473;font-size:11px;font-weight:800;letter-spacing:0.12em;">AI INTO YOUR OFFICE</div>
            <h4 style="margin:6px 0;">Instant Answers For Teams</h4>
            <p style="font-size:13.5px;color:#475569;">Add your handbooks, policies, or spreadsheets so staff get accurate cited answers and write letters or memos in seconds.</p>
            </div>""",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """<div class="molab-card-emerald">
            <div style="color:#054A3D;font-size:11px;font-weight:800;letter-spacing:0.12em;">AI INTO YOUR CLINIC · MOLAB PAKISTAN</div>
            <h4 style="margin:6px 0;">Separate AIIN Clinical (MedGemma)</h4>
            <p style="font-size:13.5px;color:#475569;">Doctors, clinics, and medical learners get a dedicated, isolated space running open-source MedGemma over medical protocols.</p>
            </div>""",
            unsafe_allow_html=True,
        )

    st.markdown("### 🎬 Watch: Why AIIN (\"AI IN — Not Data Out\") & How to Unlock in 60 Seconds")
    st.caption("Music-only visual story (no voiceover): from cloud privacy bans & data breach risks to private local answers, installation, and instant license activation.")
    video_file = FRONTEND_DIR / "assets" / "aiin-explainer.mp4"
    if video_file.is_file():
        st.video(str(video_file))
    else:
        st.warning("Welcome video file not found in assets.")

    st.markdown("### How It Works in 3 Everyday Steps")
    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown(
            """<div class="molab-card">
            <strong style="color:#0D9473;">STEP 1</strong>
            <h4 style="margin:6px 0;">Download &amp; Open Like Any App</h4>
            <p style="font-size:13.5px;color:#475569;">Download the AIIN desktop installer, double-click to install, and click the AIIN icon on your desktop — no coding needed.</p>
            </div>""",
            unsafe_allow_html=True,
        )
    with s2:
        st.markdown(
            """<div class="molab-card">
            <strong style="color:#0D9473;">STEP 2</strong>
            <h4 style="margin:6px 0;">Add Only Your Own Documents</h4>
            <p style="font-size:13.5px;color:#475569;">AIIN starts 100% empty. Drop in your PDFs, Word docs, text notes, or spreadsheets — and delete any document in 1 click anytime.</p>
            </div>""",
            unsafe_allow_html=True,
        )
    with s3:
        st.markdown(
            """<div class="molab-card">
            <strong style="color:#0D9473;">STEP 3</strong>
            <h4 style="margin:6px 0;">Ask, Draft &amp; Upgrade Offline</h4>
            <p style="font-size:13.5px;color:#475569;">Ask questions in plain language with exact page citations. Free forever, with easy offline license key upgrades whenever you need more.</p>
            </div>""",
            unsafe_allow_html=True,
        )

# ===========================================================================
# TAB 2 — AIIN WORKSPACE (100% CUSTOM DATA + DELETE + CHAT / WRITER / HISTORY)
# ===========================================================================
with tab_app:
    st.markdown("### 📂 AIIN Workspace — Your Custom Private Vault")
    st.caption("Starts completely empty. Upload only your own files — delete any individual file or clear everything anytime.")

    uploads = st.file_uploader(
        "Upload your own PDF, DOCX, TXT, MD, or CSV documents",
        type=["pdf", "docx", "txt", "md", "csv"],
        accept_multiple_files=True,
        key="corp_uploader",
    )
    if uploads and st.button("Upload & Index Selected Files", type="primary"):
        prog = st.progress(0, text="Indexing your custom documents...")
        for idx, up in enumerate(uploads, start=1):
            ingest_custom_corporate_file(up.name, up.getvalue())
            prog.progress(int(idx / len(uploads) * 90), text=f"Indexed {up.name}...")
        all_docs = db.list_documents()
        prompts = run_async(llm.generate_starter_prompts(all_docs))
        db.replace_starter_prompts(prompts)
        prog.progress(100, text="Done!")
        st.success(f"Indexed {len(uploads)} custom document(s).")
        st.rerun()

    docs = db.list_documents()
    m1, m2, m3 = st.columns(3)
    m1.metric("Your Uploaded Files", len(docs))
    m2.metric("Indexed Passages", rag.total_chunks())
    m3.metric("Saved Drafts", db.get_stats()["generated_docs"])

    if docs:
        with st.expander(f"Manage Your Uploaded Documents ({len(docs)}) — Delete Anytime", expanded=True):
            for d in docs:
                dc1, dc2, dc3, dc4 = st.columns([4, 1.2, 1.4, 1.1])
                dc1.markdown(f"**{d['filename']}**  \n<span style='font-size:12px;color:#64748B;'>{d['summary_preview'][:100]}</span>", unsafe_allow_html=True)
                dc2.markdown(f"`{d['file_type']}` · v{d['version']}")
                dc3.markdown(f"{d['page_count']}p / {d['chunk_count']} chunks")
                if dc4.button("🗑️ Delete", key=f"del_corp_{d['id']}"):
                    deleted = db.delete_document(d["id"])
                    if deleted:
                        rag.delete_document(deleted["filename"])
                        p = Path(deleted.get("stored_path") or "")
                        if p.is_file():
                            p.unlink(missing_ok=True)
                        rem = db.list_documents()
                        db.replace_starter_prompts(run_async(llm.generate_starter_prompts(rem)) if rem else [])
                    st.toast(f"Deleted {d['filename']}")
                    st.rerun()

            if st.button("🧹 Clear All Workspace Data", key="btn_reset_corp"):
                rag.clear_all()
                db.clear_all_data()
                st.toast("Workspace cleared completely.")
                st.rerun()

    st.divider()
    sub_chat, sub_write, sub_hist = st.tabs(["💬 Cited Q&A Chat (FREE)", "✍️ Writing Assistant (STANDARD)", "🕒 Document History & Diffs (STANDARD)"])

    with sub_chat:
        starter_prompts = db.list_starter_prompts()
        if starter_prompts:
            st.caption("Quick questions generated from your files:")
            scols = st.columns(3)
            for idx, sp in enumerate(starter_prompts[:6]):
                if scols[idx % 3].button(f"{sp['role_label']}: {sp['title']}", key=f"sp_{sp['id']}", use_container_width=True):
                    st.session_state["corp_pending_q"] = sp["prompt"]

        if "corp_messages" not in st.session_state:
            st.session_state["corp_messages"] = []

        for msg in st.session_state["corp_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        user_q = st.chat_input("Ask a question about your uploaded files...") or st.session_state.pop("corp_pending_q", None)
        if user_q:
            st.session_state["corp_messages"].append({"role": "user", "content": user_q})
            chunks = rag.query(user_q, top_k=5)
            ans = run_async(llm.answer_chat(user_q, chunks, channel="streamlit"))
            st.session_state["corp_messages"].append({"role": "assistant", "content": ans["answer"]})
            st.rerun()

    with sub_write:
        if not license_mgr.has_capability("writer"):
            st.info("🔒 **AIIN Standard Feature ($7/mo)** — Subscribe in the **Plans & Desktop App** tab and paste your `AIIN-STD` or `AIIN-PRO` license key in the left sidebar to unlock.")
            st.link_button("💳 Subscribe to AIIN Standard ($7/mo)", POLAR_CHECKOUT_STANDARD_URL, type="primary")
        else:
            w1, w2 = st.columns([1, 1.25])
            with w1:
                doc_type = st.selectbox("Document Type", ["Official Letter", "Internal Memo", "Policy Summary", "SOP"])
                w_title = st.text_input("Document Title / Subject")
                w_recip = st.text_input("Recipient / Audience", placeholder="e.g., All Team Members")
                w_tone = st.selectbox("Tone", ["Executive Corporate", "Formal Compliance", "Clear Internal Briefing"])
                w_inst = st.text_area("What should this document cover?")
                if st.button("Draft With Verified Citations", type="primary", disabled=not (w_title and w_inst)):
                    chunks = rag.query(f"{doc_type} {w_title} {w_inst}", top_k=6)
                    drafted = run_async(
                        llm.draft_document(
                            doc_type=doc_type, title=w_title, recipient=w_recip,
                            instructions=w_inst, tone=w_tone, chunks=chunks
                        )
                    )
                    db.save_generated_doc(
                        doc_type=doc_type, title=w_title, recipient=w_recip,
                        prompt=w_inst, content=drafted["content"],
                        citations=drafted["citations"], engine_used=drafted["engine_used"],
                    )
                    st.session_state["latest_draft"] = drafted["content"]
                    st.success("Draft created and saved to history!")
            with w2:
                draft_val = st.text_area("Live Draft Editor", value=st.session_state.get("latest_draft", ""), height=360)
                if draft_val:
                    st.download_button("⬇️ Download Draft (.txt)", draft_val.encode("utf-8"), file_name="aiin_draft.txt")

    with sub_hist:
        if not license_mgr.has_capability("history"):
            st.info("🔒 **AIIN Standard Feature ($7/mo)** — Subscribe in the **Plans & Desktop App** tab and paste your `AIIN-STD` or `AIIN-PRO` license key in the left sidebar to unlock.")
            st.link_button("💳 Subscribe to AIIN Standard ($7/mo)", POLAR_CHECKOUT_STANDARD_URL, type="primary")
        else:
            bundle = db.get_history_bundle()
            st.markdown(f"**Audit Events:** {len(bundle['timeline'])} · **Policy Update Diffs:** {len(bundle['diffs'])} · **Archived Drafts:** {len(bundle['generated_docs'])}")
            if bundle["diffs"]:
                for df in bundle["diffs"]:
                    with st.expander(f"Update Diff: {df['filename']} (v{df['old_version']} → v{df['new_version']})"):
                        st.code(df["diff_text"], language="diff")
            for ev in bundle["timeline"][:20]:
                st.markdown(f"- `{ev['created_at']}` **{ev['category']}** — {ev['title']}  \n  <span style='font-size:12px;color:#64748B;'>{ev['details']}</span>", unsafe_allow_html=True)

# ===========================================================================
# TAB 3 — AIIN CLINICAL (MOLAB PAKISTAN · ISOLATED MEDGEMMA)
# ===========================================================================
with tab_clinical:
    st.markdown(
        """
        <div class="clinical-banner">
          <div class="molab-pill">MOLAB PAKISTAN · ISOLATED CLINICAL EDITION</div>
          <h2>AIIN Clinical — Powered by Open-Source MedGemma</h2>
          <p style="margin:0;color:rgba(240,253,249,0.92);font-size:13.5px;">
            Completely isolated medical vault (separate from everyday files). Upload your own clinical guidelines,
            hospital protocols, or lab reference sheets — zero fabricated clinical data. Informational decision-support only;
            always verify dosages and thresholds with licensed clinical judgment.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c_uploads = st.file_uploader(
        "Upload your own clinical protocols, guidelines, or lab CSVs",
        type=["pdf", "docx", "txt", "md", "csv"],
        accept_multiple_files=True,
        key="clin_uploader",
    )
    if c_uploads and st.button("Index Into Isolated Clinical Vault", type="primary"):
        for up in c_uploads:
            run_async(clinical_engine.ingest_bytes(up.name, up.getvalue()))
        clinical_engine.refresh_clinical_starter_prompts()
        st.success(f"Indexed {len(c_uploads)} clinical document(s).")
        st.rerun()

    c_docs = clinical_engine.db.list_documents()
    cm1, cm2, cm3 = st.columns(3)
    cm1.metric("Clinical Documents", len(c_docs))
    cm2.metric("Isolated Clinical Passages", clinical_engine.rag.total_chunks())
    _sel_mod = clinical_engine.get_runtime_config()["selected_model"]
    cm3.metric("MedGemma Model", "MedGemma 27B" if "27b" in _sel_mod else "MedGemma 4B")

    if c_docs:
        with st.expander(f"Manage Clinical Documents ({len(c_docs)}) — Delete Anytime", expanded=True):
            for cd in c_docs:
                cc1, cc2, cc3 = st.columns([4.5, 1.5, 1.1])
                cc1.markdown(f"**{cd['filename']}** (`{cd['file_type']}` · v{cd['version']}, {cd['page_count']}p)")
                cc2.markdown(f"{cd['chunk_count']} passages")
                if cc3.button("🗑️ Delete", key=f"del_clin_{cd['id']}"):
                    clinical_engine.delete_document(cd["id"])
                    st.toast(f"Deleted clinical file {cd['filename']}")
                    st.rerun()
            if st.button("🧹 Clear Entire Clinical Vault", key="btn_reset_clin"):
                clinical_engine.reset_vault()
                st.toast("Clinical vault cleared.")
                st.rerun()

    c_tab_qa, c_tab_draft, c_tab_rt = st.tabs(["🩺 MedGemma Clinical Q&A", "📋 SOAP & Discharge Drafting", "⚙️ Connect Open-Source MedGemma"])

    with c_tab_qa:
        clin_mode = st.selectbox(
            "Clinical Focus Mode",
            ["Clinical Q&A", "Triage & Red-Flag Review", "Lab & Renal Dosing Check", "Patient Education Plain Language"],
        )
        if "clin_messages" not in st.session_state:
            st.session_state["clin_messages"] = []
        for msg in st.session_state["clin_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        clin_q = st.chat_input("Ask MedGemma strictly over your uploaded clinical documents...")
        if clin_q:
            st.session_state["clin_messages"].append({"role": "user", "content": clin_q})
            res = run_async(clinical_engine.clinical_chat(clin_q, clinical_mode=clin_mode))
            st.session_state["clin_messages"].append({"role": "assistant", "content": res["answer"]})
            st.rerun()

    with c_tab_draft:
        cd_type = st.selectbox("Clinical Document Format", ["SOAP Note Draft", "Patient Discharge Instructions", "Protocol & Triage Checklist", "Clinical Guideline Summary"])
        cd_title = st.text_input("Clinical Topic / Case Title")
        cd_ctx = st.text_area("De-Identified Clinical Context")
        if st.button("Generate Cited Clinical Draft", type="primary", disabled=not (cd_title and cd_ctx)):
            saved = run_async(clinical_engine.generate_clinical_document(doc_type=cd_type, title=cd_title, clinical_context=cd_ctx))
            st.session_state["clin_draft_out"] = saved["content"]
        if st.session_state.get("clin_draft_out"):
            st.text_area("Generated Clinical Draft", st.session_state["clin_draft_out"], height=320)

    with c_tab_rt:
        cfg = clinical_engine.get_runtime_config()
        sel_model = st.selectbox("Open-Source MedGemma Model", ["google/medgemma-4b-it", "google/medgemma-27b-text-it"], index=0 if "4b" in cfg["selected_model"] else 1)
        api_url = st.text_input("Self-Hosted MedGemma vLLM / Ollama API URL (Optional)", value=cfg.get("api_url", ""), placeholder="e.g., https://your-gpu-medgemma-endpoint or http://127.0.0.1:8001")
        if st.button("Save MedGemma Connection", type="primary"):
            clinical_engine.save_runtime_config({"selected_model": sel_model, "api_url": api_url.strip()})
            st.success("Saved MedGemma runtime settings.")
        st.caption("Run locally on your clinic computer with `ollama run alibayram/medgemma:4b` or on a GPU server with `vllm serve google/medgemma-4b-it --port 8001`.")

# ===========================================================================
# TAB 4 — PLANS, FEE PAYMENT, HOW UPGRADE WORKS & NATIVE DESKTOP INSTALLER
# ===========================================================================
with tab_pricing:
    st.markdown("### 💳 Simple Plans & Instant License Key Activation")
    checkout_std = get_secret("AIIN_CHECKOUT_STANDARD_URL", POLAR_CHECKOUT_STANDARD_URL)
    checkout_prem = get_secret("AIIN_CHECKOUT_PREMIUM_URL", POLAR_CHECKOUT_PREMIUM_URL)

    p1, p2, p3 = st.columns(3)
    with p1:
        st.markdown(
            """<div class="molab-card">
            <strong style="color:#125B9A;">FREE FOREVER</strong>
            <div class="price-big">$0</div>
            <p style="font-size:13px;color:#475569;">Use privately on your own computer forever.</p>
            <ul style="font-size:13px;color:#475569;padding-left:18px;">
              <li>Native Desktop App (click-to-install .exe)</li>
              <li>Upload &amp; Delete your own custom files</li>
              <li>Cited Q&amp;A Chat with exact page numbers</li>
              <li>Portable .brain backup &amp; transfer</li>
            </ul></div>""",
            unsafe_allow_html=True,
        )
        st.link_button("⬇️ Download Free Desktop App", installer_url, use_container_width=True)
    with p2:
        st.markdown(
            """<div class="molab-card">
            <strong style="color:#0A2463;">AIIN STANDARD</strong>
            <div class="price-big">$7 <span style="font-size:1rem;font-weight:600;color:#64748B;">/ mo</span></div>
            <p style="font-size:13px;color:#475569;">For homes &amp; offices drafting official documents &amp; tracking updates.</p>
            <ul style="font-size:13px;color:#475569;padding-left:18px;">
              <li>Everything in Free Forever</li>
              <li>Writing Studio (Letters, Memos, Policies, SOPs)</li>
              <li>Automatic History &amp; Policy Update Diffs</li>
              <li>Instant <code>AIIN-STD</code> license key via Polar.sh</li>
            </ul></div>""",
            unsafe_allow_html=True,
        )
        st.link_button("💳 Subscribe to Standard ($7/mo)", checkout_std, use_container_width=True)
    with p3:
        st.markdown(
            """<div class="molab-card-emerald">
            <strong style="color:#0D9473;">AIIN PREMIUM + CLINICAL</strong>
            <div class="price-big">$15 <span style="font-size:1rem;font-weight:600;color:#64748B;">/ mo</span></div>
            <p style="font-size:13px;color:#475569;">Complete office studio + MOLAB PAKISTAN Clinical MedGemma.</p>
            <ul style="font-size:13px;color:#475569;padding-left:18px;">
              <li>Everything in AIIN Standard</li>
              <li>Visual Training Slides &amp; Voiceover Bot Studio</li>
              <li>Full AIIN Clinical Pro (MedGemma 4B / 27B)</li>
              <li>Instant <code>AIIN-PRO</code> multi-device license key</li>
            </ul></div>""",
            unsafe_allow_html=True,
        )
        st.link_button("💳 Subscribe to Premium + Clinical ($15/mo)", checkout_prem, use_container_width=True, type="primary")

    st.divider()
    pay_col, how_col = st.columns([1.15, 1])
    with pay_col:
        st.markdown("#### Instant Card Checkout (Global) or Local Pakistan Transfer")
        b1, b2 = st.columns(2)
        b1.link_button("💳 Buy Standard — $7/mo (Polar.sh)", checkout_std, use_container_width=True)
        b2.link_button("💳 Buy Premium + Clinical — $15/mo", checkout_prem, use_container_width=True, type="primary")

        st.caption("Paying locally in Pakistan via Raast, JazzCash, EasyPaisa, or Bank Transfer (IBAN)? Generate a payment reference below to receive an offline `license.key` file:")
        with st.form("st_sub_form"):
            f_tier = st.selectbox("Select Plan", ["STANDARD ($7/mo)", "PREMIUM ($15/mo)"])
            f_org = st.text_input("Your Name, Office, or Clinic")
            f_email = st.text_input("Email Address (for license.key delivery)")
            f_method = st.selectbox("Local Payment Method", ["Raast / JazzCash / EasyPaisa (Pakistan)", "Bank Transfer / IBAN (Pakistan & SWIFT)", "International Card (Polar.sh)"])
            submitted = st.form_submit_button("Generate Payment Reference")
            if submitted:
                if not f_org.strip() or not f_email.strip():
                    st.error("Please enter your name/organization and email.")
                else:
                    clean_tier = "PREMIUM" if "PREMIUM" in f_tier else "STANDARD"
                    amt = 15 if clean_tier == "PREMIUM" else 7
                    ref = f"AIIN-SUB-{clean_tier[:4]}-{secrets.token_hex(3).upper()}"
                    db.create_subscription_order(
                        order_ref=ref, tier=clean_tier, billing_cycle="monthly",
                        amount_usd=amt, organization=f_org.strip(), email=f_email.strip(),
                        payment_method=f_method,
                    )
                    st.success(f"Order Reference **{ref}** registered for **{clean_tier}** (${amt}/mo USD). Quote `{ref}` when completing transfer to receive your signed offline `license.key` via email!")

    with how_col:
        st.markdown("#### How Upgrading Your Desktop App Works")
        st.markdown(
            """
            1. **Click Subscribe & Pay** — Complete checkout in seconds via **Polar.sh** (Visa, Mastercard, Apple Pay).
            2. **Get Your License Key Instantly** — Polar displays and emails your personal key (`AIIN-STD-...` or `AIIN-PRO-...`) right away.
            3. **Paste It Into Your AIIN App** — Open AIIN on your computer → click **License / Upgrade** → paste your key and click **Activate**.
            4. **Keep Working Privately Offline** — AIIN verifies your key once and saves a signed local offline license on your PC. None of your files ever leave your computer.
            """
        )
        st.markdown("#### Download Native Desktop App (No ZIP Headaches)")
        st.caption("Just like installing Antigravity or Chrome: download `AIIN-Setup.exe`, double-click Next → Install → Finish, and click the AIIN icon on your desktop.")
        st.link_button("⬇️ Download AIIN-Setup.exe (Windows App)", installer_url, type="primary", use_container_width=True)
