"""Central configuration, directory paths, and local LAN utilities for AIIN."""

from __future__ import annotations

import os
import socket
import sys
from pathlib import Path

APP_NAME = 'AIIN ("ARTIFICAL INTELLIGENCEI In")'
APP_VERSION = "1.0.0"

ROOT_DIR = (
    Path(sys._MEIPASS)  # type: ignore[attr-defined]
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")
    else Path(__file__).resolve().parent.parent
)
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
SKILLS_DIR = ROOT_DIR / "skills"
DATA_DIR = Path(os.getenv("AIIN_DATA_DIR", str(ROOT_DIR / "data")))
EXPORTS_DIR = Path(os.getenv("AIIN_EXPORTS_DIR", str(DATA_DIR / "exports" if getattr(sys, "frozen", False) else ROOT_DIR / "exports")))

UPLOADS_DIR = DATA_DIR / "uploads"
CHROMA_DIR = DATA_DIR / "chroma_db"
SQLITE_DB_PATH = DATA_DIR / "aiin_history.db"
LICENSE_KEY_PATH = DATA_DIR / "license.key"
LICENSE_STATE_PATH = DATA_DIR / "license_state.json"
SKILL_MD_PATH = SKILLS_DIR / "SKILL.md"

DEFAULT_HOST = os.getenv("AIIN_HOST", "0.0.0.0")
DEFAULT_PORT = int(os.getenv("AIIN_PORT", "8080"))

# Strictly local inference configuration (no external cloud APIs)
LITERT_MODEL_PATH = os.getenv("AIIN_LITERT_MODEL_PATH", "")
OLLAMA_LOCAL_URL = "http://127.0.0.1:11434"
OLLAMA_MODEL_PREFERENCE = os.getenv("AIIN_OLLAMA_MODEL", "")

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv"}


def ensure_directories() -> None:
    """Create all required local runtime directories."""
    for directory in (
        DATA_DIR,
        UPLOADS_DIR,
        CHROMA_DIR,
        EXPORTS_DIR,
        SKILLS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def get_local_lan_ip() -> str:
    """Detect the primary local LAN IPv4 address without sending external traffic."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            # Does not transmit packets on UDP; asks OS routing table for preferred interface
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass

    return "127.0.0.1"
