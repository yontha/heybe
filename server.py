#!/usr/bin/env python3
"""multimotor: yerel sunucu. Ek paket gerekmez."""
import argparse
import collections
import json
import os
import pathlib
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = pathlib.Path(__file__).with_name("index.html")
MAX_CACHE = 256
CACHE_TTL = 3600  # saniye
MAX_QUERY_LEN = 120


class TtlCache:
    def __init__(self, max_size=MAX_CACHE, ttl=CACHE_TTL):
        self._data = collections.OrderedDict()
        self._lock = threading.Lock()
        self._max_size = max_size
        self._ttl = ttl

    def get(self, key):
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            ts, val = item
            if now - ts > self._ttl:
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return val

    def set(self, key, val):
        now = time.monotonic()
        with self._lock:
            self._data[key] = (now, val)
            self._data.move_to_end(key)
            while len(self._data) > self._max_size:
                self._data.popitem(last=False)

    def size(self):
        with self._lock:
            return len(self._data)


tdk_cache = TtlCache()


class ReuseServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return  # terminali kirletme

    def send(self, code, body, ctype, extra_headers=None):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)

        if url.path in ("/", "/index.html"):
            return self.send(
                200,
                PAGE.read_bytes(),
                "text/html",
                {"Cache-Control": "no-cache"},
            )

        if url.path == "/api/health":
            payload = json.dumps({"ok": True, "cache": tdk_cache.size()}).encode()
            return self.send(200, payload, "application/json")

        if url.path == "/api/tdk":
            q = urllib.parse.parse_qs(url.query).get("q", [""])[0].strip()
            if not q:
                return self.send(400, json.dumps({"error": "Boş sorgu"}).encode(), "application/json")
            if len(q) > MAX_QUERY_LEN:
                return self.send(400, json.dumps({"error": "Sorgu çok uzun"}).encode(), "application/json")

            cached = tdk_cache.get(q)
            if cached is not None:
                return self.send(200, cached, "application/json", {"X-Cache": "HIT"})

            req = urllib.request.Request(
                "https://sozluk.gov.tr/gts?ara=" + urllib.parse.quote(q),
                headers={
                    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) multimotor/2.0",
                    "Referer": "https://sozluk.gov.tr/",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    data = r.read()
                json.loads(data)  # geçerli JSON doğrulaması
                tdk_cache.set(q, data)
                return self.send(200, data, "application/json", {"X-Cache": "MISS"})
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                return self.send(502, json.dumps({"error": str(e)}).encode(), "application/json")

        self.send(404, b"yok", "text/plain")


def main():
    p = argparse.ArgumentParser(description="multimotor yerel sunucusu")
    p.add_argument("--host", default="127.0.0.1", help="Dinlenecek adres (varsayılan: 127.0.0.1)")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8765")), help="Port (varsayılan: 8765)")
    args = p.parse_args()

    srv = ReuseServer((args.host, args.port), H)
    print(f"multimotor → http://{args.host}:{args.port}  (durdurmak için Ctrl+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nDurduruldu.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
