# -*- coding: utf-8 -*-
"""Runs tool calls on Maya's main thread, and serves them to AI programs (MCP over HTTP, this computer only)."""

import hmac
import json
import queue
import secrets
import socket
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..qt_compat import QtCore, qt_enum

NAME = "bone2ctrl"  # tools show up as mcp__bone2ctrl__<tool> or bone2ctrl_<tool>
MAX_BODY = 4 * 1024 * 1024


class Closed(Exception):
    """The run was stopped while a tool call was waiting."""


class _Job(object):
    def __init__(self, fn):
        self.fn, self.result, self.error, self.done = fn, None, None, threading.Event()


class MainThread(QtCore.QObject):
    """call(fn) from any thread runs fn on Maya's main thread, one at a time, in the order they came.

    Progress windows let Qt handle events in the middle of a job. A second call that arrives then waits
    for its turn instead of starting inside the first one.
    """

    _wake = QtCore.Signal()

    def __init__(self, parent=None):
        super(MainThread, self).__init__(parent)
        self._jobs, self._busy, self.closed = queue.Queue(), False, False
        self._wake.connect(self._run, qt_enum(QtCore.Qt, "ConnectionType", "QueuedConnection"))

    def call(self, fn):
        job = _Job(fn)
        self._jobs.put(job)
        self._wake.emit()
        while not job.done.wait(0.2):
            if self.closed:
                raise Closed()
        if job.error is not None:
            raise job.error
        return job.result

    def _run(self):
        if self._busy:
            return
        self._busy = True
        try:
            while not self.closed:
                try:
                    job = self._jobs.get_nowait()
                except queue.Empty:
                    return
                try:
                    job.result = job.fn()
                except Exception as exc:
                    job.error = exc
                job.done.set()
        finally:
            self._busy = False

    def close(self):
        self.closed = True


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "BONE2CTRL"
    sys_version = ""

    def log_message(self, *_args):
        pass

    def _send(self, code, body=None):
        data = b"" if body is None else json.dumps(body).encode("utf-8")
        self.send_response(code)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self):
        """Only the program this run started knows the token. A web page (Origin) never gets in."""
        given = self.headers.get("Authorization") or ""
        return not self.headers.get("Origin") and hmac.compare_digest(
            given.encode("utf-8", "replace"), ("Bearer " + self.server.token).encode("ascii"))

    def do_GET(self):
        self._send(405)

    def do_DELETE(self):
        self._send(200 if self._allowed() else 401)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            return self._send(413)
        raw = self.rfile.read(size)
        if not self._allowed():
            return self._send(401, {"error": "unauthorized"})
        try:
            message = json.loads(raw.decode("utf-8"))
        except ValueError:
            return self._send(400, _error(None, -32700, "Parse error"))
        if isinstance(message, list):
            answers = [a for a in (self._answer(m) for m in message) if a is not None]
            return self._send(200, answers) if answers else self._send(202)
        answer = self._answer(message)
        return self._send(202) if answer is None else self._send(200, answer)

    def _answer(self, message):
        if not isinstance(message, dict) or "method" not in message:
            return None
        ident, method, params = message.get("id"), message["method"], message.get("params") or {}
        if ident is None:
            return None  # a notification
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion") or "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": NAME, "version": "1"},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [
                {"name": t["name"], "description": t["description"], "inputSchema": t["schema"]}
                for t in self.server.specs]}
        elif method == "tools/call":
            try:
                text, failed = self.server.run_tool(params.get("name"), params.get("arguments") or {})
            except Closed:
                text, failed = "The user stopped the run. Do not call any more tools.", True
            result = {"content": [{"type": "text", "text": text}], "isError": bool(failed)}
        else:
            return _error(ident, -32601, "Method not found")
        return {"jsonrpc": "2.0", "id": ident, "result": result}


def _error(ident, code, text):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": text}}


class ToolServer(ThreadingHTTPServer):
    """`run_tool(name, arguments)` -> (text, failed) is called on a server thread."""

    daemon_threads = True
    block_on_close = False

    def __init__(self, specs, run_tool):
        self.specs, self.run_tool = specs, run_tool
        self.token = secrets.token_urlsafe(32)
        super(ToolServer, self).__init__(("127.0.0.1", 0), _Handler)
        self.url = "http://127.0.0.1:{}/mcp".format(self.server_address[1])
        threading.Thread(target=self.serve_forever, name="BONE2CTRL tools", daemon=True).start()

    def server_bind(self):
        # Without this another program could bind the same port on Windows and answer in our place.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)  # HTTPServer's own version looks up a host name, which can take seconds
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, OSError)):
            super(ToolServer, self).handle_error(request, client_address)

    def close(self):
        self.shutdown()
        self.server_close()
