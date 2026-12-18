"""Relay client for PCly Desktop. Runs in a background thread so the UI never blocks."""
from __future__ import annotations

import asyncio
import json
import threading
import time
import logging

import websockets

from .config import APP_VERSION, Config

log = logging.getLogger("pcly.agent")


class AgentClient:
    def __init__(self, config: Config, router, on_state=None) -> None:
        self.config = config
        self.router = router
        self.on_state = on_state
        self.connected = False
        self.last_error: str | None = None
        self.device_id: str | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._ws = None
        self._send_lock: asyncio.Lock | None = None

    # ---------- public API ----------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._thread_main, name="pcly-agent", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._loop is not None:
            try:
                self._loop.call_soon_threadsafe(self._cancel)
            except RuntimeError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=3)

    def reconnect(self) -> None:
        """Force the current connection to drop so a new credential is used."""
        if self._loop is not None:
            try:
                self._loop.call_soon_threadsafe(self._cancel)
            except RuntimeError:
                pass

    def notify(self, kind: str, severity: str, title: str, body: str) -> None:
        if self._loop is not None and self.connected:
            payload = {"kind": kind, "severity": severity, "title": title, "body": body}
            try:
                asyncio.run_coroutine_threadsafe(self._send({"type": "notify", "notification": payload}), self._loop)
            except RuntimeError:
                pass

    # ---------- internals ----------
    def _emit_state(self, connected: bool) -> None:
        if self.on_state:
            try:
                self.on_state(connected, self.last_error)
            except Exception:
                log.exception("state callback failed")

    def _cancel(self) -> None:
        ws = self._ws
        if ws is not None:
            asyncio.ensure_future(ws.close())

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        self._send_lock = asyncio.Lock()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main())
        except Exception:
            log.exception("agent thread stopped")
        finally:
            loop.close()
            self._loop = None

    async def _sleep(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while not self._stop.is_set() and time.monotonic() < end:
            await asyncio.sleep(min(0.25, max(0.0, end - time.monotonic())))

    async def _send(self, payload: dict) -> None:
        ws = self._ws
        if ws is None:
            return
        lock = self._send_lock
        if lock is None:
            await ws.send(json.dumps(payload))
            return
        async with lock:
            await ws.send(json.dumps(payload))

    async def _main(self) -> None:
        backoff = 2.0
        while not self._stop.is_set():
            token = self.config.get_path("device_token")
            relay = (self.config.get_path("relay_url") or "").strip()
            if not token or not relay:
                await self._sleep(2.0)
                continue
            url = relay.rstrip("/") + "/ws/device"
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=20, max_size=8 * 1024 * 1024) as ws:
                    self._ws = ws
                    await self._send({"type": "auth", "token": token, "agent_version": APP_VERSION})
                    raw = await asyncio.wait_for(ws.recv(), timeout=10)
                    msg = json.loads(raw)
                    if msg.get("type") != "auth_ok":
                        raise RuntimeError(msg.get("error") or "auth_failed")
                    self.last_error = None
                    self.device_id = msg.get("device_id")
                    self.connected = True
                    backoff = 2.0
                    self._emit_state(True)
                    await self._session(ws)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.debug("relay disconnected: %s", self.last_error)
            finally:
                self._ws = None
                if self.connected:
                    self.connected = False
                    self._emit_state(False)
            await self._sleep(backoff)
            backoff = min(backoff * 2.0, 30.0)

    async def _session(self, ws) -> None:
        async def push_telemetry() -> None:
            while not self._stop.is_set():
                try:
                    snap = await asyncio.to_thread(self.router.telemetry)
                    await self._send({"type": "telemetry", "data": snap})
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    log.debug("telemetry failed: %s", exc)
                    return
                await asyncio.sleep(2.0)

        async def receive_commands() -> None:
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("type") == "command":
                    asyncio.create_task(self._handle_command(msg))
                elif isinstance(msg, dict) and msg.get("type") == "pong":
                    continue

        tasks = [asyncio.create_task(push_telemetry()), asyncio.create_task(receive_commands())]
        try:
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                exc = task.exception() if not task.cancelled() else None
                if exc is not None:
                    raise exc
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _handle_command(self, msg: dict) -> None:
        cmd_id = msg.get("id")
        action = str(msg.get("action") or "")
        payload = msg.get("payload") if isinstance(msg.get("payload"), dict) else {}
        try:
            result = await asyncio.to_thread(self.router.handle, action, payload)
        except Exception as exc:
            log.exception("command crashed: %s", action)
            result = {"ok": False, "error": f"internal_error: {exc}"}
        try:
            await self._send(
                {
                    "type": "result",
                    "id": cmd_id,
                    "ok": bool(result.get("ok")),
                    "data": result.get("data"),
                    "error": result.get("error"),
                }
            )
        except Exception:
            log.debug("could not send result for %s", action)
