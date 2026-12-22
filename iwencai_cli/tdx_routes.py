from __future__ import annotations

import asyncio
import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, StrictStr

from . import tdx, tdx_hosts

router = APIRouter(prefix="/api/tdx", tags=["TDX 行情"])
logger = logging.getLogger(__name__)
SHANGHAI = timezone(timedelta(hours=8))
_data_slots = threading.BoundedSemaphore(4)
_maintenance_lock = threading.Lock()
_maintenance_state_lock = threading.Lock()
_maintenance_state = {"running": None, "last_error": None}


class QuotesRequest(BaseModel):
    codes: list[StrictStr] = Field(description="1 至 50 个沪深 A 股六位代码，保留前导零")


@contextmanager
def _data_slot():
    if not _data_slots.acquire(blocking=False):
        raise HTTPException(429, "TDX 取数请求过多，请稍后重试", headers={"Retry-After": "2"})
    try:
        yield
    finally:
        _data_slots.release()


@router.get("/status")
def tdx_status() -> dict:
    with _maintenance_state_lock:
        maintenance = dict(_maintenance_state)
    return {"success": True, "source": "tdx", **tdx_hosts.status(), "maintenance": maintenance}


@router.post("/quotes")
def tdx_quotes(request: QuotesRequest) -> dict:
    if not 1 <= len(request.codes) <= 50:
        raise HTTPException(422, "codes 必须包含 1 至 50 个股票代码")
    try:
        codes = list(dict.fromkeys(tdx.normalize_code(code) for code in request.codes))
        with _data_slot():
            result = tdx.get_quotes(codes)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except tdx.TdxUnavailableError as exc:
        raise HTTPException(503, str(exc), headers={"Retry-After": "5"}) from exc
    return {"success": True, **result}


@router.get("/kline")
def tdx_kline(
    code: str = Query(description="沪深 A 股六位代码"),
    period: Literal["1d", "1m", "5m"] = "1d",
    count: int = Query(default=60, ge=1, le=10000),
    start_time: str | None = None,
    end_time: str | None = None,
) -> dict:
    try:
        with _data_slot():
            result = tdx.get_kline(
                code, period=period, count=count, start_time=start_time, end_time=end_time,
            )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except tdx.TdxUnavailableError as exc:
        raise HTTPException(503, str(exc), headers={"Retry-After": "5"}) from exc
    return {"success": True, **result}


def _run_maintenance(operation: str) -> dict:
    if not _maintenance_lock.acquire(blocking=False):
        raise HTTPException(429, "TDX 节点维护正在进行，请稍后重试", headers={"Retry-After": "5"})
    with _maintenance_state_lock:
        _maintenance_state["running"] = operation
    try:
        if operation == "refresh":
            result = tdx_hosts.refresh_remote_tdx_hosts()
        else:
            result = tdx_hosts.preflight_tdx_hosts()
        result_status = result.get("status")
        if result_status == "busy":
            raise HTTPException(429, "TDX 节点探测仍在清理连接，请稍后重试", headers={"Retry-After": "5"})
        error = None
        if result_status in {"failed", "stale"}:
            error = result.get("error") or (
                "远程地址刷新失败，继续使用现有节点" if operation == "refresh"
                else "本轮预检没有找到可用节点"
            )
            logger.warning("TDX %s: %s", operation, result)
        with _maintenance_state_lock:
            _maintenance_state["last_error"] = error
        return {"success": True, **result}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("TDX 节点维护失败: %s", operation)
        with _maintenance_state_lock:
            _maintenance_state["last_error"] = str(exc)
        raise HTTPException(503, "TDX 节点维护失败，请查看服务日志") from exc
    finally:
        with _maintenance_state_lock:
            _maintenance_state["running"] = None
        _maintenance_lock.release()


@router.post("/hosts/refresh")
def tdx_refresh_hosts() -> dict:
    return _run_maintenance("refresh")


@router.post("/hosts/preflight")
def tdx_preflight_hosts() -> dict:
    return _run_maintenance("preflight")


def _scheduled_jobs(now: datetime) -> list[tuple[datetime, str]]:
    jobs = []
    for offset in range(8):
        day = (now + timedelta(days=offset)).date()
        if day.weekday() >= 5:
            continue
        for hour, minute, operation in ((9, 10, "refresh"), (12, 50, "preflight"), (15, 15, "refresh")):
            scheduled_at = datetime(day.year, day.month, day.day, hour, minute, tzinfo=SHANGHAI)
            if scheduled_at > now:
                jobs.append((scheduled_at, operation))
    return sorted(jobs)


async def maintain_tdx_hosts(stop: asyncio.Event) -> None:
    """后台预热与维护节点，不阻塞服务启动，也不触发用户股票报价刷新。"""
    operation = "refresh"
    while not stop.is_set():
        try:
            await asyncio.to_thread(_run_maintenance, operation)
            if operation == "refresh" and not stop.is_set():
                await asyncio.to_thread(_run_maintenance, "preflight")
        except HTTPException as exc:
            logger.warning("TDX 后台维护本轮结束: %s", exc.detail)
        if stop.is_set():
            return
        scheduled_at, operation = _scheduled_jobs(datetime.now(SHANGHAI))[0]
        wait_seconds = max(0.0, (scheduled_at - datetime.now(SHANGHAI)).total_seconds())
        try:
            await asyncio.wait_for(stop.wait(), timeout=wait_seconds)
        except asyncio.TimeoutError:
            pass
