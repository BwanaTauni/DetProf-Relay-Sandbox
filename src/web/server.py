"""Local HTTP server for browser-based embroidery editing (W05: job submit/poll/cancel)."""
from __future__ import annotations

import argparse
import itertools
import json
import mimetypes
import threading
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from src.embroidery.planner import RenderCancelled
from src.web.api import ApiState, dst_preview, export, load_file, plan_data, render

_DOCS = Path(__file__).resolve().parents[2] / "docs"
_STATE = ApiState()
_RUN_LOCK = threading.Lock()  # одна тяжёлая задача за раз: состояние сессии общее
_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, "Job"] = {}
_JOB_IDS = itertools.count(1)
_JOB_OPS = {"render": lambda p, c: render(_STATE, p, c),
            "export": lambda p, c: export(_STATE, p, c)}


class Job:
    """Фоновый вызов API с кооперативным флагом отмены (queued -> running -> done|cancelled|error)."""

    def __init__(self, op: str, payload: dict[str, object]):
        self.id = f"job-{next(_JOB_IDS)}"
        self.op, self.payload = op, payload
        self.status, self.result, self.error = "queued", None, ""
        self.cancel_flag = threading.Event()

    def view(self) -> dict[str, object]:
        out: dict[str, object] = {"id": self.id, "op": self.op, "status": self.status}
        if self.status == "done":
            out["result"] = self.result
        if self.error:
            out["error"] = self.error
        return out

    def run(self) -> None:
        with _RUN_LOCK:
            if self.cancel_flag.is_set():
                self.status = "cancelled"
                return
            self.status = "running"
            try:
                self.result = _JOB_OPS[self.op](self.payload, self.cancel_flag.is_set)
                self.status = "done"
            except RenderCancelled:
                self.status = "cancelled"
            except Exception as exc:
                self.status, self.error = "error", str(exc)


def submit_job(op: str, payload: dict[str, object]) -> Job:
    """Поставить задачу в фон; неизвестная операция -> ValueError (HTTP 400)."""
    if op not in _JOB_OPS:
        raise ValueError("op must be render or export")
    job = Job(op, payload)
    with _JOBS_LOCK:
        _JOBS[job.id] = job
    threading.Thread(target=job.run, daemon=True).start()
    return job


def reset_session() -> None:
    """W27: новая загрузка — отменить все задачи, забыть их id и кэши прошлого файла."""
    with _JOBS_LOCK:
        for job in _JOBS.values():
            job.cancel_flag.set()
        _JOBS.clear()
    with _RUN_LOCK:  # дождаться выхода текущей (отменённой) задачи, чтобы не писать в новое состояние
        _STATE.plan, _STATE.rendered, _STATE.last_plan, _STATE.last_tech = None, b"", None, {}
        _STATE.source_text = ""  # W35: контуры SVG тоже сбрасываются


def find_job(job_id: str) -> Job | None:
    with _JOBS_LOCK:
        return _JOBS.get(job_id)


def _payload(handler: BaseHTTPRequestHandler) -> dict[str, object]:
    """Read JSON or multipart form data from one bounded request body."""
    size = int(handler.headers.get("Content-Length", "0"))
    if size <= 0 or size > 32 * 1024 * 1024:
        raise ValueError("request body must be 1..32 MiB")
    body = handler.rfile.read(size)
    content_type = handler.headers.get("Content-Type", "")
    if content_type.startswith("application/json"):
        value = json.loads(body.decode("utf-8"))
        if not isinstance(value, dict): raise ValueError("JSON body must be an object")
        return value
    if content_type.startswith("multipart/form-data"):
        head = b"Content-Type: " + content_type.encode("ascii")
        head += b"\r\nMIME-Version: 1.0\r\n\r\n"
        message = BytesParser(policy=policy.default).parsebytes(head + body)
        result: dict[str, object] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if not name: continue
            data = part.get_payload(decode=True) or b""
            result[name] = data if part.get_filename() else data.decode("utf-8")
            if part.get_filename(): result["filename"] = Path(part.get_filename()).name
        for key in ("regions", "spool_order"):
            if key in result: result[key] = json.loads(str(result[key]))
        return result
    raise ValueError("use application/json or multipart/form-data")


class Handler(BaseHTTPRequestHandler):
    """Serve docs assets and the JSON API routes."""
    server_version = "DetProfWeb/1.0"

    def _send(self, status: int, data: bytes, mime: str) -> None:
        self.send_response(status); self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()
        try: self.wfile.write(data)
        except (ConnectionAbortedError, BrokenPipeError): pass
        except OSError as exc:
            if getattr(exc, "winerror", None) != 10053: raise

    def _json(self, status: int, value: object) -> None:
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, data, "application/json; charset=utf-8")

    def do_OPTIONS(self) -> None:
        self._send(204, b"", "text/plain")

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._json(200, {"ok": True, "loaded": _STATE.plan is not None}); return
        if path == "/api/plan_data":  # W35: JSON плана для клиентского Canvas
            try: self._json(200, plan_data(_STATE))
            except ValueError as exc: self._json(400, {"error": str(exc)})
            return
        if path.startswith("/api/jobs/"):
            job = find_job(path.rsplit("/", 1)[-1])
            if job is None: self._json(404, {"error": "unknown job"})
            else: self._json(200, job.view())
            return
        rel = unquote(path.lstrip("/")) or "index.html"
        target = (_DOCS / rel).resolve()
        if not target.is_relative_to(_DOCS.resolve()) or not target.is_file():
            self._json(404, {"error": "not found"}); return
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(200, target.read_bytes(), mime)

    def do_POST(self) -> None:
        route = urlsplit(self.path).path
        if route.startswith("/api/jobs/") and route.endswith("/cancel"):
            job = find_job(route.split("/")[3])  # /api/jobs/<id>/cancel
            if job is None: self._json(404, {"error": "unknown job"})
            else:
                job.cancel_flag.set(); self._json(200, job.view())
            return
        try:
            payload = _payload(self)
            if route == "/api/jobs":
                inner = payload.get("payload", {})
                if not isinstance(inner, dict): raise ValueError("payload must be an object")
                self._json(202, submit_job(str(payload.get("op", "")), inner).view())
                return
            if route == "/api/load":
                reset_session()
            result = {"/api/load": lambda: load_file(_STATE, payload),
                      "/api/plan": lambda: load_file(_STATE, payload),
                      "/api/render": lambda: render(_STATE, payload),
                      "/api/dst_preview": lambda: dst_preview(_STATE, payload),
                      "/api/export": lambda: export(_STATE, payload)}.get(route)
            if result is None: self._json(404, {"error": "unknown API route"})
            else: self._json(200, result())
        except (ConnectionAbortedError, BrokenPipeError): return
        except (ValueError, UnicodeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:
            self._json(500, {"error": str(exc)})

    def log_message(self, fmt: str, *args) -> None:
        print("[web] " + fmt % args)


def main(argv: list[str] | None = None) -> int:
    """Run the threaded local API and static-file server."""
    parser = argparse.ArgumentParser(prog="python -m src.web.server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"DetProf Web listening at http://{args.host}:{args.port}")
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
