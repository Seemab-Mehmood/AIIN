"""FastAPI Backend Server for AIIN & AIIN Clinical (by MOLAB PAKISTAN).

Clean route architecture (100% custom user data — zero fabricated sample data):
- `/`                 -> Public Product Website (Google-Sites embeddable: Video, Pricing, Fee Payment, Local Setup)
- `/app`              -> AIIN Corporate Local Workspace (Upload/Delete custom docs, Chat, Writer, Diffs, Studio)
- `/clinical`         -> Isolated AIIN Clinical · Molab Pakistan · MedGemma Open-Source
- `/portal`           -> Standalone Public/Intranet Knowledge & Media Portal
- `/onboard`          -> Shareable Local LAN Staff Onboarding Chat
- `/embed` & `/embed.js` -> 1-Line Floating Website Chat & Media Bubble
- `/social-toolkit`   -> Instagram & LinkedIn Brand Toolkit
- `/healthz`          -> Production health check
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.brain_io import (
    export_brain_archive,
    import_brain_archive,
    sync_skill_markdown,
)
from backend.clinical_engine import MedGemmaClinicalEngine
from backend.config import (
    APP_NAME,
    APP_VERSION,
    BACKEND_DIR,
    DATA_DIR,
    DEFAULT_PORT,
    EXPORTS_DIR,
    FRONTEND_DIR,
    ROOT_DIR,
    SKILLS_DIR,
    SUPPORTED_EXTENSIONS,
    UPLOADS_DIR,
    ensure_directories,
    get_local_lan_ip,
)
from backend.database import AIINDatabase
from backend.license import (
    DEV_MODE,
    POLAR_CHECKOUT_PREMIUM_URL,
    POLAR_CHECKOUT_STANDARD_URL,
    POLAR_ORGANIZATION_ID,
    LicenseManager,
    generate_signed_license_key,
)
from backend.license_webhook import (
    issue_and_email_paid_license,
    verify_paddle_signature,
    verify_polar_signature,
    verify_stripe_signature,
)
from backend.llm_engine import LocalInferenceEngine
from backend.parsers import parse_document_bytes
from backend.rag_engine import OfflineRAGEngine
from backend.social_toolkit import (
    build_social_kit_zip_bytes,
    list_social_assets_metadata,
    render_social_svg,
)

ensure_directories()

db = AIINDatabase()
rag = OfflineRAGEngine()
llm = LocalInferenceEngine()
license_mgr = LicenseManager()
clinical_engine = MedGemmaClinicalEngine()

PUBLIC_SETTINGS_PATH = DATA_DIR / "public_settings.json"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    db.init_schema()
    sync_skill_markdown(db)
    clinical_engine.sync_clinical_skill_md()
    yield
    rag.close()
    clinical_engine.close()


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Local-First Corporate Intelligence Workspace & Isolated AIIN Clinical (MedGemma Open-Source) by MOLAB PAKISTAN.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def allow_google_sites_embed(request: Request, call_next):
    response = await call_next(request)
    # Allow embedding inside Google Sites and corporate intranets cleanly
    response.headers["Content-Security-Policy"] = "frame-ancestors *"
    if "x-frame-options" in response.headers:
        del response.headers["x-frame-options"]
    return response


app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")
app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")


# ---------------------------------------------------------------------------
# Pydantic Request Schemas
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(default="default", max_length=64)
    channel: str = Field(default="workspace", max_length=32)
    filename_filter: str | None = Field(default=None, max_length=260)


class WriteDocRequest(BaseModel):
    doc_type: str = Field(..., description="Official Letter | Internal Memo | Policy Summary | SOP")
    title: str = Field(..., min_length=2, max_length=200)
    recipient: str = Field(default="", max_length=160)
    instructions: str = Field(..., min_length=3, max_length=4000)
    tone: str = Field(default="Executive Corporate", max_length=80)
    reference_filename: str | None = Field(default=None, max_length=260)


class StudioGenerateRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=260)
    avatar_persona: str = Field(default="AIIN Executive Trainer", max_length=100)
    audience: str = Field(default="All Staff & New Hires", max_length=140)


class PublishToggleRequest(BaseModel):
    published: bool


class DemoToggleRequest(BaseModel):
    enabled: bool


class SampleKeyRequest(BaseModel):
    tier: str = Field(default="PREMIUM")
    organization: str = Field(default="Local Workstation")


class PublicUrlRequest(BaseModel):
    public_url: str = Field(default="", max_length=300)


class ClinicalChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    clinical_mode: str = Field(default="Clinical Q&A", max_length=80)
    filename_filter: str | None = Field(default=None, max_length=260)


class ClinicalDraftRequest(BaseModel):
    doc_type: str = Field(default="SOAP Note Draft", max_length=80)
    title: str = Field(..., min_length=2, max_length=200)
    clinical_context: str = Field(..., min_length=3, max_length=4000)
    reference_filename: str | None = Field(default=None, max_length=260)


class ClinicalConfigRequest(BaseModel):
    selected_model: str | None = None
    api_url: str | None = None
    api_key: str | None = None
    ollama_model: str | None = None
    litert_path: str | None = None


class SubscriptionOrderRequest(BaseModel):
    tier: str = Field(..., description="STANDARD | PREMIUM")
    billing_cycle: str = Field(default="monthly", description="monthly | annual")
    organization: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=4, max_length=180)
    payment_method: str = Field(default="Card (Polar.sh)", max_length=80)
    notes: str = Field(default="", max_length=500)


class PolarKeyActivateRequest(BaseModel):
    key: str = Field(..., min_length=6, max_length=200)
    label: str = Field(default="", max_length=80)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _require_capability(feature: str) -> None:
    if not license_mgr.has_capability(feature):
        needed = license_mgr.required_tier_for(feature)
        raise HTTPException(
            status_code=403,
            detail={
                "code": "TIER_LOCKED",
                "feature": feature,
                "required_tier": needed,
                "message": (
                    f"This module requires an AIIN {needed} subscription. "
                    "Paste your Polar.sh license key (AIIN-STD / AIIN-PRO) or upload a signed license.key under License Activation."
                ),
            },
        )


def _safe_filename(name: str) -> str:
    base = Path(name or "document.txt").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ()]", "_", base).strip()
    return cleaned or "document.txt"


async def _ingest_file_bytes(filename: str, raw_bytes: bytes) -> dict[str, Any]:
    safe_name = _safe_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported format '{ext}' for {safe_name}. Supported: PDF, DOCX, TXT, MD, CSV."
        )
    if not raw_bytes:
        raise ValueError(f"File '{safe_name}' is empty.")

    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    parsed = parse_document_bytes(safe_name, raw_bytes)

    stored_path = UPLOADS_DIR / safe_name
    stored_path.parent.mkdir(parents=True, exist_ok=True)
    stored_path.write_bytes(raw_bytes)

    existing = db.get_document_by_name(safe_name)
    next_version = 1
    if existing:
        next_version = (
            int(existing["version"]) + 1
            if existing["sha256_hash"] != sha256_hash
            else int(existing["version"])
        )

    chunk_count = rag.index_document(parsed, version=next_version)
    record = db.upsert_document(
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
    return record


def _get_configured_public_url() -> str:
    if PUBLIC_SETTINGS_PATH.exists():
        try:
            saved = json.loads(PUBLIC_SETTINGS_PATH.read_text(encoding="utf-8"))
            val = str(saved.get("public_url") or "").strip().rstrip("/")
            if val:
                return val
        except Exception:
            pass
    explicit = os.getenv("AIIN_PUBLIC_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip().rstrip("/")
    if railway_domain:
        return f"https://{railway_domain}"
    return ""


def _resolve_public_base(request: Request, explicit_url: str = "") -> str:
    if explicit_url and explicit_url.strip():
        return explicit_url.strip().rstrip("/")
    configured = _get_configured_public_url()
    if configured:
        return configured
    fwd_host = request.headers.get("x-forwarded-host")
    fwd_proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    if fwd_host:
        return f"{fwd_proto}://{fwd_host}".rstrip("/")
    return str(request.base_url).rstrip("/")


def _share_urls(request: Request) -> dict[str, str]:
    lan_ip = get_local_lan_ip()
    port = request.url.port or DEFAULT_PORT
    scheme = request.url.scheme or "http"
    lan_base = f"{scheme}://{lan_ip}:{port}"
    local_base = f"{scheme}://127.0.0.1:{port}"
    public_base = _resolve_public_base(request)
    return {
        "lan_ip": lan_ip,
        "port": str(port),
        "lan_base": lan_base,
        "local_base": local_base,
        "public_base": public_base,
        "configured_public_url": _get_configured_public_url(),
        "website_url": public_base,
        "app_url": f"{public_base}/app",
        "onboard_url": f"{lan_base}/onboard",
        "portal_url": f"{public_base}/portal",
        "clinical_url": f"{public_base}/clinical",
        "social_toolkit_url": f"{public_base}/social-toolkit",
        "embed_url": f"{public_base}/embed",
        "embed_script_url": f"{public_base}/embed.js",
    }


# ---------------------------------------------------------------------------
# Web Pages & Embed Script Routes
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
async def serve_landing() -> FileResponse:
    """Public Google-Sites-embeddable product website."""
    return FileResponse(FRONTEND_DIR / "landing.html")


@app.get("/app", include_in_schema=False)
async def serve_workspace_app() -> FileResponse:
    """Interactive AIIN Corporate Desktop Web Application."""
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/clinical", include_in_schema=False)
async def serve_clinical() -> FileResponse:
    """Isolated AIIN Clinical (Molab Pakistan · MedGemma Open-Source)."""
    return FileResponse(FRONTEND_DIR / "clinical.html")


@app.get("/onboard", include_in_schema=False)
async def serve_onboard() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "onboard.html")


@app.get("/portal", include_in_schema=False)
async def serve_portal() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "portal.html")


@app.get("/embed", include_in_schema=False)
async def serve_embed() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "embed.html")


@app.get("/embed.js", include_in_schema=False)
async def serve_embed_js() -> FileResponse:
    return FileResponse(
        FRONTEND_DIR / "js" / "embed.js",
        media_type="application/javascript; charset=utf-8",
    )


@app.get("/social-toolkit", include_in_schema=False)
async def serve_social_toolkit() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "social.html")


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "corporate_docs": db.get_stats()["documents"],
        "clinical_docs": clinical_engine.db.get_stats()["documents"],
        "explainer_video_ready": (FRONTEND_DIR / "assets" / "aiin-explainer.mp4").is_file(),
    }


# ---------------------------------------------------------------------------
# Pricing, Subscription Fee Payment & Global Local Runner Kit
# ---------------------------------------------------------------------------
@app.get("/api/pricing")
async def api_pricing(request: Request) -> dict[str, Any]:
    public_base = _resolve_public_base(request)
    return {
        "currency": "USD",
        "brand": "AIIN & AIIN Clinical by MOLAB PAKISTAN",
        "contact_email": os.getenv("AIIN_BILLING_EMAIL", "billing@molabpakistan.org"),
        "checkout_urls": {
            "STANDARD": os.getenv("AIIN_CHECKOUT_STANDARD_URL", ""),
            "PREMIUM": os.getenv("AIIN_CHECKOUT_PREMIUM_URL", ""),
        },
        "payment_methods": [
            {
                "id": "card_polar",
                "label": "International Card / Apple Pay (Polar.sh — Instant Key)",
                "instructions": "Pay securely via Polar.sh (Visa, Mastercard, Apple Pay). Your AIIN-STD or AIIN-PRO license key is delivered instantly on checkout and by email.",
            },
            {
                "id": "bank_wire",
                "label": "Bank Transfer / IBAN (Pakistan & International SWIFT)",
                "instructions": "Include your generated Order Reference (AIIN-SUB-...) in the bank transfer memo and email the receipt to receive your cryptographically signed offline license.key within 2 hours.",
            },
            {
                "id": "pk_mobile",
                "label": "Local PK Transfer (Raast / JazzCash / EasyPaisa)",
                "instructions": "Available for clinics, universities, and offices across Pakistan. Quote your Order Reference (AIIN-SUB-...) for same-day license.key activation.",
            },
        ],
        "polar_organization_id": POLAR_ORGANIZATION_ID,
        "checkout_urls": {
            "STANDARD": os.getenv("AIIN_CHECKOUT_STANDARD_URL", POLAR_CHECKOUT_STANDARD_URL),
            "PREMIUM": os.getenv("AIIN_CHECKOUT_PREMIUM_URL", POLAR_CHECKOUT_PREMIUM_URL),
        },
        "tiers": [
            {
                "id": "FREE",
                "name": "Community / Free",
                "monthly_usd": 0,
                "annual_usd": 0,
                "checkout_url": "",
                "tagline": "Run 100% locally on your own custom documents forever.",
                "features": [
                    "Native click-to-install desktop app (Windows / Mac / Linux)",
                    "Upload & delete custom PDF, DOCX, TXT, CSV files",
                    "Cited Onboarding & Archive Chat ([Source: file, Page X])",
                    "Local LAN /onboard sharing & /portal + /embed widget",
                    "Portable .brain ZIP export & import across PCs",
                ],
            },
            {
                "id": "STANDARD",
                "name": "AIIN Standard",
                "monthly_usd": 7,
                "annual_usd": 70,
                "checkout_url": os.getenv("AIIN_CHECKOUT_STANDARD_URL", POLAR_CHECKOUT_STANDARD_URL),
                "tagline": "For homes & teams drafting official documents and tracking policy diffs.",
                "features": [
                    "Everything in Community / Free",
                    "Split-Screen Writing & Documentation Assistant (Letters, Memos, Policies, SOPs)",
                    "SQLite History & Document Diff Tracker (SHA-256 versioning + line diffs)",
                    "Instant AIIN-STD Polar license key + offline activation",
                    "Email setup & migration support",
                ],
            },
            {
                "id": "PREMIUM",
                "name": "AIIN Premium + Clinical",
                "monthly_usd": 15,
                "annual_usd": 150,
                "checkout_url": os.getenv("AIIN_CHECKOUT_PREMIUM_URL", POLAR_CHECKOUT_PREMIUM_URL),
                "tagline": "Full visual SOP training studio + dedicated MedGemma Clinical suite.",
                "features": [
                    "Everything in AIIN Standard",
                    "Visual & Video Bot Studio (Slide decks, voiceover scripts & avatar presenter)",
                    "Dedicated AIIN Clinical (MOLAB PAKISTAN) with open-source MedGemma 4B/27B support",
                    "Instant AIIN-PRO Polar license key + multi-device activation",
                    "Clinical administrative templates (SOAP outlines, checklists, discharge drafts)",
                ],
            },
        ],
        "upgrade_steps": [
            "Click Subscribe on AIIN Standard ($7/mo) or AIIN Premium + Clinical ($15/mo) to complete checkout on Polar.sh.",
            "Copy your AIIN-STD or AIIN-PRO license key right from the checkout receipt (also emailed automatically).",
            "Open your AIIN desktop app, click the License button in the top-right header, and paste your license key.",
            "AIIN activates immediately and caches a signed offline key on your computer — all your documents stay untouched.",
        ],
        "share": _share_urls(request),
        "public_base": public_base,
    }


@app.post("/api/subscriptions/order")
async def api_create_subscription_order(req: SubscriptionOrderRequest) -> dict[str, Any]:
    tier = req.tier.upper().strip()
    if tier not in {"STANDARD", "PREMIUM"}:
        raise HTTPException(status_code=400, detail="Paid subscription tier must be STANDARD or PREMIUM.")
    cycle = "annual" if req.billing_cycle.lower().strip() == "annual" else "monthly"
    prices = {
        ("STANDARD", "monthly"): 7,
        ("STANDARD", "annual"): 70,
        ("PREMIUM", "monthly"): 15,
        ("PREMIUM", "annual"): 150,
    }
    amount = prices[(tier, cycle)]
    order_ref = f"AIIN-SUB-{tier[:4]}-{secrets.token_hex(3).upper()}"
    saved = db.create_subscription_order(
        order_ref=order_ref,
        tier=tier,
        billing_cycle=cycle,
        amount_usd=amount,
        organization=req.organization.strip(),
        email=req.email.strip(),
        payment_method=req.payment_method.strip(),
        notes=req.notes.strip(),
    )
    default_url = POLAR_CHECKOUT_PREMIUM_URL if tier == "PREMIUM" else POLAR_CHECKOUT_STANDARD_URL
    checkout_url = os.getenv(f"AIIN_CHECKOUT_{tier}_URL", default_url)
    return {
        "order": saved,
        "checkout_url": checkout_url,
        "next_steps": (
            f"Order {order_ref} recorded for {tier} ({cycle}, ${amount} USD). "
            "Complete payment using your selected method and quote this reference to receive your signed offline Ed25519 license.key, "
            "then upload it under License Activation in your local AIIN app."
        ),
    }


@app.get("/api/subscriptions/orders")
async def api_list_subscription_orders() -> dict[str, Any]:
    return {"orders": db.list_subscription_orders()}


@app.post("/api/webhooks/polar")
async def webhook_polar(request: Request) -> dict[str, Any]:
    """Optional Polar.sh webhook -> also emails a signed offline Ed25519 license.key."""
    raw = await request.body()
    if not verify_polar_signature(
        raw,
        request.headers.get("webhook-id", ""),
        request.headers.get("webhook-timestamp", ""),
        request.headers.get("webhook-signature", ""),
    ):
        raise HTTPException(status_code=401, detail="Invalid Polar webhook signature.")

    event = json.loads(raw.decode("utf-8"))
    event_type = str(event.get("type") or "")
    if event_type not in {"order.paid", "subscription.active"}:
        return {"ignored": True, "type": event_type}

    data = event.get("data") or {}
    customer = data.get("customer") or {}
    product = data.get("product") or {}
    meta = {**(product.get("metadata") or {}), **(data.get("metadata") or {})}
    buyer_email = str(customer.get("email") or data.get("customer_email") or "").strip()
    buyer_name = str(meta.get("organization") or customer.get("name") or buyer_email).strip()
    prod_name = str(product.get("name") or "").lower()
    tier = "PREMIUM" if (str(meta.get("tier", "")).upper() == "PREMIUM" or "premium" in prod_name or "clinical" in prod_name) else "STANDARD"
    annual = str(meta.get("billing_cycle", "")).lower() == "annual" or "year" in prod_name

    if not buyer_email:
        raise HTTPException(status_code=400, detail="Missing customer email in Polar payload.")

    result = await issue_and_email_paid_license(
        buyer_email=buyer_email, organization=buyer_name, tier=tier, annual=annual
    )
    db.log_audit(
        event_type="license_auto_issued",
        category="Subscriptions",
        title=f"Auto-issued {tier} license.key to {buyer_email}",
        details=f"Provider: Polar.sh · License ID: {result['license_id']}",
    )
    return {"issued": True, **result}


@app.post("/api/webhooks/paddle")
async def webhook_paddle(request: Request) -> dict[str, Any]:
    """Optional Paddle Billing webhook -> signs Ed25519 license.key & emails customer."""
    raw = await request.body()
    sig = request.headers.get("Paddle-Signature", "")
    if not verify_paddle_signature(raw, sig):
        raise HTTPException(status_code=401, detail="Invalid Paddle webhook signature.")

    event = json.loads(raw.decode("utf-8"))
    event_type = str(event.get("event_type") or "")
    if event_type not in {"transaction.completed", "subscription.activated"}:
        return {"ignored": True, "event_type": event_type}

    data = event.get("data") or {}
    custom = data.get("custom_data") or {}
    buyer_email = str(custom.get("email") or data.get("customer_email") or "").strip()
    buyer_name = str(custom.get("organization") or buyer_email).strip()
    tier = "PREMIUM" if str(custom.get("tier", "")).upper() == "PREMIUM" else "STANDARD"
    annual = str(custom.get("billing_cycle", "")).lower() == "annual"

    if not buyer_email:
        raise HTTPException(status_code=400, detail="Missing buyer email in Paddle payload.")

    result = await issue_and_email_paid_license(
        buyer_email=buyer_email, organization=buyer_name, tier=tier, annual=annual
    )
    db.log_audit(
        event_type="license_auto_issued",
        category="Subscriptions",
        title=f"Auto-issued {tier} license.key to {buyer_email}",
        details=f"Provider: Paddle · License ID: {result['license_id']}",
    )
    return {"issued": True, **result}


@app.post("/api/webhooks/stripe")
async def webhook_stripe(request: Request) -> dict[str, Any]:
    """Automated Stripe checkout.session.completed webhook -> signs Ed25519 license.key & emails customer."""
    raw = await request.body()
    sig = request.headers.get("Stripe-Signature", "")
    if not verify_stripe_signature(raw, sig):
        raise HTTPException(status_code=401, detail="Invalid Stripe webhook signature.")

    event = json.loads(raw.decode("utf-8"))
    if event.get("type") != "checkout.session.completed":
        return {"ignored": True, "type": event.get("type")}

    obj = event.get("data", {}).get("object", {})
    details = obj.get("customer_details") or {}
    meta = obj.get("metadata") or {}
    buyer_email = str(details.get("email") or obj.get("customer_email") or "").strip()
    buyer_name = str(meta.get("organization") or details.get("name") or buyer_email).strip()
    tier = "PREMIUM" if str(meta.get("tier", "")).upper() == "PREMIUM" else "STANDARD"
    annual = str(meta.get("billing_cycle", "")).lower() == "annual"

    if not buyer_email:
        raise HTTPException(status_code=400, detail="Missing customer email in Stripe session.")

    result = await issue_and_email_paid_license(
        buyer_email=buyer_email, organization=buyer_name, tier=tier, annual=annual
    )
    db.log_audit(
        event_type="license_auto_issued",
        category="Subscriptions",
        title=f"Auto-issued {tier} license.key to {buyer_email}",
        details=f"Provider: Stripe · License ID: {result['license_id']}",
    )
    return {"issued": True, **result}


@app.get("/api/download-local-kit")
async def api_download_local_kit() -> Response:
    """Package a clean, zero-sample-data local setup kit so anyone globally can run AIIN locally."""
    buf = io.BytesIO()
    skip_parts = {"__pycache__", ".venv", "data", "exports", ".git"}

    quickstart = """# AIIN & AIIN Clinical (by MOLAB PAKISTAN) — Global Local Quickstart

