#!/usr/bin/env python3
"""Optional Route B1 GUI entrypoint for Siemens NX (Alt+F8 -> Play Journal).

Uses a lightweight non-blocking Tkinter event pump (20ms interval) to dispatch HTTP tasks
onto the NX main thread without freezing UI responsiveness. Close the status window to stop.
"""

from __future__ import annotations

import os
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import nx_http_worker  # noqa: E402


def _detect_default_host() -> str:
    env_host = os.environ.get("NX_WORKER_HOST", "").strip()
    if env_host:
        return env_host
    try:
        proc = subprocess.run(
            ["tailscale", "ip", "-4"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                ip = line.strip()
                if ip.startswith("100."):
                    return ip
    except Exception:
        pass
    return "127.0.0.1"


def _load_or_create_token() -> tuple[str, str]:
    env_tok = os.environ.get("NX_WORKER_TOKEN", "").strip()
    if env_tok:
        return env_tok, "env:NX_WORKER_TOKEN"
    token_file = os.path.join(HERE, "worker_token.txt")
    if os.path.isfile(token_file):
        with open(token_file, "r", encoding="utf-8") as fh:
            tok = fh.read().strip()
        if tok:
            return tok, token_file
    tok = secrets.token_hex(16)
    with open(token_file, "w", encoding="ascii") as fh:
        fh.write(tok)
    print(f"[nx-gui-bridge] Generated new token in {token_file}: {tok}", flush=True)
    return tok, token_file


def main() -> None:
    host = _detect_default_host()
    port = int(os.environ.get("NX_WORKER_PORT", "7880"))
    token, token_src = _load_or_create_token()

    worker = nx_http_worker.NxMainThreadWorker(mode="gui")
    worker._ensure_nx()
    server, _th = nx_http_worker.start_http_server_thread(worker, host, port, token)

    try:
        import tkinter as tk

        root = tk.Tk()
        root.title("NX MCP Bridge (GUI Mode)")
        root.geometry("400x130")
        lbl = tk.Label(
            root,
            text=(
                f"Listening on http://{host}:{port}\n"
                f"Token source: {os.path.basename(token_src)}\n"
                "Close this window to stop bridge."
            ),
            pady=12,
        )
        lbl.pack()

        def _stop() -> None:
            worker.request_stop()
            root.destroy()

        btn = tk.Button(root, text="Stop Bridge", command=_stop)
        btn.pack()

        def _pump() -> None:
            if worker._stop_event.is_set():
                root.destroy()
                return
            worker.pump_pending_once()
            root.after(20, _pump)

        root.protocol("WM_DELETE_WINDOW", _stop)
        root.after(20, _pump)
        root.mainloop()
    except Exception:
        # Fallback to blocking loop if Tkinter is unavailable
        worker.serve_main_thread_forever()
    finally:
        worker.request_stop()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
