#!/usr/bin/env python3
"""Local authenticated proxy for the ops MCP.

Reads the bearer token from ~/.config/secrets/OPS_AGENT_TOKEN (never from
config or argv) and forwards MCP traffic to ops.anywaye.com with curl, whose
TLS fingerprint Cloudflare accepts. Executor imports this as a public local
HTTP MCP app, so no credential reaches app source.
"""
import os
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "https://ops.anywaye.com/mcp"
TOKEN_FILE = os.path.expanduser("~/.config/secrets/OPS_AGENT_TOKEN")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 4319

HOP = {"connection", "keep-alive", "transfer-encoding", "content-length", "content-encoding", "upgrade"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        self._forward("GET", b"")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self._forward("POST", self.rfile.read(n))

    def _forward(self, method, body):
        if self.path.split("?")[0] == "/healthz":
            data = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        try:
            token = open(TOKEN_FILE).read().strip()
        except OSError as exc:
            self.send_error(502, "token unavailable: %s" % exc)
            return
        with tempfile.TemporaryDirectory() as tmp:
            hdr = os.path.join(tmp, "headers")
            out = os.path.join(tmp, "body")
            cmd = ["curl", "-sS", "--max-time", "60", "-X", method,
                   "-D", hdr, "-o", out, "-H", "Authorization: Bearer " + token]
            forward = {"content-type", "accept", "mcp-session-id", "mcp-protocol-version"}
            for key, value in self.headers.items():
                if key.lower() in forward:
                    cmd += ["-H", "%s: %s" % (key, value)]
            if method == "POST":
                cmd += ["--data-binary", "@-"]
            cmd.append(UPSTREAM)
            result = subprocess.run(cmd, input=body, capture_output=True)
            if result.returncode != 0:
                self.send_error(502, "upstream failed: %s" % result.stderr.decode(errors="replace")[:200])
                return
            status = 502
            response_headers = []
            with open(hdr, errors="replace") as fh:
                for line in fh:
                    line = line.rstrip("\r\n")
                    if line.lower().startswith("http/"):
                        parts = line.split()
                        if len(parts) >= 2 and parts[1].isdigit():
                            status = int(parts[1])
                        response_headers = []
                    elif ":" in line and line.split(":", 1)[0].lower() not in HOP:
                        response_headers.append(tuple(x.strip() for x in line.split(":", 1)))
            payload = open(out, "rb").read()
        self.send_response(status)
        for key, value in response_headers:
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
