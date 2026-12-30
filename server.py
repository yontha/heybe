#!/usr/bin/env python3
"""Heybe: yerel sunucu. Ek paket gerekmez."""
import argparse
import collections
import hashlib
import json
import os
import pathlib
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = pathlib.Path(__file__).with_name("index.html")
MAX_CACHE = 256
CACHE_TTL = 3600      # saniye (bulunan sonuçlar)
NEG_CACHE_TTL = 300   # saniye (bulunamayan kelime yanıtları)
MAX_QUERY_LEN = 120
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB
UPSTREAM_TIMEOUT = 10


def tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


class TtlCache:
    def __init__(self, max_size=MAX_CACHE, ttl=CACHE_TTL):
        self._data = collections.OrderedDict()
        self._lock = threading.Lock()
        self._max_size = max_size
        self._ttl = ttl
        self.hits = 0
        self.misses = 0

    def get(self, key):
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if not item:
                self.misses += 1
                return None
            expires_at, val = item
            if now >= expires_at:
                del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return val

    def set(self, key, val, ttl=None):
        expires_at = time.monotonic() + (self._ttl if ttl is None else ttl)
        with self._lock:
            self._data[key] = (expires_at, val)
            self._data.move_to_end(key)
            while len(self._data) > self._max_size:
                self._data.popitem(last=False)

    def stats(self):
        now = time.monotonic()
        with self._lock:
            expired = [k for k, (exp, _) in self._data.items() if now >= exp]
            for k in expired:
                del self._data[k]
            return {
                "size": len(self._data),
                "max_size": self._max_size,
                "hits": self.hits,
                "misses": self.misses,
            }


class PageCache:
    def __init__(self, path: pathlib.Path):
        self._path = path
        self._lock = threading.Lock()
        self._sig = None
        self._data = b""
        self._etag = ""

    def get(self):
        st = self._path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        with self._lock:
            if self._sig != sig:
                data = self._path.read_bytes()
                etag = f'"{hashlib.sha256(data).hexdigest()[:16]}"'
                self._sig = sig
                self._data = data
                self._etag = etag
            return self._data, self._etag


tdk_cache = TtlCache()
page_cache = PageCache(PAGE)


def fetch_tdk(query: str):
    req = urllib.request.Request(
        "https://sozluk.gov.tr/gts?ara=" + urllib.parse.quote(query),
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Heybe/2.0",
            "Referer": "https://sozluk.gov.tr/",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as r:
        raw = r.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("TDK yanıtı izin verilen boyutu aştı")
    parsed = json.loads(raw)
    return raw, parsed


class ReuseServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, handler_cls, verbose=False):
        self.verbose = verbose
        self.started_at = time.monotonic()
        super().__init__(server_address, handler_cls)


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if self.server.verbose:
            sys.stderr.write(
                f"[{self.log_date_time_string()}] {self.address_string()} {fmt % args}\n"
            )

    def send(self, code, body=b"", ctype=None, extra_headers=None, is_head=False):
        try:
            self.send_response(code)
            if code not in (204, 304):
                if ctype:
                    self.send_header("Content-Type", f"{ctype}; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if not is_head and code not in (204, 304) and body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, code, obj, extra_headers=None, is_head=False):
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return self.send(code, payload, "application/json", extra_headers, is_head)

    def _handle_index(self, is_head: bool):
        try:
            data, etag = page_cache.get()
        except OSError:
            return self.send_json(500, {"error": "index.html okunamadı"}, is_head=is_head)

        headers = {"Cache-Control": "no-cache", "ETag": etag}
        inm = self.headers.get("If-None-Match", "")
        if inm:
            tags = [x.strip().removeprefix("W/") for x in inm.split(",")]
            if inm.strip() == "*" or etag in tags:
                return self.send(304, extra_headers=headers, is_head=True)

        return self.send(200, data, "text/html", headers, is_head=is_head)

    def _handle_tdk(self, query_str: str, is_head: bool):
        raw_q = urllib.parse.parse_qs(query_str).get("q", [""])[0]
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_q):
            return self.send_json(400, {"error": "Geçersiz sorgu"}, is_head=is_head)

        q = tr_lower(raw_q.strip())
        if not q:
            return self.send_json(400, {"error": "Boş sorgu"}, is_head=is_head)
        if len(q) > MAX_QUERY_LEN:
            return self.send_json(400, {"error": "Sorgu çok uzun"}, is_head=is_head)

        cached = tdk_cache.get(q)
        if cached is not None:
            return self.send(200, cached, "application/json", {"X-Cache": "HIT"}, is_head)

        try:
            data, parsed = fetch_tdk(q)
        except urllib.error.HTTPError as e:
            return self.send_json(502, {"error": f"TDK HTTP {e.code}"}, is_head=is_head)
        except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError) as e:
            return self.send_json(502, {"error": str(e)}, is_head=is_head)

        if isinstance(parsed, list):
            tdk_cache.set(q, data, ttl=CACHE_TTL)
            cache_hdr = "MISS"
        elif isinstance(parsed, dict) and "error" in parsed:
            tdk_cache.set(q, data, ttl=NEG_CACHE_TTL)
            cache_hdr = "MISS-NEG"
        else:
            cache_hdr = "BYPASS"

        return self.send(200, data, "application/json", {"X-Cache": cache_hdr}, is_head)

    def _dispatch(self, is_head: bool):
        url = urllib.parse.urlparse(self.path)

        if url.path in ("/", "/index.html"):
            return self._handle_index(is_head)

        if url.path == "/favicon.ico":
            return self.send(204, is_head=True)

        if url.path == "/api/health":
            st = tdk_cache.stats()
            payload = {
                "ok": True,
                "uptime_s": round(time.monotonic() - self.server.started_at, 1),
                "cache": st["size"],
                "cache_max": st["max_size"],
                "cache_hits": st["hits"],
                "cache_misses": st["misses"],
            }
            return self.send_json(200, payload, {"Cache-Control": "no-store"}, is_head)

        if url.path == "/api/tdk":
            return self._handle_tdk(url.query, is_head)

        self.send(404, b"yok", "text/plain", is_head=is_head)

    def do_GET(self):
        self._dispatch(is_head=False)

    def do_HEAD(self):
        self._dispatch(is_head=True)


def _handle_sigterm(signum, frame):
    raise KeyboardInterrupt


def main():
    p = argparse.ArgumentParser(description="Heybe yerel sunucusu")
    p.add_argument("--host", default="127.0.0.1", help="Dinlenecek adres (varsayılan: 127.0.0.1)")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8765")), help="Port (varsayılan: 8765)")
    p.add_argument("-v", "--verbose", action="store_true", help="İstek kayıtlarını stderr'e yaz")
    args = p.parse_args()

    if not 1 <= args.port <= 65535:
        p.error("Port 1–65535 arasında olmalı.")
    if not PAGE.is_file():
        sys.stderr.write(f"Uyarı: {PAGE} bulunamadı.\n")

    signal.signal(signal.SIGTERM, _handle_sigterm)
    srv = ReuseServer((args.host, args.port), H, verbose=args.verbose)
    print(f"Heybe → http://{args.host}:{args.port}  (durdurmak için Ctrl+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nDurduruldu.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
