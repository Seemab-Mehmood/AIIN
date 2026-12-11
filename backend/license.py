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
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from backend.config import LICENSE_KEY_PATH, LICENSE_STATE_PATH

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
) -> dict[str, Any]:
    """Generate a cryptographically signed Ed25519 .key structure for offline testing."""
    normalized_tier = tier.upper().strip()
    if normalized_tier not in TIER_ORDER:
        raise ValueError(f"Unsupported tier: {tier}. Expected FREE, STANDARD, or PREMIUM.")

    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=valid_days)
    payload = {
        "license_id": f"AIIN-{normalized_tier[:4]}-{secrets.token_hex(4).upper()}",
        "org": organization.strip() or "AIIN Local Workstation",
        "tier": normalized_tier,
        "issued_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    signature = _DEMO_PRIVATE_KEY.sign(_canonical_payload_bytes(payload))
    return {
        "product": "AIIN",
        "algorithm": "Ed25519",
        "format": "aiin-license-v1",
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
    }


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
        demo_unlock = bool(state.get("demo_unlock_all", False))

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
            "key_installed": key_info["installed"],
            "key_valid": key_info["valid"],
            "key_payload": key_info["payload"],
            "key_error": key_info["error"],
            "capabilities": TIER_CAPABILITIES[effective_tier],
            "public_key_b64": EMBEDDED_PUBLIC_KEY_B64,
            "algorithm": "Ed25519 (Offline)",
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

    def set_demo_unlock(self, enabled: bool) -> dict[str, Any]:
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
