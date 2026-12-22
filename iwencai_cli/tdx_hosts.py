"""通达信节点发现、健康记录与后台验活。"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from importlib.resources import files
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen


logger = logging.getLogger(__name__)
_DEFAULT_PORT = 7709
_DEFAULT_REMOTE_URLS = (
    "https://raw.githubusercontent.com/electkismet/eltdx/main/src/eltdx/tdx_server.json",
    "https://raw.githubusercontent.com/tabman2026/pyqauto/main/config/pytdx_servers_extra.json",
)
_REMOTE_TIMEOUT_SECONDS = 8.0
_REMOTE_MAX_BYTES = 1024 * 1024
_MAX_REMOTE_ENDPOINTS = 200
_PREFLIGHT_MAX_ENDPOINTS = 12
_PREFLIGHT_WORKERS = 4
_PREFLIGHT_TARGET = 4
_PREFLIGHT_BUDGET_SECONDS = 20.0
_PROBE_TIMEOUT_SECONDS = 4.0


@dataclass(frozen=True)
class TDXEndpoint:
    host: str
    port: int = _DEFAULT_PORT

    def __str__(self) -> str:
        return f"{self.host}:{self.port}"


@dataclass
class _EndpointState:
    verified: bool = False
    success_count: int = 0
    failure_count: int = 0
    unavailable_until: float = 0.0
    last_failure_reason: str = ""
    last_success_at: Optional[str] = None
    average_response_seconds: Optional[float] = None


_lock = threading.RLock()
_refresh_lock = threading.Lock()
_preflight_lock = threading.Lock()
_states: dict[TDXEndpoint, _EndpointState] = {}
_active_endpoint: Optional[TDXEndpoint] = None
_last_refresh: Optional[dict] = None
_last_preflight: Optional[dict] = None


def _timestamp() -> str:
    return datetime.now(timezone(timedelta(hours=8))).isoformat()


def _env_number(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, ""))
    except ValueError:
        return default
    return value if 0 <= value < float("inf") else default


def _default_port() -> int:
    value = _env_number("TDX_PORT", _DEFAULT_PORT)
    return int(value) if int(value) == value and 1 <= value <= 65535 else _DEFAULT_PORT


def _snapshot_path() -> Path:
    configured = os.getenv("TDX_HOST_SNAPSHOT_PATH")
    if configured:
        return Path(configured).expanduser()
    data_dir = os.getenv("IWENCAI_DATA_DIR")
    if data_dir:
        root = Path(data_dir).expanduser()
    elif os.getenv("APPDATA"):
        root = Path(os.environ["APPDATA"]) / "iwencai-py"
    else:
        root = Path.home() / ".iwencai-auth"
    return root / "tdx" / "hosts.json"


def _parse_endpoints(raw: str, default_port: int) -> list[TDXEndpoint]:
    result = []
    for item in raw.replace(";", ",").split(","):
        text = item.strip()
        if not text:
            continue
        host, separator, port_text = text.partition(":")
        try:
            port = int(port_text) if separator else default_port
        except ValueError:
            continue
        if host and not any(char.isspace() for char in host) and 1 <= port <= 65535:
            result.append(TDXEndpoint(host, port))
    return list(dict.fromkeys(result))


def _payload_endpoints(payload: object) -> list[TDXEndpoint]:
    if isinstance(payload, dict):
        payload = next(
            (payload[key] for key in ("hosts", "endpoints", "servers", "data")
             if isinstance(payload.get(key), list)),
            [],
        )
    if not isinstance(payload, list):
        return []
    result = []
    for item in payload[:_MAX_REMOTE_ENDPOINTS]:
        if isinstance(item, dict):
            host = item.get("host") or item.get("ip")
            text = f"{host}:{item.get('port', _default_port())}" if host else item.get("address", "")
        else:
            text = item
        if not isinstance(text, str):
            continue
        for endpoint in _parse_endpoints(text, _default_port()):
            try:
                ipaddress.ip_address(endpoint.host)
            except ValueError:
                continue
            result.append(endpoint)
    return list(dict.fromkeys(result))


def _snapshot_endpoints() -> list[TDXEndpoint]:
    try:
        payload = json.loads(_snapshot_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return _payload_endpoints(payload)


def _builtin_endpoints() -> list[TDXEndpoint]:
    try:
        raw = files("tdxdata").joinpath("servers.txt").read_text(encoding="utf-8")
    except (ImportError, OSError):
        return []
    raw = ",".join(line.partition("#")[0].strip() for line in raw.splitlines())
    return _parse_endpoints(raw, _default_port())


def _candidate_endpoints() -> list[TDXEndpoint]:
    configured = _parse_endpoints(os.getenv("TDX_HOST", ""), _default_port())
    configured += _parse_endpoints(os.getenv("TDX_HOSTS", ""), _default_port())
    # 每次读取本地候选，首次缺少依赖或快照时不缓存空池。
    return list(dict.fromkeys(configured + _snapshot_endpoints() + _builtin_endpoints()))


def _ordered_endpoints(exclude: Iterable[TDXEndpoint] = ()) -> list[TDXEndpoint]:
    candidates = _candidate_endpoints()
    excluded = set(exclude)
    now = time.monotonic()
    with _lock:
        for endpoint in candidates:
            _states.setdefault(endpoint, _EndpointState())
        available = [endpoint for endpoint in candidates
                     if endpoint not in excluded and _states[endpoint].unavailable_until <= now]
        order = {endpoint: index for index, endpoint in enumerate(candidates)}
        return sorted(available, key=lambda endpoint: (
            endpoint != _active_endpoint,
            not _states[endpoint].verified,
            _states[endpoint].average_response_seconds if _states[endpoint].verified else 0,
            order[endpoint],
        ))


def acquire_endpoint(exclude: Iterable[TDXEndpoint] = ()) -> Optional[TDXEndpoint]:
    """只选择节点，不发起网络请求；调用方负责验活及上报取数结果。"""
    candidates = _ordered_endpoints(exclude)
    return candidates[0] if candidates else None


def report_success(endpoint: TDXEndpoint, elapsed_seconds: float = 0.0) -> None:
    global _active_endpoint
    with _lock:
        state = _states.setdefault(endpoint, _EndpointState())
        state.verified = True
        state.success_count += 1
        state.unavailable_until = 0.0
        state.last_failure_reason = ""
        state.last_success_at = _timestamp()
        sample = max(float(elapsed_seconds), 0.0)
        previous = state.average_response_seconds
        state.average_response_seconds = sample if previous is None else previous * 0.7 + sample * 0.3
        _active_endpoint = endpoint


def report_failure(endpoint: TDXEndpoint, reason: str = "") -> None:
    global _active_endpoint
    with _lock:
        state = _states.setdefault(endpoint, _EndpointState())
        state.verified = False
        state.failure_count += 1
        state.last_failure_reason = reason
        state.unavailable_until = time.monotonic() + _env_number("TDX_HOST_COOLDOWN_SECONDS", 600.0)
        if _active_endpoint == endpoint:
            _active_endpoint = None


def request_max_attempts() -> int:
    return max(1, int(_env_number("TDX_MAX_REQUEST_ATTEMPTS", 5.0)))


def status() -> dict:
    candidates = _candidate_endpoints()
    now = time.monotonic()
    with _lock:
        rows = []
        for endpoint in candidates:
            state = _states.setdefault(endpoint, _EndpointState())
            rows.append({
                "host": endpoint.host,
                "port": endpoint.port,
                "available": state.unavailable_until <= now,
                "verified": state.verified,
                "success_count": state.success_count,
                "failure_count": state.failure_count,
                "last_failure_reason": state.last_failure_reason,
                "last_success_at": state.last_success_at,
                "average_response_seconds": state.average_response_seconds,
                "cooldown_remaining_seconds": round(max(0.0, state.unavailable_until - now), 2),
            })
        active = _active_endpoint if _active_endpoint in candidates else None
        return {
            "active_endpoint": str(active) if active else None,
            "endpoints": rows,
            "snapshot_path": str(_snapshot_path()),
            "last_refresh": dict(_last_refresh) if _last_refresh else None,
            "last_preflight": dict(_last_preflight) if _last_preflight else None,
        }


def _fetch_remote_source(url: str) -> list[TDXEndpoint]:
    if urlparse(url).scheme != "https" or not urlparse(url).netloc:
        raise ValueError("远程节点清单只允许 HTTPS URL")
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "iwencai-tdx/1.0"})
    with urlopen(request, timeout=_REMOTE_TIMEOUT_SECONDS) as response:
        raw = response.read(_REMOTE_MAX_BYTES + 1)
    if len(raw) > _REMOTE_MAX_BYTES:
        raise ValueError("远程节点清单超过大小限制")
    endpoints = _payload_endpoints(json.loads(raw.decode("utf-8-sig")))
    if not endpoints:
        raise ValueError("远程节点清单没有有效地址")
    return endpoints


def _write_snapshot(endpoints: list[TDXEndpoint], sources: list[str]) -> None:
    path = _snapshot_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "updated_at": _timestamp(),
        "sources": sources,
        "endpoints": [{"host": endpoint.host, "port": endpoint.port} for endpoint in endpoints],
    }
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def refresh_remote_tdx_hosts() -> dict:
    global _last_refresh
    if not _refresh_lock.acquire(blocking=False):
        return {"status": "busy", "reason": "already_running"}
    try:
        configured = os.getenv("TDX_REMOTE_SOURCE_URLS")
        sources = list(_DEFAULT_REMOTE_URLS) if configured is None else [
            url.strip() for url in configured.replace(";", ",").split(",") if url.strip()
        ]
        endpoints = []
        failures = []
        # 清单数和每源超时都有上限，避免错误配置长期占用后台任务。
        sources = list(dict.fromkeys(sources))[:4]
        for source in sources:
            try:
                endpoints.extend(_fetch_remote_source(source))
            except Exception as exc:
                failures.append({"url": source, "error": str(exc)})
                logger.warning("通达信节点清单刷新失败 %s: %s", source, exc)
        endpoints = list(dict.fromkeys(endpoints))[:_MAX_REMOTE_ENDPOINTS]
        result = {"status": "disabled", "source_count": len(sources), "endpoint_count": 0,
                  "snapshot_path": str(_snapshot_path()), "failures": failures}
        if endpoints:
            try:
                _write_snapshot(endpoints, sources)
                result.update(status="ok", endpoint_count=len(endpoints))
            except OSError as exc:
                result.update(status="failed", error=str(exc), endpoint_count=len(_snapshot_endpoints()))
        elif sources:
            cached = _snapshot_endpoints()
            result.update(status="stale" if cached else "failed", endpoint_count=len(cached))
        result["finished_at"] = _timestamp()
        with _lock:
            _last_refresh = dict(result)
        return result
    finally:
        _refresh_lock.release()


def _probe_endpoint(endpoint: TDXEndpoint, stopped: threading.Event, clients: dict,
                    clients_lock: threading.Lock) -> tuple[bool, float, str]:
    client = None
    started = time.monotonic()
    try:
        from tdxdata import TdxClient

        with clients_lock:
            if stopped.is_set():
                return False, 0.0, "cancelled"
            client = TdxClient(endpoint.host, endpoint.port)
            clients[endpoint] = client
        client.connect()
        if stopped.is_set():
            return False, time.monotonic() - started, "cancelled"
        if client.sock:
            client.sock.settimeout(_PROBE_TIMEOUT_SECONDS)
        quotes = client.quotes([(0, "000001")])
        bars = client.bars(9, "000001", 0, 1, market=0)
        if not quotes or not bars:
            raise ValueError("报价或日K验活返回空")
        return True, time.monotonic() - started, ""
    except Exception as exc:
        return False, time.monotonic() - started, str(exc)
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                logger.debug("关闭通达信验活连接失败", exc_info=True)
        with clients_lock:
            clients.pop(endpoint, None)


def preflight_tdx_hosts() -> dict:
    global _last_preflight
    if not _preflight_lock.acquire(blocking=False):
        return {"status": "busy", "reason": "already_running"}
    executor = None
    futures = {}
    stopped = threading.Event()
    clients: dict[TDXEndpoint, object] = {}
    clients_lock = threading.Lock()
    try:
        endpoints = _ordered_endpoints()[:_PREFLIGHT_MAX_ENDPOINTS]
        executor = ThreadPoolExecutor(max_workers=_PREFLIGHT_WORKERS, thread_name_prefix="tdx-probe")
        futures = {executor.submit(_probe_endpoint, endpoint, stopped, clients, clients_lock): endpoint
                   for endpoint in endpoints}
        pending = set(futures)
        live = []
        attempted = 0
        deadline = time.monotonic() + _PREFLIGHT_BUDGET_SECONDS
        while pending and len(live) < _PREFLIGHT_TARGET:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            done, pending = wait(pending, timeout=remaining, return_when=FIRST_COMPLETED)
            for future in done:
                endpoint = futures[future]
                success, elapsed, reason = future.result()
                attempted += 1
                if success:
                    report_success(endpoint, elapsed)
                    live.append(endpoint)
                elif reason != "cancelled":
                    report_failure(endpoint, reason)
        timed_out = bool(pending and len(live) < _PREFLIGHT_TARGET)
        if timed_out:
            with clients_lock:
                unfinished = list(clients)
            for endpoint in unfinished:
                report_failure(endpoint, "验活超过时间预算")
        result = {"status": "ok" if live else "failed", "probe_count": attempted,
                  "candidate_count": len(endpoints), "live_count": len(live),
                  "live_hosts": [str(endpoint) for endpoint in live], "timed_out": timed_out,
                  "finished_at": _timestamp()}
        with _lock:
            _last_preflight = dict(result)
        return result
    finally:
        stopped.set()
        # 预算耗尽或已找到足够节点时关闭在途 socket，后台线程只做连接清理。
        with clients_lock:
            active_clients = list(clients.values())
        for client in active_clients:
            try:
                client.close()
            except Exception:
                logger.debug("取消通达信验活连接失败", exc_info=True)
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
        unfinished_futures = [future for future in futures if not future.done()]
        if unfinished_futures:
            cleanup_lock = threading.Lock()
            remaining = [len(unfinished_futures)]

            def release_after_cleanup(_future) -> None:
                with cleanup_lock:
                    remaining[0] -= 1
                    if remaining[0] == 0:
                        _preflight_lock.release()

            for future in unfinished_futures:
                future.add_done_callback(release_after_cleanup)
        else:
            _preflight_lock.release()
