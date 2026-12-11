"""Automated Payment -> Signed Ed25519 license.key -> Email Delivery Engine.

Connects to Lemon Squeezy (recommended for Pakistan + 180 countries as Merchant of Record)
or Stripe webhooks. The moment a customer completes payment:
1. Verifies the cryptographic webhook signature (HMAC-SHA256)
2. Generates a unique cryptographically signed Ed25519 `license.key` file
3. Automatically emails the `license.key` attachment to the buyer via Resend or SMTP
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from backend.license import generate_signed_license_key


def verify_lemonsqueezy_signature(raw_body: bytes, signature_header: str) -> bool:
    secret = os.getenv("LEMONSQUEEZY_WEBHOOK_SECRET", "").strip()
    if not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, (signature_header or "").strip())


def verify_stripe_signature(raw_body: bytes, stripe_sig_header: str) -> bool:
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret or not stripe_sig_header:
        return False
    parts = dict(item.split("=", 1) for item in stripe_sig_header.split(",") if "=" in item)
    ts = parts.get("t", "")
    sig = parts.get("v1", "")
    if not ts or not sig:
        return False
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


async def deliver_license_email(
    *,
    to_email: str,
    organization: str,
    tier: str,
    valid_days: int,
    key_json_bytes: bytes,
) -> dict[str, Any]:
    """Email the signed Ed25519 license.key file automatically via Resend API or SMTP."""
    filename = f"aiin_{tier.lower()}_license.key"
    subject = f"Your AIIN {tier} License Key — Ready to Activate Offline"
    body_text = (
        f"Hello {organization},\n\n"
        f"Thank you for subscribing to AIIN ({tier} Plan — valid for {valid_days} days).\n"
        f"Your personal offline license key ({filename}) is attached to this email.\n\n"
        "How to activate in 30 seconds:\n"
        "1. Open the AIIN app on your computer.\n"
        "2. Click the License / Upgrade badge in the top right (or sidebar).\n"
        f"3. Upload the attached {filename} file.\n\n"
        "AIIN verifies your key completely offline and unlocks your plan immediately.\n\n"
        "— AIIN & AIIN Clinical by MOLAB PAKISTAN\n"
    )

    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    from_email = os.getenv("AIIN_FROM_EMAIL", "licenses@molabpakistan.org").strip()

    if resend_key:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": from_email,
                    "to": [to_email],
                    "subject": subject,
                    "text": body_text,
                    "attachments": [
                        {
                            "filename": filename,
                            "content": base64.b64encode(key_json_bytes).decode("ascii"),
                        }
                    ],
                },
            )
            return {"provider": "resend", "sent": resp.status_code in (200, 201), "status_code": resp.status_code}

    smtp_host = os.getenv("AIIN_SMTP_HOST", "").strip()
    if smtp_host:
        smtp_port = int(os.getenv("AIIN_SMTP_PORT", "587"))
        smtp_user = os.getenv("AIIN_SMTP_USER", "").strip()
        smtp_pass = os.getenv("AIIN_SMTP_PASSWORD", "").strip()

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_email
        msg["To"] = to_email
        msg.set_content(body_text)
        msg.add_attachment(key_json_bytes, maintype="application", subtype="json", filename=filename)

        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            if smtp_user:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return {"provider": "smtp", "sent": True}

    return {"provider": "none_configured", "sent": False, "note": "Set RESEND_API_KEY or AIIN_SMTP_HOST to enable automatic email delivery."}


async def issue_and_email_paid_license(
    *,
    buyer_email: str,
    organization: str,
    tier: str,
    annual: bool = False,
) -> dict[str, Any]:
    valid_days = 365 if annual else 35  # 5-day grace window on monthly billing
    key_obj = generate_signed_license_key(
        tier=tier,
        organization=organization or buyer_email,
        valid_days=valid_days,
    )
    key_bytes = json.dumps(key_obj, indent=2).encode("utf-8")
    delivery = await deliver_license_email(
        to_email=buyer_email,
        organization=organization or buyer_email,
        tier=tier,
        valid_days=valid_days,
        key_json_bytes=key_bytes,
    )
    return {
        "license_id": key_obj["payload"]["license_id"],
        "tier": tier,
        "expires_at": key_obj["payload"]["expires_at"],
        "delivery": delivery,
    }
