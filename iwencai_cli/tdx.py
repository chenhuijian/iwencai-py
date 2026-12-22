from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, time as datetime_time, timedelta, timezone
import math
import re
import time
from typing import Any, Optional

try:
    from tdxdata import TdxClient
except ImportError:  # 服务仍可提供问财接口，调用行情接口时再提示依赖缺失。
    TdxClient = None

from . import tdx_hosts


_SHANGHAI = timezone(timedelta(hours=8))
_CODE_PATTERN = re.compile(r"(?:000|001|002|003|300|301|600|601|603|605|688|689)[0-9]{3}")
_PERIOD_CATEGORIES = {"1d": 9, "1m": 8, "5m": 0}
_MAX_PAGE_SIZE = 800


class TdxUnavailableError(RuntimeError):
    pass


def normalize_code(value: str) -> str:
    if not isinstance(value, str) or not _CODE_PATTERN.fullmatch(value.strip()):
        raise ValueError("股票代码必须是六位沪深 A 股代码，不支持指数、ETF 或北交所股票")
    return value.strip()


def market_of(code: str) -> int:
    return 1 if normalize_code(code).startswith("6") else 0


def _now() -> str:
    return datetime.now(_SHANGHAI).isoformat(timespec="seconds")


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _positive_number(value: Any) -> Optional[float]:
    number = _number(value)
    return number if number is not None and number > 0 else None


def _nonnegative_number(value: Any) -> Optional[float]:
    number = _number(value)
    return number if number is not None and number >= 0 else None


def _endpoint_name(endpoint: tdx_hosts.TDXEndpoint) -> str:
    return f"{endpoint.host}:{endpoint.port}"


@contextmanager
def _connection(endpoint: tdx_hosts.TDXEndpoint, timeout: float):
    if TdxClient is None:
        raise TdxUnavailableError("TDX 行情依赖未安装，请安装项目依赖 tdxdata")
    client = TdxClient(endpoint.host, endpoint.port)
    try:
        client.connect()
        if client.sock is not None:
            client.sock.settimeout(timeout)
        yield client
    finally:
        try:
            client.close()
        except Exception:
            pass


def _quote(
    row: dict[str, Any], code: str, fetched_at: str, endpoint: str,
) -> Optional[dict[str, Any]]:
    price = _positive_number(row.get("price"))
    if price is None:
        return None
    prev_close = _positive_number(row.get("last_close"))
    change = price - prev_close if prev_close is not None else None
    if change is not None and not math.isfinite(change):
        change = None
    change_pct = change / prev_close * 100 if change is not None else None
    if change_pct is not None and not math.isfinite(change_pct):
        change_pct = None
    return {
        "code": code,
        "market": "SH" if market_of(code) else "SZ",
        "price": price,
        "prev_close": prev_close,
        "change": round(change, 4) if change is not None else None,
        "change_pct": round(change_pct, 4) if change_pct is not None else None,
        "open": _positive_number(row.get("open")),
        "high": _positive_number(row.get("high")),
        "low": _positive_number(row.get("low")),
        "volume": _nonnegative_number(row.get("vol")),
        "amount": _nonnegative_number(row.get("amount")),
        "fetched_at": fetched_at,
        "endpoint": endpoint,
    }


def _probe_quote(client) -> bool:
    rows = client.quotes([(0, "000001")])
    return isinstance(rows, list) and any(
        isinstance(row, dict)
        and row.get("code") == "000001"
        and row.get("market") == 0
        and _positive_number(row.get("price")) is not None
        for row in rows
    )


def get_quotes(codes: list[str]) -> dict[str, Any]:
    if not isinstance(codes, list) or not codes or len(codes) > 50:
        raise ValueError("codes 必须包含 1 到 50 个股票代码")
    normalized_codes = list(dict.fromkeys(normalize_code(code) for code in codes))
    pending = list(normalized_codes)
    quotes: dict[str, Any] = {}
    errors: list[dict[str, str]] = []
    excluded = []
    successful_reads = 0

    for _ in range(tdx_hosts.request_max_attempts()):
        endpoint = tdx_hosts.acquire_endpoint(exclude=excluded)
        if endpoint is None:
            break
        excluded.append(endpoint)
        endpoint_name = _endpoint_name(endpoint)
        started_at = time.perf_counter()
        matched_rows = 0
        missing_errors = []
        try:
            with _connection(endpoint, 5) as client:
                # 当前行情节点对多股协议包支持不一致；同次请求复用连接逐股读取。
                for code in list(pending):
                    rows = client.quotes([(market_of(code), code)])
                    if not isinstance(rows, list):
                        raise RuntimeError("TDX 节点返回的报价格式无效")
                    fetched_at = _now()
                    row = next(
                        (
                            row for row in rows
                            if isinstance(row, dict)
                            and row.get("code") == code
                            and row.get("market") == market_of(code)
                        ),
                        None,
                    )
                    if row is not None:
                        matched_rows += 1
                        successful_reads += 1
                        pending.remove(code)
                    quote = _quote(row, code, fetched_at, endpoint_name) if row is not None else None
                    if quote is not None:
                        quotes[code] = quote
                    else:
                        missing_errors.append({"code": code, "endpoint": endpoint_name, "message": "未返回有效现价"})
                if matched_rows == 0:
                    # 单个代码可能暂无行情；用已知股票区分节点失效，缺失代码继续交给备用节点补查。
                    if not _probe_quote(client):
                        raise RuntimeError("TDX 节点未返回任何匹配的股票报价且验活失败")
                    successful_reads += 1
                errors.extend(missing_errors)
            tdx_hosts.report_success(endpoint, elapsed_seconds=time.perf_counter() - started_at)
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            tdx_hosts.report_failure(endpoint, reason=message)
            errors.append({"endpoint": endpoint_name, "message": message})
        if not pending:
            break

    if successful_reads == 0:
        raise TdxUnavailableError(errors[-1]["message"] if errors else "没有可用的 TDX 行情节点")
    return {
        "source": "tdx",
        "fetched_at": _now(),
        "quotes": quotes,
        "missing_codes": [code for code in normalized_codes if code not in quotes],
        "errors": errors,
    }


