"""Local foreground launcher invoked by run.bat to verify port availability, start FastAPI, and open browser."""

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from app.config import get_settings


def _is_port_in_use(host: str, port: int) -> bool:
    check_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1.0)
        return sock.connect_ex((check_host, port)) == 0


def _open_browser_when_ready(url: str) -> None:
    health_url = f"{url}/api/health"
    for _ in range(45):
        try:
            with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                if resp.status == 200:
                    print("[DONE] Application is ready", flush=True)
                    print(f"[URL] {url}", flush=True)
                    if not os.environ.get("CRM_NO_BROWSER"):
                        try:
                            webbrowser.open(url)
                        except Exception:
                            pass
                    return
        except Exception:
            time.sleep(0.3)


def main() -> int:
    settings = get_settings()
    host = settings.host
    port = settings.port
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    app_url = f"http://{display_host}:{port}"

    print(f"[CHECK] Application port {host}:{port}", flush=True)
    if _is_port_in_use(host, port):
        print(
            f"[ERROR] Port {port} on {host} is already occupied by another process.",
            file=sys.stderr,
        )
        print(
            "        Close the conflicting application or update PORT in .env, then run run.bat again.",
            file=sys.stderr,
        )
        return 1

    print(f"[SERVER] Starting FastAPI on {app_url}", flush=True)
    print("[INFO] Press Ctrl+C to stop the server cleanly.", flush=True)

    threading.Thread(target=_open_browser_when_ready, args=(app_url,), daemon=True).start()

    try:
        uvicorn.run("app.main:app", host=host, port=port, workers=1)
    except KeyboardInterrupt:
        print("\n[STOP] Server stopped cleanly.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

