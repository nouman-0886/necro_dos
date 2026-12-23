"""Built-in stdlib HTTP + JSON API server powering the NECRO-DOS browser CRT UI."""

from __future__ import annotations

from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from .commands import COMMAND_NAMES, ShellEngine
from .daemon import WraithDaemon
from .lore import build_initial_vfs
from .vfs import VirtualFileSystem


STATIC_DIR = Path(__file__).resolve().parent / "static"


class GameSession:
    """Thread-safe container holding the active NECRO-DOS game state."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.lock = threading.Lock()
        self.vfs: VirtualFileSystem
        self.daemon: WraithDaemon
        self.shell: ShellEngine
        self.reset()

    def reset(self) -> None:
        self.vfs = build_initial_vfs()
        self.daemon = WraithDaemon(self.vfs, seed=self.seed)
        self.shell = ShellEngine(self.vfs, self.daemon)

    def snapshot(self, browse_path: Optional[str] = None, show_hidden: bool = False) -> Dict[str, Any]:
        """Serialize current OS, daemon, process, mail, and directory state."""
        target_dir = browse_path or self.vfs.cwd
        dir_node, canon_dir = self.vfs.resolve(target_dir)
        entries_data: List[Dict[str, Any]] = []
        dir_locked = False
        dir_lock_reason = ""
        if dir_node and dir_node.is_dir:
            if dir_node.locked:
                dir_locked = True
                dir_lock_reason = dir_node.lock_reason
            else:
                entries, _ = self.vfs.list_dir(canon_dir, show_hidden=show_hidden)
                for e in entries or []:
                    entries_data.append(
                        {
                            "name": e.name,
                            "path": f"{canon_dir.rstrip('/')}/{e.name}" if canon_dir != "/" else f"/{e.name}",
                            "is_dir": e.is_dir,
                            "size": 0 if e.is_dir else len(e.bytes_data()),
                            "hidden": e.hidden,
                            "locked": e.locked,
                            "corrupted": e.corrupted,
                            "infected": e.infected,
                            "is_binary": (e.raw_bytes is not None and not e.content),
                        }
                    )

        sound = self.daemon.pending_sound
        self.daemon.pending_sound = None

        return {
            "integrity": self.daemon.integrity,
            "threat": self.daemon.threat,
            "threat_label": self.daemon.threat_label,
            "anchors": dict(self.daemon.anchors),
            "active_anchors": self.daemon.active_anchors,
            "ending": self.daemon.ending,
            "glitch_intensity": self.daemon.glitch_intensity,
            "pending_sound": sound,
            "tape_mounted": self.daemon.tape_mounted,
            "vault_decrypted": self.daemon.vault_decrypted,
            "symbiosis_armed": self.daemon.symbiosis_armed,
            "cwd": self.vfs.cwd,
            "fsck_uses_left": self.shell.fsck_uses_left,
            "processes": [
                {
                    "pid": p.pid,
                    "name": p.name,
                    "cpu": p.cpu,
                    "mem": p.mem,
                    "status": p.status,
                }
                for p in sorted(self.daemon.processes, key=lambda x: x.pid)
            ],
            "alerts": list(self.daemon.alerts),
            "mails": [
                {
                    "msg_id": m.msg_id,
                    "sender": m.sender,
                    "subject": m.subject,
                    "timestamp": m.timestamp,
                    "body": m.body,
                    "read": m.read,
                }
                for m in self.daemon.mails
            ],
            "browse_path": canon_dir,
            "dir_locked": dir_locked,
            "dir_lock_reason": dir_lock_reason,
            "dir_entries": entries_data,
            "history": self.shell.history[-30:],
        }


class NecroHTTPHandler(BaseHTTPRequestHandler):
    """Serves static CRT web assets and JSON endpoints for NECRO-DOS."""

    def __init__(self, *args, session: GameSession, **kwargs) -> None:
        self.session = session
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean unless debugging
        return

    def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path, content_type: str) -> None:
        if not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/static/style.css":
            self._send_file(STATIC_DIR / "style.css", "text/css; charset=utf-8")
            return
        if parsed.path == "/static/app.js":
            self._send_file(STATIC_DIR / "app.js", "application/javascript; charset=utf-8")
            return
        if parsed.path == "/api/state":
            qs = parse_qs(parsed.query)
            browse_path = qs.get("path", [None])[0]
            show_hidden = qs.get("show_hidden", ["0"])[0] in ("1", "true", "yes")
            with self.session.lock:
                data = self.session.snapshot(browse_path=browse_path, show_hidden=show_hidden)
            self._send_json(data)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
            return

        browse_path = body.get("browse_path")
        show_hidden = bool(body.get("show_hidden", False))

        if parsed.path == "/api/exec":
            cmd = str(body.get("command", ""))
            with self.session.lock:
                res = self.session.shell.execute(cmd)
                state = self.session.snapshot(browse_path=browse_path, show_hidden=show_hidden)
            self._send_json(
                {
                    "output": res.output,
                    "clear_screen": res.clear_screen,
                    "quit_requested": res.quit_requested,
                    "state": state,
                }
            )
            return

        if parsed.path == "/api/tick":
            with self.session.lock:
                self.session.daemon.tick()
                state = self.session.snapshot(browse_path=browse_path, show_hidden=show_hidden)
            self._send_json({"state": state})
            return

        if parsed.path == "/api/complete":
            text = str(body.get("partial", ""))
            parts = text.split(" ")
            with self.session.lock:
                if len(parts) <= 1:
                    matches = [c for c in COMMAND_NAMES if c.startswith(parts[0])]
                else:
                    matches = self.session.vfs.complete_path(parts[-1])
            self._send_json({"matches": matches})
            return

        if parsed.path == "/api/reset":
            with self.session.lock:
                self.session.reset()
                state = self.session.snapshot(browse_path=None, show_hidden=show_hidden)
            self._send_json({"state": state})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")


def create_server(host: str = "127.0.0.1", port: int = 8094, seed: Optional[int] = None) -> ThreadingHTTPServer:
    """Instantiate the NECRO-DOS ThreadingHTTPServer."""
    session = GameSession(seed=seed)
    handler_cls = partial(NecroHTTPHandler, session=session)
    return ThreadingHTTPServer((host, port), handler_cls)


def serve_web(host: str = "127.0.0.1", port: int = 8094, seed: Optional[int] = None) -> None:
    """Start the NECRO-DOS web server and block until Ctrl+C."""
    server = create_server(host=host, port=port, seed=seed)
    actual_port = server.server_address[1]
    print(f"NECRO-DOS v0.94 CRT Web Interface running at http://{host}:{actual_port}")
    print("Press Ctrl+C to shut down.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NECRO-DOS web server...")
    finally:
        server.server_close()