Run 100% privately on your own Windows, macOS, or Linux machine with your own custom documents.

## Option 1 — Python (Windows / macOS / Linux)
1. Install Python 3.11 or 3.12 (https://python.org).
2. Create a virtual environment and install dependencies:
   python -m venv .venv
   # Windows:
   .venv\\Scripts\\pip install -r requirements.txt
   .venv\\Scripts\\python -m uvicorn backend.main:app --host 0.0.0.0 --port 8080
   # macOS / Linux:
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn backend.main:app --host 0.0.0.0 --port 8080
3. Open http://127.0.0.1:8080/app (AIIN Workspace) or http://127.0.0.1:8080/clinical (AIIN Clinical · MedGemma).

## Option 2 — Docker (One Command Anywhere)
   docker compose up -d --build

## Option 3 — Attach Open-Source MedGemma Locally (Optional)
   ollama run alibayram/medgemma:4b
   # Or on GPU with vLLM:
   vllm serve google/medgemma-4b-it --host 127.0.0.1 --port 8001 --dtype bfloat16

## Upgrading Your Local Subscription Offline
1. Click the top-right License badge inside http://127.0.0.1:8080/app.
2. Upload the Ed25519-signed license.key file you received after payment.
3. STANDARD or PREMIUM modules unlock immediately without internet access.
"""

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("AIIN_Local/QUICKSTART_RUN_LOCALLY.md", quickstart.encode("utf-8"))
        for folder in (BACKEND_DIR, FRONTEND_DIR, SKILLS_DIR):
            if not folder.exists():
                continue
            for file_path in sorted(folder.rglob("*")):
                if not file_path.is_file():
                    continue
                if any(part in skip_parts for part in file_path.parts):
                    continue
                if file_path.suffix in {".pyc", ".pyo"}:
                    continue
                rel = file_path.relative_to(ROOT_DIR).as_posix()
                zf.write(file_path, arcname=f"AIIN_Local/{rel}")

        for single in (
            "requirements.txt",
            "Dockerfile",
            "docker-compose.yml",
            "start_aiin.bat",
            "start_aiin.ps1",
            "AGENTS.md",
            "DEPLOY_LIVE.md",
        ):
            p = ROOT_DIR / single
            if p.is_file():
                zf.write(p, arcname=f"AIIN_Local/{single}")

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="AIIN_Local_Runner.zip"'},
    )


# ---------------------------------------------------------------------------
# System Status & Public URL Configuration
# ---------------------------------------------------------------------------
@app.get("/api/status")
async def api_status(request: Request) -> dict[str, Any]:
    engine_info = await llm.get_engine_info()
    stats = db.get_stats()
    stats["chroma_chunks"] = rag.total_chunks()
    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "engine": engine_info,
        "license": license_mgr.get_status(),
        "stats": stats,
        "documents": db.list_documents(),
        "starter_prompts": db.list_starter_prompts(),
        "studio_projects": db.list_studio_projects(),
        "share": _share_urls(request),
    }


@app.post("/api/public-url")
async def api_set_public_url(req: PublicUrlRequest, request: Request) -> dict[str, Any]:
    clean = req.public_url.strip().rstrip("/")
    PUBLIC_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_SETTINGS_PATH.write_text(json.dumps({"public_url": clean}, indent=2), encoding="utf-8")
    return {"public_url": clean, "share": _share_urls(request)}


# ---------------------------------------------------------------------------
# Custom Data Ingestion, Document Deletion & Vault Reset
# ---------------------------------------------------------------------------
@app.post("/api/ingest")
async def api_ingest(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="No files provided for ingestion.")

    processed: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for upload in files:
        raw = await upload.read()
        try:
            rec = await _ingest_file_bytes(upload.filename or "untitled.txt", raw)
            processed.append(rec)
        except Exception as exc:
            errors.append({"filename": upload.filename or "unknown", "error": str(exc)})

    if not processed and errors:
        raise HTTPException(status_code=400, detail={"message": "Failed to ingest files.", "errors": errors})

    all_docs = db.list_documents()
    generated_prompts = await llm.generate_starter_prompts(all_docs)
    saved_prompts = db.replace_starter_prompts(generated_prompts)
    sync_skill_markdown(db)

    stats = db.get_stats()
    stats["chroma_chunks"] = rag.total_chunks()

    return {
        "status": "complete",
        "progress": 100,
        "processed": processed,
        "errors": errors,
        "starter_prompts": saved_prompts,
        "documents": all_docs,
        "stats": stats,
    }


@app.delete("/api/documents/{doc_id}")
async def api_delete_document(doc_id: int) -> dict[str, Any]:
    deleted = db.delete_document(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")

    removed_chunks = rag.delete_document(deleted["filename"])
    stored_path = Path(deleted.get("stored_path") or "")
    if stored_path.is_file():
        try:
            stored_path.unlink()
        except OSError:
            pass

    remaining = db.list_documents()
    if remaining:
        prompts = await llm.generate_starter_prompts(remaining)
        db.replace_starter_prompts(prompts)
    else:
        db.replace_starter_prompts([])
    sync_skill_markdown(db)

    stats = db.get_stats()
    stats["chroma_chunks"] = rag.total_chunks()
    return {
        "deleted": True,
        "filename": deleted["filename"],
        "removed_chunks": removed_chunks,
        "documents": remaining,
        "stats": stats,
    }


@app.post("/api/reset-workspace")
async def api_reset_workspace() -> dict[str, Any]:
    """Permanently clear all corporate documents, vectors, drafts, diffs, and chat logs."""
    rag.clear_all()
    db.clear_all_data()
    if UPLOADS_DIR.exists():
        for p in UPLOADS_DIR.iterdir():
            if p.is_file():
                try:
                    p.unlink()
                except OSError:
                    pass
    sync_skill_markdown(db)
    stats = db.get_stats()
    stats["chroma_chunks"] = rag.total_chunks()
    return {"reset": True, "stats": stats}


# ---------------------------------------------------------------------------
# Module 1: Onboarding & Basic Chat (FREE)
# ---------------------------------------------------------------------------
@app.post("/api/chat")
async def api_chat(req: ChatRequest) -> dict[str, Any]:
    chunks = rag.query(
        req.message,
        top_k=5,
        filename_filter=req.filename_filter or None,
    )
    db.save_chat_message(
        session_id=req.session_id,
        channel=req.channel,
        role="user",
        message=req.message,
    )

    result = await llm.answer_chat(req.message, chunks, channel=req.channel)

    db.save_chat_message(
        session_id=req.session_id,
        channel=req.channel,
        role="assistant",
        message=result["answer"],
        citations=result["citations"],
        engine_used=result["engine_used"],
    )

    return {
        "answer": result["answer"],
        "citations": result["citations"],
        "engine_used": result["engine_used"],
        "channel": req.channel,
        "chunks_retrieved": len(chunks),
    }


@app.get("/api/chat/history")
async def api_chat_history(
    channel: str = Query(default="workspace"),
    limit: int = Query(default=40, ge=1, le=200),
) -> dict[str, Any]:
    return {"channel": channel, "messages": db.list_chat_history(channel=channel, limit=limit)}


# ---------------------------------------------------------------------------
# Module 2: Writing & Documentation Assistant (STANDARD)
# ---------------------------------------------------------------------------
@app.post("/api/write")
async def api_write(req: WriteDocRequest) -> dict[str, Any]:
    _require_capability("writer")

    valid_types = {"Official Letter", "Internal Memo", "Policy Summary", "SOP"}
    doc_type = req.doc_type if req.doc_type in valid_types else "Internal Memo"

    retrieval_query = f"{doc_type} {req.title} {req.instructions}"
    chunks = rag.query(
        retrieval_query,
        top_k=6,
        filename_filter=req.reference_filename or None,
    )

    drafted = await llm.draft_document(
        doc_type=doc_type,
        title=req.title,
        recipient=req.recipient,
        instructions=req.instructions,
        tone=req.tone,
        chunks=chunks,
    )

    saved = db.save_generated_doc(
        doc_type=doc_type,
        title=req.title,
        recipient=req.recipient,
        prompt=req.instructions,
        content=drafted["content"],
        citations=drafted["citations"],
        engine_used=drafted["engine_used"],
    )
    return saved


@app.get("/api/generated-docs")
async def api_generated_docs() -> dict[str, Any]:
    _require_capability("writer")
    return {"generated_docs": db.list_generated_docs()}


@app.delete("/api/generated-docs/{doc_id}")
async def api_delete_generated_doc(doc_id: int) -> dict[str, Any]:
    _require_capability("writer")
    if not db.delete_generated_doc(doc_id):
        raise HTTPException(status_code=404, detail="Draft not found.")
    return {"deleted": True, "id": doc_id}


# ---------------------------------------------------------------------------
# Module 3: History & Document Tracker (STANDARD)
# ---------------------------------------------------------------------------
@app.get("/api/history")
async def api_history(
    q: str = Query(default=""),
    category: str = Query(default="all"),
) -> dict[str, Any]:
    _require_capability("history")
    return db.get_history_bundle(search=q, category=category)


# ---------------------------------------------------------------------------
# Module 4: Visual & Video Bot Studio (PREMIUM)
# ---------------------------------------------------------------------------
@app.post("/api/studio/generate")
async def api_studio_generate(req: StudioGenerateRequest) -> dict[str, Any]:
    _require_capability("studio")

    doc = db.get_document_by_name(req.filename)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{req.filename}' not found in archive.")

    chunks = rag.get_chunks_for_document(req.filename, limit=18)
    generated = await llm.generate_studio_project(
        source_filename=req.filename,
        raw_text=doc.get("raw_text", ""),
        chunks=chunks,
        avatar_persona=req.avatar_persona,
        audience=req.audience,
    )

    saved = db.save_studio_project(
        title=generated["title"],
        source_filename=req.filename,
        slides=generated["slides"],
        voiceover_script=generated["voiceover_script"],
        avatar_config=generated["avatar_config"],
    )
    return saved


@app.get("/api/studio/projects")
async def api_studio_projects(published_only: bool = Query(default=False)) -> dict[str, Any]:
    if not published_only:
        _require_capability("studio")
    return {"projects": db.list_studio_projects(only_published=published_only)}


@app.post("/api/studio/projects/{project_id}/publish")
async def api_studio_publish(project_id: int, req: PublishToggleRequest) -> dict[str, Any]:
    updated = db.set_studio_published(project_id, req.published)
    if not updated:
        raise HTTPException(status_code=404, detail="Studio project not found.")
    return updated


@app.delete("/api/studio/projects/{project_id}")
async def api_studio_delete(project_id: int) -> dict[str, Any]:
    _require_capability("studio")
    if not db.delete_studio_project(project_id):
        raise HTTPException(status_code=404, detail="Studio project not found.")
    return {"deleted": True, "id": project_id}


# ---------------------------------------------------------------------------
# Documents & Portal / Embed Media Sharing (FREE)
# ---------------------------------------------------------------------------
@app.get("/api/documents")
async def api_documents(published_only: bool = Query(default=False)) -> dict[str, Any]:
    return {"documents": db.list_documents(only_published=published_only)}


@app.post("/api/documents/{doc_id}/publish")
async def api_document_publish(doc_id: int, req: PublishToggleRequest) -> dict[str, Any]:
    updated = db.set_document_published(doc_id, req.published)
    if not updated:
        raise HTTPException(status_code=404, detail="Document not found.")
    return updated


@app.get("/api/documents/{doc_id}/download")
async def api_document_download(doc_id: int) -> FileResponse:
    doc = db.get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = Path(doc["stored_path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored source file is missing on disk.")
    return FileResponse(path, filename=doc["filename"])


@app.get("/api/portal-data")
async def api_portal_data(request: Request) -> dict[str, Any]:
    engine_info = await llm.get_engine_info()
    return {
        "app": APP_NAME,
        "engine": engine_info,
        "documents": db.list_documents(only_published=True),
        "visual_guides": db.list_studio_projects(only_published=True),
        "starter_prompts": db.list_starter_prompts(),
        "share": _share_urls(request),
    }


# ---------------------------------------------------------------------------
# AIIN Clinical (Isolated Molab Pakistan · MedGemma Open-Source Engine)
# ---------------------------------------------------------------------------
@app.get("/api/clinical/status")
async def api_clinical_status(request: Request) -> dict[str, Any]:
    engine_status = await clinical_engine.get_engine_status()
    stats = clinical_engine.db.get_stats()
    stats["chroma_chunks"] = clinical_engine.rag.total_chunks()
    return {
        "edition": "AIIN Clinical · MOLAB PAKISTAN (MedGemma Open-Source)",
        "engine": engine_status,
        "stats": stats,
        "documents": clinical_engine.db.list_documents(),
        "starter_prompts": clinical_engine.db.list_starter_prompts(),
        "generated_docs": clinical_engine.db.list_generated_docs(limit=20),
        "share": _share_urls(request),
    }


@app.post("/api/clinical/ingest")
async def api_clinical_ingest(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="No clinical files provided.")
    processed: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for upload in files:
        raw = await upload.read()
        try:
            rec = await clinical_engine.ingest_bytes(upload.filename or "clinical.txt", raw)
            processed.append(rec)
        except Exception as exc:
            errors.append({"filename": upload.filename or "unknown", "error": str(exc)})
    if not processed and errors:
        raise HTTPException(status_code=400, detail={"message": "Clinical ingestion failed.", "errors": errors})

    prompts = clinical_engine.refresh_clinical_starter_prompts()
    clinical_engine.sync_clinical_skill_md()
    stats = clinical_engine.db.get_stats()
    stats["chroma_chunks"] = clinical_engine.rag.total_chunks()
    return {
        "status": "complete",
        "processed": processed,
        "errors": errors,
        "starter_prompts": prompts,
        "stats": stats,
    }


@app.delete("/api/clinical/documents/{doc_id}")
async def api_clinical_delete_document(doc_id: int) -> dict[str, Any]:
    res = clinical_engine.delete_document(doc_id)
    if not res:
        raise HTTPException(status_code=404, detail="Clinical document not found.")
    stats = clinical_engine.db.get_stats()
    stats["chroma_chunks"] = clinical_engine.rag.total_chunks()
    return {**res, "stats": stats}


@app.post("/api/clinical/reset")
async def api_clinical_reset() -> dict[str, Any]:
    clinical_engine.reset_vault()
    stats = clinical_engine.db.get_stats()
    stats["chroma_chunks"] = clinical_engine.rag.total_chunks()
    return {"reset": True, "stats": stats}


@app.post("/api/clinical/chat")
async def api_clinical_chat(req: ClinicalChatRequest) -> dict[str, Any]:
    return await clinical_engine.clinical_chat(
        question=req.message,
        filename_filter=req.filename_filter,
        clinical_mode=req.clinical_mode,
    )


@app.post("/api/clinical/draft")
async def api_clinical_draft(req: ClinicalDraftRequest) -> dict[str, Any]:
    return await clinical_engine.generate_clinical_document(
        doc_type=req.doc_type,
        title=req.title,
        clinical_context=req.clinical_context,
        reference_filename=req.reference_filename,
    )


@app.post("/api/clinical/config")
async def api_clinical_config(req: ClinicalConfigRequest) -> dict[str, Any]:
    clinical_engine.save_runtime_config(req.model_dump(exclude_none=True))
    return await clinical_engine.get_engine_status()


# ---------------------------------------------------------------------------
# Public Sharing & Social Media Toolkit (Instagram + LinkedIn)
# ---------------------------------------------------------------------------
@app.get("/api/social-kit")
async def api_social_kit(
    request: Request, public_url: str = Query(default="")
) -> dict[str, Any]:
    resolved = _resolve_public_base(request, public_url)
    return list_social_assets_metadata(resolved)


@app.get("/api/social-kit/asset/{asset_id}.svg")
async def api_social_kit_svg(
    asset_id: str, request: Request, public_url: str = Query(default="")
) -> Response:
    resolved = _resolve_public_base(request, public_url)
    svg = render_social_svg(asset_id, public_url=resolved)
    return Response(content=svg, media_type="image/svg+xml; charset=utf-8")


@app.get("/api/social-kit/download")
async def api_social_kit_download(
    request: Request, public_url: str = Query(default="")
) -> Response:
    resolved = _resolve_public_base(request, public_url)
    zip_bytes = build_social_kit_zip_bytes(resolved)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="aiin_molab_social_media_toolkit.zip"'
        },
    )


# ---------------------------------------------------------------------------
# Offline Ed25519 Licensing Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/license")
async def api_license_status() -> dict[str, Any]:
    return license_mgr.get_status()


@app.post("/api/license/activate-polar")
async def api_license_activate_polar(req: PolarKeyActivateRequest) -> dict[str, Any]:
    result = license_mgr.activate_polar_key(req.key, label=req.label)
    if not result["accepted"]:
        raise HTTPException(status_code=400, detail=result["error"])
    db.log_audit(
        event_type="license_activated",
        category="Security & License",
        title=f"Activated Polar License Key ({result['tier']})",
        details=f"Provider: Polar.sh · Key: {result.get('display_key', 'AIIN')}",
    )
    return result


@app.post("/api/license/upload")
async def api_license_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    result = license_mgr.install_key_bytes(raw)
    if not result["accepted"]:
        raise HTTPException(status_code=400, detail=result["error"])
    db.log_audit(
        event_type="license_activated",
        category="Security & License",
        title=f"Activated Ed25519 License ({result['verified']['tier']})",
        details=f"Organization: {result['verified']['payload'].get('org', 'Local')}",
        metadata=result["verified"]["payload"],
    )
    return result


@app.post("/api/license/demo-toggle")
async def api_license_demo_toggle(req: DemoToggleRequest) -> dict[str, Any]:
    if not DEV_MODE:
        raise HTTPException(
            status_code=403,
            detail="Demo Unlock is disabled in production builds. Please activate a Polar.sh license key or upload a signed license.key.",
        )
    status = license_mgr.set_demo_unlock(req.enabled)
    db.log_audit(
        event_type="license_demo_toggle",
        category="Security & License",
        title=f"Demo Unlock All Tiers {'Enabled' if req.enabled else 'Disabled'}",
        details=f"Effective tier: {status['effective_tier']}",
    )
    return status


@app.post("/api/license/generate-sample")
async def api_license_generate_sample(req: SampleKeyRequest) -> Response:
    if not DEV_MODE:
        raise HTTPException(
            status_code=403,
            detail="Sample key generation is disabled in production builds.",
        )
    try:
        key_obj = generate_signed_license_key(tier=req.tier, organization=req.organization)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raw_json = json.dumps(key_obj, indent=2).encode("utf-8")
    fname = f"aiin_{req.tier.lower()}_license.key"
    return Response(
        content=raw_json,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/license/clear")
async def api_license_clear() -> dict[str, Any]:
    return license_mgr.clear_key()


# ---------------------------------------------------------------------------
# Portable .brain Export / Import
# ---------------------------------------------------------------------------
@app.get("/api/export-brain")
@app.post("/api/export-brain")
async def api_export_brain(meta: bool = Query(default=False)):
    result = export_brain_archive(db, rag)
    if meta:
        return JSONResponse(result)
    return FileResponse(
        path=result["archive_path"],
        filename=result["archive_name"],
        media_type="application/octet-stream",
        headers={
            "X-AIIN-Brain-Archive": result["archive_name"],
            "X-AIIN-Brain-Docs": str(result["stats"]["documents"]),
        },
    )


@app.get("/api/exports")
async def api_list_exports() -> dict[str, Any]:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    items = [
        {"filename": p.name, "size_bytes": p.stat().st_size}
        for p in sorted(EXPORTS_DIR.glob("*.brain"), key=lambda x: x.stat().st_mtime, reverse=True)
    ]
    return {"exports": items}


@app.post("/api/import-brain")
async def api_import_brain(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded .brain file is empty.")
    try:
        return import_brain_archive(raw, db, rag)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to import .brain archive: {exc}") from exc
