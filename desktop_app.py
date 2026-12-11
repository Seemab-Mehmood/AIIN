"""AIIN Native Desktop Application Launcher (Click-to-Open App like Antigravity / VS Code).

Starts the local FastAPI backend silently on a free localhost port in a background thread
(zero terminal window) and opens AIIN & AIIN Clinical inside a native Windows/macOS/Linux
desktop application window via PyWebView (Edge WebView2 on Windows).

Stores all user documents, SQLite databases, ChromaDB vectors, and license keys permanently
in the user's OS local application data folder (%LOCALAPPDATA%\\AIIN on Windows) so data
never gets lost across app upgrades.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _app_base_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def _user_data_dir() -> Path:
    if sys.platform == "win32":
        root = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return root / "AIIN" / "data"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "AIIN" / "data"
    return Path.home() / ".local" / "share" / "AIIN" / "data"


def _find_free_port(preferred: int = 8080) -> int:
    for port in (preferred, 8081, 8082, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return 8080


def _wait_until_ready(port: int, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                return True
        except OSError:
            time.sleep(0.15)
    return False


def main() -> None:
    base_dir = _app_base_dir()
    if str(base_dir) not in sys.path:
        sys.path.insert(0, str(base_dir))

    # Persist user documents & databases cleanly in %LOCALAPPDATA%\AIIN\data
    data_dir = _user_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    log_dir = data_dir.parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Critical for PyInstaller --windowed on Windows where sys.stdout / sys.stderr are None
    # (prevents uvicorn DefaultFormatter AttributeError: 'NoneType' object has no attribute 'isatty')
    log_file_path = log_dir / "desktop.log"
    if sys.stdout is None or sys.stderr is None:
        log_fp = open(log_file_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_fp
        if sys.stderr is None:
            sys.stderr = log_fp

    os.environ.setdefault("AIIN_DATA_DIR", str(data_dir))
    os.environ.setdefault("AIIN_HOST", "127.0.0.1")

    port = _find_free_port(8080)
    os.environ["AIIN_PORT"] = str(port)

    import traceback

    try:
        import uvicorn
        from backend.main import app

        server_cfg = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            log_config=None,
        )
        server = uvicorn.Server(server_cfg)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()

        _wait_until_ready(port, timeout=45.0)
        target_url = f"http://127.0.0.1:{port}/app"

        try:
            import webview

            webview.create_window(
                title="AIIN (AI IN) — Local Intelligence · MOLAB PAKISTAN",
                url=target_url,
                width=1360,
                height=860,
                min_size=(960, 640),
                background_color="#F6F9FB",
                text_select=True,
            )
            webview.start()
        except Exception as webview_err:
            print(f"[AIIN] PyWebView fallback to browser: {webview_err}", flush=True)
            webbrowser.open(target_url)
            try:
                while thread.is_alive():
                    time.sleep(1.0)
            except KeyboardInterrupt:
                pass
        finally:
            server.should_exit = True
    except Exception:
        with open(log_file_path, "a", encoding="utf-8") as fp:
            fp.write("\n--- AIIN Desktop Startup Error ---\n")
            traceback.print_exc(file=fp)
        raise


if __name__ == "__main__":
    main()