def _parse_time(value: Any, *, end_of_day: bool = False) -> datetime:
    if isinstance(value, str):
        value = value.strip()
        try:
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                value = date.fromisoformat(value)
            else:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("时间必须是有效日期或 ISO 8601 时间") from exc
    if isinstance(value, datetime):
        try:
            return value.replace(tzinfo=_SHANGHAI) if value.tzinfo is None else value.astimezone(_SHANGHAI)
        except (ValueError, OverflowError) as exc:
            raise ValueError("时间超出可用范围") from exc
    if isinstance(value, date):
        return datetime.combine(value, datetime_time.max if end_of_day else datetime_time.min, _SHANGHAI)
    raise ValueError("时间必须是有效日期或 ISO 8601 时间")


def _bar(row: Any, period: str = "1d") -> Optional[tuple[datetime, dict[str, Any]]]:
    if not isinstance(row, dict):
        return None
    try:
        bar_time = _parse_time(row.get("datetime"))
    except ValueError:
        return None
    prices = {field: _positive_number(row.get(field)) for field in ("open", "high", "low", "close")}
    if any(value is None for value in prices.values()):
        return None
    volume = _nonnegative_number(row.get("vol"))
    if volume is not None and period in ("1m", "5m"):
        # 分钟线原始成交量为股，日线和报价已是手；统一按每手 100 股输出。
        volume /= 100
    return bar_time, {
        "datetime": bar_time.isoformat(),
        **prices,
        "volume": volume,
        "amount": _nonnegative_number(row.get("amount")),
    }


def _check_empty_history(client) -> None:
    # 无历史记录也可能是节点失效；仅在首页全空时，用已知股票的报价和日线验活。
    bars = client.bars(9, "000001", 0, 1, market=0) if _probe_quote(client) else []
    if not isinstance(bars, list) or not any(_bar(row) is not None for row in bars):
        raise RuntimeError("TDX 节点返回空 K 线且验活失败")


def get_kline(
    code: str,
    period: str = "1d",
    count: int = 60,
    start_time: Any = None,
    end_time: Any = None,
) -> dict[str, Any]:
    code = normalize_code(code)
    if not isinstance(period, str) or period not in _PERIOD_CATEGORIES:
        raise ValueError("period 只支持 1d、1m 或 5m")
    if type(count) is not int or not 1 <= count <= 10000:
        raise ValueError("count 必须是 1 到 10000 的整数")
    start = _parse_time(start_time) if start_time is not None else None
    end = _parse_time(end_time, end_of_day=True) if end_time is not None else None
    if start is not None and end is not None and start > end:
        raise ValueError("start_time 不能晚于 end_time")
    excluded = []
    last_error = "没有可用的 TDX 行情节点"

    for _ in range(tdx_hosts.request_max_attempts()):
        endpoint = tdx_hosts.acquire_endpoint(exclude=excluded)
        if endpoint is None:
            break
        excluded.append(endpoint)
        started_at = time.perf_counter()
        rows = []
        exhausted = False
        try:
            with _connection(endpoint, 8) as client:
                offset = 0
                while offset < count:
                    page_count = min(_MAX_PAGE_SIZE, count - offset)
                    page = client.bars(_PERIOD_CATEGORIES[period], code, offset, page_count, market=market_of(code))
                    if not isinstance(page, list):
                        raise RuntimeError("TDX 节点返回的 K 线格式无效")
                    if offset == 0 and not page:
                        _check_empty_history(client)
                    rows.extend(page[:page_count])
                    if len(page) < page_count:
                        exhausted = True
                        break
                    offset += page_count
            bars_by_time = {}
            valid_rows = 0
            for row in rows:
                normalized = _bar(row, period)
                if normalized is None:
                    continue
                valid_rows += 1
                bar_time, bar = normalized
                if (start is None or bar_time >= start) and (end is None or bar_time <= end):
                    bars_by_time.setdefault(bar_time, bar)
            if rows and valid_rows == 0:
                raise RuntimeError("TDX 节点返回的 K 线格式无效")
            bars = [bars_by_time[bar_time] for bar_time in sorted(bars_by_time)]
            tdx_hosts.report_success(endpoint, elapsed_seconds=time.perf_counter() - started_at)
            return {
                "code": code,
                "period": period,
                "source": "tdx",
                "adjust": "none",
                "fetched_at": _now(),
                "endpoint": _endpoint_name(endpoint),
                "bars": bars,
                "count": len(bars),
                "exhausted": exhausted,
            }
        except Exception as exc:
            # 换节点时整段重取，避免分页中断后把截断数据当成完整结果。
            last_error = str(exc) or type(exc).__name__
            tdx_hosts.report_failure(endpoint, reason=last_error)

    raise TdxUnavailableError(last_error)
