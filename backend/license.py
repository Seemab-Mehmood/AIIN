"""Offline Ed25519 tiered license verification for AIIN.

Supports three cryptographic tiers verified 100% offline against an Ed25519 public key:
- FREE: Onboarding & Basic Chat + Embeddable Webpage Widget / Portal
- STANDARD: Unlocks Writing & Documentation Assistant + History & Document Tracker
- PREMIUM: Unlocks Visual & Video Bot Studio

Also provides a clean admin Demo Unlock toggle persisted locally for offline evaluation.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from backend.config import LICENSE_KEY_PATH, LICENSE_STATE_PATH

# Polar.sh Live Store Configuration (MOLAB PAKISTAN)
POLAR_ORGANIZATION_ID = os.getenv(
    "POLAR_ORGANIZATION_ID", "f3c2b305-a568-454f-ba8d-71a40aa0f0c9"
).strip()
POLAR_CHECKOUT_STANDARD_URL = os.getenv(
    "AIIN_CHECKOUT_STANDARD_URL",
    "https://buy.polar.sh/polar_cl_IhTGKeIv7euB6R2V3f3mZotTUEwnztqij4vyP4Mq7jW",
).strip()
POLAR_CHECKOUT_PREMIUM_URL = os.getenv(
    "AIIN_CHECKOUT_PREMIUM_URL",
    "https://buy.polar.sh/polar_cl_wUt0r9oHz6LjKLQDNPKmFnZlDrYgRBseuXtJc291sX9",
).strip()
POLAR_API_BASE = os.getenv("POLAR_API_BASE", "https://api.polar.sh").rstrip("/")
DEV_MODE = os.getenv("AIIN_DEV_MODE", "").strip().lower() in {"1", "true", "yes"}

# Deterministic 32-byte Ed25519 seed for local offline verification and sample key generation.
# In an enterprise air-gapped deployment, replace the embedded public key with the
# organization's offline signing authority public key and omit the demo issuer helper.
_DEMO_SIGNING_SEED = bytes.fromhex(
    "4149494e2d4c4f43414c2d454432353531392d4b45592d534545442d32303236"
)
_DEMO_PRIVATE_KEY = Ed25519PrivateKey.from_private_bytes(_DEMO_SIGNING_SEED)
EMBEDDED_PUBLIC_KEY: Ed25519PublicKey = _DEMO_PRIVATE_KEY.public_key()
EMBEDDED_PUBLIC_KEY_B64 = base64.b64encode(
    EMBEDDED_PUBLIC_KEY.public_bytes_raw()
).decode("ascii")

TIER_ORDER = {"FREE": 0, "STANDARD": 1, "PREMIUM": 2}

TIER_CAPABILITIES: dict[str, list[str]] = {
    "FREE": [
        "ingest",
        "chat",
        "onboard",
        "portal",
        "embed",
        "brain_io",
    ],
    "STANDARD": [
        "ingest",
        "chat",
        "onboard",
        "portal",
        "embed",
        "brain_io",
        "writer",
        "history",
    ],
    "PREMIUM": [
        "ingest",
        "chat",
        "onboard",
        "portal",
        "embed",
        "brain_io",
        "writer",
        "history",
        "studio",
    ],
}

FEATURE_REQUIRED_TIER: dict[str, str] = {
    "ingest": "FREE",
    "chat": "FREE",
    "onboard": "FREE",
    "portal": "FREE",
    "embed": "FREE",
    "brain_io": "FREE",
    "writer": "STANDARD",
    "history": "STANDARD",
    "studio": "PREMIUM",
}


def _canonical_payload_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def generate_signed_license_key(
    tier: str = "PREMIUM",
    organization: str = "AIIN Local Workstation",
    valid_days: int = 365,
    extra_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a cryptographically signed Ed25519 .key structure for offline verification."""
    normalized_tier = tier.upper().strip()
    if normalized_tier not in TIER_ORDER:
        raise ValueError(f"Unsupported tier: {tier}. Expected FREE, STANDARD, or PREMIUM.")

    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=valid_days)
    payload: dict[str, Any] = {
        "license_id": f"AIIN-{normalized_tier[:4]}-{secrets.token_hex(4).upper()}",
        "org": organization.strip() or "AIIN Local Workstation",
        "tier": normalized_tier,
        "issued_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if extra_fields:
        for k, v in extra_fields.items():
            if v is not None:
                payload[k] = v
    signature = _DEMO_PRIVATE_KEY.sign(_canonical_payload_bytes(payload))
    return {
        "product": "AIIN",
        "algorithm": "Ed25519",
        "format": "aiin-license-v1",
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
    }


def _extract_polar_error(resp: httpx.Response) -> str:
    """Return a friendly, non-technical error message from Polar's API response."""
    try:
        body = resp.json()
        detail = body.get("detail")
        if isinstance(detail, str) and detail.strip():
            return f"Polar verification failed: {detail.strip()}"
        if isinstance(detail, list) and detail:
            msg = detail[0].get("msg") if isinstance(detail[0], dict) else str(detail[0])
            if msg:
                return f"Polar verification failed: {msg}"
    except Exception:
        pass
    if resp.status_code == 404:
        return "License key not found in Molab Pakistan's Polar store. Please double-check for typos."
    if resp.status_code == 403:
        return "This license key has reached its device limit or is inactive. Manage devices in your Polar Customer Portal."
    return f"Polar license verification returned HTTP {resp.status_code}."


def _infer_tier_from_polar(key_str: str, lk: dict[str, Any]) -> str:
    """Determine STANDARD vs PREMIUM from Polar license key prefix or metadata."""
    upper_key = key_str.upper().strip()
    if (
        upper_key.startswith(("AIIN-PRO", "AIIN_PRO", "AIIN-PREM", "AIIN_PREM", "PRO-", "PREM-"))
        or "-PRO-" in upper_key
        or "PREMIUM" in upper_key
        or "CLINICAL" in upper_key
    ):
        return "PREMIUM"
    if upper_key.startswith(("AIIN-STD", "AIIN_STD", "STD-")) or "-STD-" in upper_key:
        return "STANDARD"
    blob = json.dumps(lk).upper()
    if "PREMIUM" in blob or "CLINICAL" in blob or "AIIN-PRO" in blob:
        return "PREMIUM"
    return "STANDARD"


def verify_license_bytes(raw_bytes: bytes) -> dict[str, Any]:
    """Verify an Ed25519 .key file completely offline.

    Supports both structured JSON `.key` files and compact `payload_b64.signature_b64` strings.
    """
    text = raw_bytes.decode("utf-8").strip()
    if not text:
        return {"valid": False, "error": "License file is empty."}

    payload: dict[str, Any]
    signature_b64: str

    if text.startswith("{"):
        try:
            doc = json.loads(text)
            payload = doc["payload"]
            signature_b64 = doc["signature"]
            if not isinstance(payload, dict) or not isinstance(signature_b64, str):
                raise ValueError("Invalid JSON license structure.")
        except Exception as exc:
            return {"valid": False, "error": f"Malformed JSON license key: {exc}"}
    elif "." in text:
        try:
            p_b64, signature_b64 = text.split(".", 1)
            payload = json.loads(base64.urlsafe_b64decode(p_b64 + "==").decode("utf-8"))
        except Exception as exc:
            return {"valid": False, "error": f"Malformed compact license key: {exc}"}
    else:
        return {"valid": False, "error": "Unrecognized license.key format."}

    tier = str(payload.get("tier", "")).upper().strip()
    if tier not in TIER_ORDER:
        return {"valid": False, "error": f"Unknown license tier '{tier}'."}

    try:
        signature_bytes = base64.b64decode(signature_b64)
        EMBEDDED_PUBLIC_KEY.verify(signature_bytes, _canonical_payload_bytes(payload))
    except InvalidSignature:
        return {
            "valid": False,
            "error": "Ed25519 cryptographic signature verification failed (key tampered or untrusted).",
        }
    except Exception as exc:
        return {"valid": False, "error": f"Signature decode error: {exc}"}

    expires_at = payload.get("expires_at")
    if expires_at:
        try:
            exp_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            if exp_dt < datetime.now(timezone.utc):
                return {"valid": False, "error": f"License expired on {expires_at}."}
        except ValueError:
            return {"valid": False, "error": f"Invalid expires_at timestamp: {expires_at}"}

    return {
        "valid": True,
        "tier": tier,
        "payload": payload,
        "algorithm": "Ed25519",
    }


class LicenseManager:
    """Manages local license.key persistence, Ed25519 verification, and Demo Unlock state."""

    def __init__(
        self,
        key_path: Path = LICENSE_KEY_PATH,
        state_path: Path = LICENSE_STATE_PATH,
    ) -> None:
        self.key_path = key_path
        self.state_path = state_path

    def _read_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                return json.loads(self.state_path.read_text(encoding="utf-8"))
            except Exception:
                return {"demo_unlock_all": False}
        return {"demo_unlock_all": False}

    def _write_state(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    def get_status(self) -> dict[str, Any]:
        state = self._read_state()
        demo_unlock = bool(state.get("demo_unlock_all", False)) if DEV_MODE else False

        key_info: dict[str, Any] = {
            "installed": False,
            "valid": False,
            "tier": "FREE",
            "payload": None,
            "error": None,
        }

        if self.key_path.exists():
            key_info["installed"] = True
            verified = verify_license_bytes(self.key_path.read_bytes())
            if verified["valid"]:
                key_info["valid"] = True
                key_info["tier"] = verified["tier"]
                key_info["payload"] = verified["payload"]
            else:
                key_info["error"] = verified["error"]

        effective_tier = "PREMIUM" if demo_unlock else key_info["tier"]
        return {
            "effective_tier": effective_tier,
            "licensed_tier": key_info["tier"],
            "demo_unlock_all": demo_unlock,
            "dev_mode": DEV_MODE,
            "key_installed": key_info["installed"],
            "key_valid": key_info["valid"],
            "key_payload": key_info["payload"],
            "key_error": key_info["error"],
            "capabilities": TIER_CAPABILITIES[effective_tier],
            "public_key_b64": EMBEDDED_PUBLIC_KEY_B64,
            "algorithm": "Polar.sh + Ed25519 (Offline Cached)",
        }

    def install_key_bytes(self, raw_bytes: bytes) -> dict[str, Any]:
        verified = verify_license_bytes(raw_bytes)
        if not verified["valid"]:
            return {"accepted": False, "error": verified["error"], "status": self.get_status()}

        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        self.key_path.write_bytes(raw_bytes)
        return {
            "accepted": True,
            "verified": verified,
            "status": self.get_status(),
        }

    def activate_polar_key(self, raw_key: str, label: str = "") -> dict[str, Any]:
        """Validate/activate a Polar.sh license key (AIIN-STD-... or AIIN-PRO-...)
        via Polar's public Customer Portal API and cache a locally signed offline key.
        """
        clean_key = (raw_key or "").strip()
        if len(clean_key) < 8:
            return {
                "accepted": False,
                "error": "Please enter a valid Polar license key (for example AIIN-STD-... or AIIN-PRO-...).",
                "status": self.get_status(),
            }

        org_id = os.getenv("POLAR_ORGANIZATION_ID", POLAR_ORGANIZATION_ID).strip()
        device_label = (label or "").strip() or socket.gethostname() or "AIIN Desktop"

        try:
            with httpx.Client(timeout=15.0) as client:
                # 1. Attempt device activation first (handles activation limits if enabled on Polar)
                act_resp = client.post(
                    f"{POLAR_API_BASE}/v1/customer-portal/license-keys/activate",
                    json={
                        "key": clean_key,
                        "organization_id": org_id,
                        "label": device_label[:80],
                    },
                )
                activation_id: str | None = None
                lk: dict[str, Any] | None = None

                if act_resp.status_code in (200, 201):
                    data = act_resp.json()
                    activation_id = data.get("id")
                    lk = data.get("license_key") if isinstance(data.get("license_key"), dict) else data
                else:
                    # 2. If Polar benefit has no activation limit configured (403 "does not support activations"),
                    # fall back cleanly to Polar's public /validate endpoint.
                    err_text = act_resp.text.lower()
                    if act_resp.status_code == 403 and ("does not support" in err_text or "activation" in err_text and "limit" not in err_text):
                        val_resp = client.post(
                            f"{POLAR_API_BASE}/v1/customer-portal/license-keys/validate",
                            json={"key": clean_key, "organization_id": org_id},
                        )
                        if val_resp.status_code != 200:
                            detail = _extract_polar_error(val_resp)
                            return {"accepted": False, "error": detail, "status": self.get_status()}
                        lk = val_resp.json()
                    else:
                        detail = _extract_polar_error(act_resp)
                        return {"accepted": False, "error": detail, "status": self.get_status()}
        except httpx.RequestError as exc:
            return {
                "accepted": False,
                "error": f"Could not reach Polar.sh to verify this key ({exc}). Check your internet connection for first-time activation, or upload an offline license.key file.",
                "status": self.get_status(),
            }

        if not isinstance(lk, dict):
            return {"accepted": False, "error": "Unexpected response from Polar license server.", "status": self.get_status()}

        lk_status = str(lk.get("status") or "").lower()
        if lk_status != "granted":
            return {
                "accepted": False,
                "error": f"This license key is not active (Polar status: '{lk_status or 'invalid'}'). Please check your subscription in the Polar Customer Portal.",
                "status": self.get_status(),
            }

        # Check Polar expiry if present
        valid_days = 35  # 30-day billing cycle + 5-day offline grace window
        polar_exp = lk.get("expires_at")
        if polar_exp:
            try:
                exp_dt = datetime.fromisoformat(str(polar_exp).replace("Z", "+00:00"))
                delta_days = (exp_dt - datetime.now(timezone.utc)).days
                if delta_days < 0:
                    return {
                        "accepted": False,
                        "error": f"This Polar license key expired on {polar_exp}.",
                        "status": self.get_status(),
                    }
                valid_days = max(1, min(delta_days + 1, 366))
            except ValueError:
                pass

        tier = _infer_tier_from_polar(clean_key, lk)
        display_key = str(lk.get("display_key") or f"{clean_key[:10]}****")
        signed_obj = generate_signed_license_key(
            tier=tier,
            organization=f"Polar Subscriber ({display_key})",
            valid_days=valid_days,
            extra_fields={
                "provider": "polar",
                "polar_license_id": lk.get("id"),
                "polar_activation_id": activation_id,
                "polar_display_key": display_key,
            },
        )
        raw_bytes = json.dumps(signed_obj, indent=2).encode("utf-8")
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        self.key_path.write_bytes(raw_bytes)

        # Turn off demo mode if user just activated a real paid key
        state = self._read_state()
        if state.get("demo_unlock_all"):
            state["demo_unlock_all"] = False
            self._write_state(state)

        return {
            "accepted": True,
            "provider": "polar",
            "tier": tier,
            "display_key": display_key,
            "verified": verify_license_bytes(raw_bytes),
            "status": self.get_status(),
        }

    def set_demo_unlock(self, enabled: bool) -> dict[str, Any]:
        if not DEV_MODE:
            return self.get_status()
        state = self._read_state()
        state["demo_unlock_all"] = bool(enabled)
        self._write_state(state)
        return self.get_status()

    def clear_key(self) -> dict[str, Any]:
        if self.key_path.exists():
            self.key_path.unlink()
        return self.get_status()

    def has_capability(self, feature: str) -> bool:
        status = self.get_status()
        return feature in status["capabilities"]

    def required_tier_for(self, feature: str) -> str:
        return FEATURE_REQUIRED_TIER.get(feature, "FREE")
