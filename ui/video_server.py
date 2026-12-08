"""
Servidor local do vídeo GoPro, para o player do app conseguir pular para qualquer ponto.

O Streamlit carregaria o vídeo inteiro (1–5 GB) na memória para exibir. Em vez disso,
um pequeno servidor HTTP no próprio computador entrega o arquivo em pedaços ("Range"),
como um site de vídeo faz: o navegador pede só o trecho que vai mostrar.

Só serve arquivos registrados pelo app (por um código aleatório), e só no computador local.
"""
from __future__ import annotations

import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("VOLTA_RAPIDA_VIDEO_PORT", "8765"))
_REGISTRY: dict[str, str] = {}
_LOCK = threading.Lock()
_SERVER: ThreadingHTTPServer | None = None


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silencioso
        pass

    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head: bool = False):
        m = re.fullmatch(r"/v/([A-Za-z0-9_\-]+)(?:/.*)?", self.path.split("?")[0])
        path = _REGISTRY.get(m.group(1)) if m else None
        if not path or not os.path.isfile(path):
            self.send_error(404)
            return
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng:
            mm = re.match(r"bytes=(\d*)-(\d*)", rng)
            if mm:
                if mm.group(1):
                    start = int(mm.group(1))
                    end = int(mm.group(2)) if mm.group(2) else min(start + 8 * 1024 * 1024, size) - 1
                elif mm.group(2):
                    start = max(size - int(mm.group(2)), 0)
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self._send_cors()
        self.end_headers()
        if head:
            return
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(1024 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


def ensure_server() -> int:
    """Liga o servidor (uma vez por processo). Devolve a porta."""
    global _SERVER
    with _LOCK:
        if _SERVER is None:
            try:
                _SERVER = ThreadingHTTPServer(("127.0.0.1", PORT), _Handler)
            except OSError:
                # porta ocupada (outro programa ou outra cópia do app): usa uma porta livre qualquer
                _SERVER = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            threading.Thread(target=_SERVER.serve_forever, daemon=True).start()
    return _SERVER.server_address[1]


def register(path: str | Path) -> str:
    """Registra um arquivo e devolve o caminho relativo da URL (/v/<código>/<nome>)."""
    path = str(Path(path).resolve())
    with _LOCK:
        for tok, p in _REGISTRY.items():
            if p == path:
                return f"/v/{tok}/{Path(path).name}"
        tok = secrets.token_urlsafe(9)
        _REGISTRY[tok] = path
    return f"/v/{tok}/{Path(path).name}"


def video_sources(chapters: list[tuple[str, float]]) -> list[dict]:
    """[(arquivo, início)] -> [{"path": "/v/...", "start": s}] para o player (a URL completa é montada no navegador)."""
    ensure_server()
    return [{"path": register(p), "start": float(t0)} for p, t0 in chapters]
