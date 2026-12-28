#!/usr/bin/env python3
"""Zero-dependency pure-Python Chrome DevTools Protocol (CDP) driver
for Windows, macOS, and Linux.

Talks directly to an already-installed Chrome, Edge, Chromium, or Brave binary
using Python's standard library only (RFC 6455 WebSocket + localhost CDP HTTP).
No Playwright installation, no 350 MB browser download, and no Node.js required.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def find_browser(explicit: str | None = None) -> str | None:
    """Locate Chrome, Chromium, Edge, or Brave across Windows, macOS, and Linux."""
    candidates: list[str] = []
    for env_val in (explicit, os.environ.get("WEBTURBO_BROWSER"), os.environ.get("CHROME_PATH")):
        if env_val:
            candidates.append(env_val)

    for bin_name in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "chrome",
        "microsoft-edge",
        "msedge",
        "brave-browser",
    ):
        found = shutil.which(bin_name)
        if found:
            candidates.append(found)

    if sys.platform == "darwin":
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
        ])
    elif sys.platform == "win32":
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        prog86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local_app = os.environ.get("LOCALAPPDATA", "")
        win_paths = [
            Path(prog) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(prog86) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(prog86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(prog) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(prog) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
        ]
        if local_app:
            win_paths.insert(2, Path(local_app) / "Google" / "Chrome" / "Application" / "chrome.exe")
            win_paths.append(Path(local_app) / "Chromium" / "Application" / "chrome.exe")
        candidates.extend(str(p) for p in win_paths)
    else:
        candidates.extend([
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
            "/usr/bin/microsoft-edge",
        ])

    for cand in candidates:
        if cand and Path(cand).is_file():
            return str(Path(cand))
    return None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _localhost_get_json(url: str, timeout: float = 5.0) -> Any:
    """Bypass system HTTP proxies when querying localhost CDP endpoints."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, method="GET")
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class SimpleWebSocket:
    """Minimal, RFC 6455 compliant blocking WebSocket client using stdlib socket."""

    def __init__(self, ws_url: str, timeout: float = 30.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError(f"Refusing non-loopback CDP WebSocket host: {host!r}")
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self._buf = bytearray()

        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        self.sock.sendall(handshake)

        header_end = b"\r\n\r\n"
        while header_end not in self._buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket closed during HTTP upgrade handshake")
            self._buf.extend(chunk)
        idx = self._buf.index(header_end)
        raw_headers = bytes(self._buf[:idx]).decode("latin1", errors="replace")
        del self._buf[: idx + 4]

        status_line = raw_headers.splitlines()[0] if raw_headers else ""
        if "101" not in status_line:
            raise RuntimeError(f"WebSocket upgrade failed: {status_line}")

        expected_accept = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if expected_accept not in raw_headers:
            raise RuntimeError("WebSocket Sec-WebSocket-Accept mismatch")

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self._buf)))
            if not chunk:
                raise EOFError("WebSocket connection closed unexpectedly")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | opcode])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self, timeout: float | None = None) -> str:
        if timeout is not None:
            self.sock.settimeout(timeout)
        fragments: list[bytes] = []
        while True:
            b1, b2 = self._recv_exact(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask_key = self._recv_exact(4) if masked else b""
            payload = self._recv_exact(length) if length else b""
            if masked:
                payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

            if opcode == 0x8:  # CLOSE
                raise EOFError("WebSocket closed by peer")
            if opcode == 0x9:  # PING -> reply PONG
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # PONG
                continue
            if opcode in (0x0, 0x1, 0x2):
                fragments.append(payload)
                if fin:
                    return b"".join(fragments).decode("utf-8", errors="replace")

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class CDPSession:
    """High-level CDP JSON-RPC session over a single WebSocket."""

    def __init__(self, ws_url: str, timeout: float = 30.0) -> None:
        self.ws = SimpleWebSocket(ws_url, timeout=timeout)
        self._next_id = 0
        self.events: list[dict[str, Any]] = []

    def send(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        session_id: str | None = None,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        self._next_id += 1
        req_id = self._next_id
        msg: dict[str, Any] = {"id": req_id, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        self.ws.send_text(json.dumps(msg))

        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError(f"CDP timeout waiting for {method}")
            raw = self.ws.recv_text(timeout=rem)
            obj = json.loads(raw)
            if obj.get("id") == req_id:
                if "error" in obj:
                    raise RuntimeError(f"CDP {method} error: {obj['error']}")
                return obj.get("result") or {}
            self.events.append(obj)

    def wait_for_event(
        self,
        method: str,
        session_id: str | None = None,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        # Drain matching buffered event first
        for i, ev in enumerate(self.events):
            if ev.get("method") == method and (session_id is None or ev.get("sessionId") == session_id):
                return self.events.pop(i)

        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError(f"CDP timeout waiting for event {method}")
            raw = self.ws.recv_text(timeout=rem)
            obj = json.loads(raw)
            if obj.get("method") == method and (session_id is None or obj.get("sessionId") == session_id):
                return obj
            self.events.append(obj)

    def drain_events(self, session_id: str | None = None) -> list[dict[str, Any]]:
        if session_id is None:
            out = list(self.events)
            self.events.clear()
            return out
        matched = [e for e in self.events if e.get("sessionId") == session_id]
        self.events = [e for e in self.events if e.get("sessionId") != session_id]
        return matched

    def close(self) -> None:
        self.ws.close()


class CDPBrowser:
    """Context-managed headless Chrome/Edge launcher with browser-level CDP session."""

    def __init__(self, browser_path: str | None = None, startup_timeout: float = 20.0) -> None:
        self.browser_path = find_browser(browser_path)
        if not self.browser_path:
            raise RuntimeError(
                "No Chrome, Edge, Chromium, or Brave binary found. "
                "Install Chrome/Edge or pass `--chrome <path>` / set WEBTURBO_BROWSER."
            )
        self.startup_timeout = startup_timeout
        self._tmp_dir: tempfile.TemporaryDirectory[str] | None = None
        self.proc: subprocess.Popen[bytes] | None = None
        self.port: int = 0
        self.session: CDPSession | None = None

    def __enter__(self) -> "CDPBrowser":
        try:
            self._tmp_dir = tempfile.TemporaryDirectory(prefix="webturbo_profile_")
            self.port = _pick_free_port()
            cmd = [
                self.browser_path,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-sync",
                "--metrics-recording-only",
                "--mute-audio",
                "--remote-debugging-address=127.0.0.1",
                f"--remote-debugging-port={self.port}",
                f"--user-data-dir={self._tmp_dir.name}",
                "about:blank",
            ]
            if sys.platform.startswith("linux"):
                in_container = Path("/.dockerenv").exists() or os.environ.get("CI", "").lower() in ("1", "true")
                is_root = hasattr(os, "geteuid") and os.geteuid() == 0
                if is_root or in_container or os.environ.get("WEBTURBO_NO_SANDBOX") == "1":
                    cmd.insert(2, "--no-sandbox")
                cmd.insert(2, "--disable-dev-shm-usage")

            self.proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            version_url = f"http://127.0.0.1:{self.port}/json/version"
            deadline = time.monotonic() + self.startup_timeout
            ws_url: str | None = None
            while time.monotonic() < deadline:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Browser exited prematurely with code {self.proc.returncode}")
                try:
                    info = _localhost_get_json(version_url, timeout=1.5)
                    ws_url = info.get("webSocketDebuggerUrl")
                    if ws_url:
                        break
                except Exception:
                    time.sleep(0.15)

            if not ws_url:
                raise RuntimeError(f"Timed out waiting for Chrome DevTools Protocol on port {self.port}")

            self.session = CDPSession(ws_url, timeout=45.0)
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def new_context(self) -> str:
        assert self.session is not None
        res = self.session.send("Target.createBrowserContext", {"disposeOnDetach": True})
        return str(res["browserContextId"])

    def dispose_context(self, ctx_id: str) -> None:
        if self.session:
            try:
                self.session.send("Target.disposeBrowserContext", {"browserContextId": ctx_id})
            except Exception:
                pass

    def open_page(self, ctx_id: str) -> tuple[str, str]:
        assert self.session is not None
        res = self.session.send(
            "Target.createTarget",
            {"url": "about:blank", "browserContextId": ctx_id},
        )
        target_id = str(res["targetId"])
        att = self.session.send(
            "Target.attachToTarget",
            {"targetId": target_id, "flatten": True},
        )
        session_id = str(att["sessionId"])
        return target_id, session_id

    def close_page(self, target_id: str) -> None:
        if self.session:
            try:
                self.session.send("Target.closeTarget", {"targetId": target_id})
            except Exception:
                pass

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        if self.session:
            self.session.close()
            self.session = None
        if self.proc:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=5)
            except Exception:
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=3)
                except Exception:
                    pass
            self.proc = None
        if self._tmp_dir:
            try:
                self._tmp_dir.cleanup()
            except Exception:
                pass
            self._tmp_dir = None
