"""Network Manager service: live throughput, interfaces, diagnostics and history."""
from __future__ import annotations

import socket
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

import psutil

from .telemetry import ServiceError


class NetworkService:
    def __init__(self, config, hardware) -> None:
        self.config = config
        self.hardware = hardware
        self._history: deque[dict[str, Any]] = deque(maxlen=300)
        self._last_sample_at = 0.0
        self._lock = threading.Lock()

    def _interfaces(self) -> list[dict[str, Any]]:
        stats = {}
        try:
            stats = psutil.net_if_stats()
        except Exception:
            pass
        addrs = {}
        try:
            addrs = psutil.net_if_addrs()
        except Exception:
            pass
        counters = {}
        try:
            counters = psutil.net_io_counters(pernic=True) or {}
        except Exception:
            pass
        result = []
        for name, stat in stats.items():
            ipv4 = []
            for addr in addrs.get(name, []):
                family = getattr(socket, "AF_INET", None)
                if addr.family == family and addr.address:
                    ipv4.append(addr.address)
            counters_for = counters.get(name)
            result.append(
                {
                    "name": name,
                    "up": bool(stat.isup),
                    "speed_mbps": stat.speed or None,
                    "addresses": ipv4,
                    "bytes_sent": counters_for.bytes_sent if counters_for else None,
                    "bytes_recv": counters_for.bytes_recv if counters_for else None,
                }
            )
        result.sort(key=lambda i: (not i["up"], i["name"].lower()))
        return result

    def _record_history(self, snap: dict[str, Any]) -> None:
        now = time.time()
        if now - self._last_sample_at < 1.0:
            return
        self._last_sample_at = now
        with self._lock:
            self._history.append({"t": round(now, 2), "down": snap.get("net_down"), "up": snap.get("net_up"), "ping": snap.get("ping_ms")})

    def status(self) -> dict[str, Any]:
        snap = self.hardware.snapshot()
        self._record_history(snap)
        totals = None
        try:
            total = psutil.net_io_counters()
            totals = {"bytes_sent": total.bytes_sent, "bytes_recv": total.bytes_recv}
        except Exception:
            pass
        with self._lock:
            history = list(self._history)
        return {
            "net_down": snap.get("net_down"),
            "net_up": snap.get("net_up"),
            "ping_ms": snap.get("ping_ms"),
            "interfaces": self._interfaces(),
            "totals": totals,
            "history": history,
            "per_app": {
                "supported": False,
                "items": [],
                "reason": "per_process_network_requires_etw",
            },
        }

    def _check(self, name: str, fn, timeout: float = 4.0) -> dict[str, Any]:
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(fn)
        try:
            ok, detail = future.result(timeout=timeout)
            return {"name": name, "ok": bool(ok), "detail": detail}
        except FutureTimeout:
            return {"name": name, "ok": False, "detail": "timeout"}
        except Exception as exc:
            return {"name": name, "ok": False, "detail": f"{type(exc).__name__}: {exc}"}
        finally:
            pool.shutdown(wait=False)

    def diagnose(self) -> dict[str, Any]:
        interfaces = self._interfaces()
        active = [i for i in interfaces if i["up"] and not any(a.startswith("127.") for a in i["addresses"])]
        checks: list[dict[str, Any]] = [
            {"name": "interface", "ok": bool(active), "detail": ", ".join(i["name"] for i in active) or "no active interface"},
        ]

        def dns_check():
            started = time.perf_counter()
            infos = socket.getaddrinfo("cloudflare.com", 443, proto=socket.IPPROTO_TCP)
            return bool(infos), f"{round((time.perf_counter() - started) * 1000, 1)} ms"

        checks.append(self._check("dns", dns_check))

        def tcp_check():
            started = time.perf_counter()
            with socket.create_connection(("1.1.1.1", 53), timeout=2.5):
                return True, f"{round((time.perf_counter() - started) * 1000, 1)} ms"

        checks.append(self._check("internet", tcp_check))

        def relay_check():
            import httpx

            url = str(self.config.get_path("server_url") or "").rstrip("/") + "/api/health"
            response = httpx.get(url, timeout=5.0)
            return response.status_code == 200, f"HTTP {response.status_code}"

        relay_result = self._check("relay", relay_check, timeout=7.0)
        checks.append(relay_result)

        ping = self.hardware.snapshot().get("ping_ms")
        checks.append(
            {
                "name": "latency",
                "ok": ping is not None,
                "detail": f"{ping} ms" if ping is not None else "Unavailable",
            }
        )
        issues = [f"{c['name']}: {c['detail']}" for c in checks if not c["ok"]]
        return {"checks": checks, "issues": issues, "ok": len(issues) == 0}
