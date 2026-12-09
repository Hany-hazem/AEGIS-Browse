"""Server side of the worker heartbeat connection (brief B8, ADR-05).

The AI PC dials out to /v1/worker. This registry keeps the one active socket, sends jobs, and resolves
results. Lives in memory: correct only with exactly one server process (ADR-01)."""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

log = logging.getLogger("aegis.worker")

STALE_AFTER_S = 15.0
MAX_MSG_BYTES = 256 * 1024


class WorkerUnavailable(Exception):
    """No fresh worker, model down, socket dropped, deadline passed or bad output."""


class NotAFault(WorkerUnavailable):
    """Not counted by the router breakers (ADR-33): refused before sending (offline, model down, no time left)
    or the socket dropped (the worker is gone and its status already says so)."""


@dataclass
class _Conn:
    ws: WebSocket
    worker_id: str
    models: dict[str, str] = field(default_factory=dict)   # name -> up|down|loading
    last_beat: float = field(default_factory=time.monotonic)
    queue_depth: int = 0
    gpu_mem_free_mb: list[int] = field(default_factory=list)
    pending: dict[str, asyncio.Future] = field(default_factory=dict)


class WorkerRegistry:
    def __init__(self) -> None:
        self._conn: _Conn | None = None
        self._send_lock = asyncio.Lock()

    # ---- status ----
    def online(self) -> bool:
        c = self._conn
        return c is not None and time.monotonic() - c.last_beat < STALE_AFTER_S

    def model_up(self, name: str) -> bool:
        return self.online() and self._conn is not None and self._conn.models.get(name) == "up"

    def load(self) -> int:
        """Jobs this server is waiting on plus the worker's own queue; 0 when offline (the fallback path decides)."""
        c = self._conn
        return len(c.pending) + c.queue_depth if self.online() and c is not None else 0

    def is_busy(self, threshold: int) -> bool:
        """True only when active + worker-queued jobs reach `threshold`."""
        return self.load() >= threshold

    def status(self) -> dict[str, Any]:
        c = self._conn
        if not self.online() or c is None:
            return {"worker": "offline", "models": {}}
        return {"worker": "online", "models": dict(c.models), "queue_depth": c.queue_depth,
                "gpu_mem_free_mb": c.gpu_mem_free_mb}

    # ---- connection lifecycle (called by the WS endpoint) ----
    async def serve(self, ws: WebSocket, worker_id: str, hello: dict[str, Any]) -> None:
        old = self._conn
        conn = _Conn(ws=ws, worker_id=worker_id)
        self._handle(conn, hello)
        self._conn = conn
        if old is not None:
            log.warning("worker %s replaced an existing connection", worker_id)
            self._fail_all(old, "replaced")
            try:
                await old.ws.close(code=4000)
            except Exception:  # noqa: BLE001
                pass
        try:
            while True:
                raw = await ws.receive_text()
                if len(raw.encode()) > MAX_MSG_BYTES:
                    log.warning("worker message too large; dropped")
                    continue
                self._handle(conn, json.loads(raw))
        finally:
            self._fail_all(conn, "socket closed")
            if self._conn is conn:
                self._conn = None

    def _handle(self, conn: _Conn, msg: dict[str, Any]) -> None:
        kind = msg.get("type")
        if kind in ("hello", "heartbeat"):
            conn.last_beat = time.monotonic()
            conn.models = {str(k): str(v) for k, v in (msg.get("models") or {}).items()}
            conn.queue_depth = int(msg.get("queue_depth") or 0)
            conn.gpu_mem_free_mb = list(msg.get("gpu_mem_free_mb") or [])
        elif kind == "result":
            fut = conn.pending.pop(str(msg.get("job_id")), None)  # only jobs sent on THIS socket
            if fut and not fut.done():
                fut.set_result(msg)

    @staticmethod
    def _fail_all(conn: _Conn, why: str) -> None:
        for fut in conn.pending.values():
            if not fut.done():
                fut.set_exception(NotAFault(why))
        conn.pending.clear()

    # ---- jobs ----
    async def run(self, task: str, payload: dict[str, Any], *, deadline_s: float,
                  needs: tuple[str, ...] = ()) -> dict[str, Any]:
        c = self._conn
        if not self.online() or c is None:
            raise NotAFault("worker offline")
        for name in needs:
            if c.models.get(name) != "up":
                raise NotAFault(f"model {name} not up")
        if deadline_s <= 0.05:
            raise NotAFault("deadline passed")
        job_id = str(uuid.uuid4())
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        c.pending[job_id] = fut
        msg = {"type": "job", "job_id": job_id, "task": task, "payload": payload,
               "deadline_ms": int(deadline_s * 1000)}
        try:
            async with self._send_lock:
                await c.ws.send_text(json.dumps(msg, ensure_ascii=False))
            res = await asyncio.wait_for(fut, timeout=deadline_s)
        except asyncio.TimeoutError as e:
            raise WorkerUnavailable(f"{task} timed out") from e
        except WorkerUnavailable:
            raise
        except Exception as e:  # noqa: BLE001  (socket send failure: the socket is gone, like _fail_all)
            raise NotAFault(f"{task} send failed: {type(e).__name__}") from e
        finally:
            c.pending.pop(job_id, None)
        if not res.get("ok"):
            raise WorkerUnavailable(f"{task} failed: {res.get('error', 'unknown')}")
        return res.get("output") or {}


registry = WorkerRegistry()
