from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import quote

from .auth import (
    has_saved_auth,
    launch_persistent_context,
    login,
    login_required,
    resolve_auth_paths,
    save_auth_state,
)


RESULT_URL_TEMPLATE = "https://www.iwencai.com/screener/result?w={q}&querytype=stock"

SCROLL_TABLES_SCRIPT = """
() => {
    const scrollers = document.querySelectorAll('.iwc-table-content, [class*=scroll], .m-table-body');
    for (const s of scrollers) {
        if (s.scrollWidth > s.clientWidth) {
            s.scrollLeft = s.scrollWidth;
        }
    }
}
"""

RESET_TABLE_SCROLL_SCRIPT = """
() => {
    const scrollers = document.querySelectorAll('.iwc-table-content, [class*=scroll], .m-table-body');
    for (const s of scrollers) s.scrollLeft = 0;
}
"""

SCRAPE_TABLE_SCRIPT = """
() => {
    const allTables = Array.from(document.querySelectorAll('table'));
    let tables = allTables
        .map(t => ({
            el: t,
            rows: Array.from(t.querySelectorAll('tbody tr')),
        }))
        .filter(t => t.rows.length >= 1);
    if (!tables.length) return null;

    tables.forEach(t => {
        const rect = t.el.getBoundingClientRect();
        t.x = rect.left;
    });
    tables.sort((a, b) => a.x - b.x);

    const rowCount = Math.max(...tables.map(t => t.rows.length));
    tables = tables.filter(t => t.rows.length === rowCount);

    // iWenCai often renders a duplicate fixed-left table overlaid
    // for sticky columns. De-dup: drop tables whose first data row
    // is a prefix of another table's first data row.
    const firstRowTexts = tables.map(t =>
        Array.from(t.rows[0].cells).map(c => c.innerText.trim()).join('|')
    );
    const keep = new Array(tables.length).fill(true);
    for (let i = 0; i < tables.length; i++) {
        for (let j = 0; j < tables.length; j++) {
            if (i === j || !keep[j]) continue;
            if (firstRowTexts[j].startsWith(firstRowTexts[i])
                && firstRowTexts[j] !== firstRowTexts[i]) {
                keep[i] = false;
                break;
            }
        }
    }
    tables = tables.filter((_, i) => keep[i]);

    // Build merged data rows
    const dataRows = [];
    for (let i = 0; i < rowCount; i++) {
        const merged = [];
        for (const t of tables) {
            const tr = t.rows[i];
            if (tr) merged.push(...Array.from(tr.cells));
        }
        dataRows.push(merged);
    }

    const normalize = text => text.trim().replace(/\\s+/g, ' ');
    const headerNames = li => {
        // 普通两行标题仍对应一列，只有分组表头下的每个子标题各占一列。
        const subHeaders = li.querySelectorAll('.thead-sub-box > .sub-thead');
        if (!subHeaders.length) return [normalize(li.innerText)];

        const title = li.querySelector('.thead-span')?.innerText || '';
        return Array.from(subHeaders, sub => normalize(`${title} ${sub.innerText}`));
    };
    const headerContainers = Array.from(
        document.querySelectorAll('.iwc-table-header')
    ).map(el => {
        const lis = Array.from(el.querySelectorAll('ul > li'));
        return {
            el,
            items: lis.flatMap(headerNames),
        };
    });

    // Sort header containers: smaller-width (fixed-left) first,
    // then wider (scrollable right) to match data column order
    headerContainers.sort((a, b) => {
        const wa = a.el.getBoundingClientRect().width;
        const wb = b.el.getBoundingClientRect().width;
        return wa - wb;
    });
    const allHeaders = [];
    for (const hc of headerContainers) {
        allHeaders.push(...hc.items);
    }

    const data = [];
    for (const cells of dataRows) {
        const obj = {};
        cells.forEach((c, idx) => {
            const key = allHeaders[idx] || `col${idx}`;
            obj[key] = normalize(c.innerText);
        });
        data.push(obj);
    }
    return { headers: allHeaders, rows: data };
}
"""

RESULT_STATE_SCRIPT = """
() => {
    const visible = el => el.getClientRects().length > 0
        && window.getComputedStyle(el).visibility !== 'hidden';
    const result = document.querySelector('.xuangu-view');
    const totalText = result?.querySelector('.table-count .total-count')
        ?.textContent.replace(/[,\\s]/g, '');
    const total = /^\\d+$/.test(totalText || '') ? Number(totalText) : null;
    const loading = Array.from(result?.querySelectorAll(
        '.iwc-table-wrapper-outer .table-loading, [aria-busy="true"]'
    ) || []).some(visible);
    const bodies = Array.from(result?.querySelectorAll('table tbody') || []);
    const stocks = bodies.map(body => Array.from(body.rows).map(row =>
        Array.from(row.cells).map(cell => cell.innerText.trim())
            .find(text => /^(?:[a-z]{2})?\\d{6}(?:\\.[a-z]{2,4})?$/i.test(text))
    ).filter(Boolean)).sort((a, b) => b.length - a.length)[0] || [];
    const pagination = document.querySelector('.pcwencai-pagination-wrap');
    const active = Array.from(pagination?.querySelectorAll(
        '[aria-current="page"], [aria-selected="true"], .active, .current, .selected, ' +
        '[class$="-active"], [class$="-selected"], [class$="-current"]'
    ) || []).find(el => visible(el) && /^[1-9]\\d*$/.test(el.innerText.trim()));
    return {
        total, loading, signature: stocks.slice(0, 5).join('|'),
        page: active ? Number(active.innerText.trim()) : null,
        rows: stocks.length, has_pagination: Boolean(pagination), path: location.pathname
    };
}
"""

FIRST_RESULT_READY_SCRIPT = """
() => {
    const state = (""" + RESULT_STATE_SCRIPT + """)();
    if (!state.loading && state.total > 0 && state.rows > 0) return 'ready';
    if (Array.from(document.querySelectorAll('iframe')).some(frame =>
        frame.getClientRects().length > 0 && /问财登录|login/.test(
            frame.title + ' ' + frame.getAttribute('src')
        )
    )) return 'login';
    const text = document.body?.innerText || '';
    if (/短信登录|密码登录|请输入手机号|请输入短信验证码|获取验证码/.test(text)) return 'login';
    if (!state.loading && /未选出|没有符合条件的股票/.test(text)) return 'empty';
    return false;
}
"""

NEXT_RESULT_READY_SCRIPT = """
previous => {
    const state = (""" + RESULT_STATE_SCRIPT + """)();
    return !state.loading && Boolean(state.signature) && state.signature !== previous.signature
        && (previous.page === null || state.page === previous.page + 1);
}
"""

SET_PAGE_SIZE_SCRIPT = """
pageSize => {
    const container = document.querySelector(
        '.pcwencai-pagination-wrap .drop-down-box'
    );
    if (!container) return 'missing';

    const normalize = value => (value || '').replace(/\\s+/g, '');
    const target = `显示${pageSize}条/页`;
    const trigger = container.querySelector(':scope > span') || container;
    const triggerText = normalize(trigger.innerText || trigger.textContent);
    if (triggerText.includes(target)) return 'selected';

    trigger.click();
    return 'opened';
}
"""

SELECT_PAGE_SIZE_OPTION_SCRIPT = """
pageSize => {
    const container = document.querySelector(
        '.pcwencai-pagination-wrap .drop-down-box'
    );
    if (!container) return false;
    const target = `显示${pageSize}条/页`;
    const normalize = value => (value || '').replace(/\\s+/g, '');
    const option = Array.from(container.querySelectorAll('ul > li'))
        .find(item => normalize(item.innerText || item.textContent) === target);
    if (!option) return false;
    option.click();
    return true;
}
"""

PAGE_SIZE_READY_SCRIPT = """
pageSize => {
    const result = document.querySelector('.xuangu-view');
    const totalElement = result?.querySelector('.table-count .total-count');
    if (!totalElement) return false;
    const total = Number(totalElement.textContent.replace(/[,\\s]/g, ''));
    if (!Number.isFinite(total) || total < 1) return false;
    const loading = Array.from(result.querySelectorAll(
        '.iwc-table-wrapper-outer .table-loading'
    )).some(el => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        return rect.width > 0 && rect.height > 0
            && style.display !== 'none' && style.visibility !== 'hidden';
    });
    if (loading) return false;
    const rowCount = Math.max(0, ...Array.from(result.querySelectorAll('table tbody'))
        .map(body => body.querySelectorAll('tr').length));
    if (rowCount < 1 || rowCount > pageSize) return false;

    const container = document.querySelector(
        '.pcwencai-pagination-wrap .drop-down-box'
    );
    // 一页即可展示全部结果时，问财不渲染分页控件。
    if (!container) return total <= pageSize && rowCount >= total;
    const trigger = container.querySelector(':scope > span') || container;
    const text = (trigger.innerText || trigger.textContent || '')
        .replace(/\\s+/g, '');
    return text.includes(`显示${pageSize}条/页`);
}
"""

RESULT_TOTAL_SCRIPT = """
() => {
    const element = document.querySelector('.xuangu-view .table-count .total-count');
    if (!element) return null;
    const text = element.textContent.replace(/[,\\s]/g, '');
    if (!/^\\d+$/.test(text)) return null;
    return Number(text);
}
"""

NEXT_PAGE_SCRIPT = """
previous => {
    const state = (""" + RESULT_STATE_SCRIPT + """)();
    // 只在原页仍就绪时点击，避免前一次翻页迟到后再跳一页。
    if (state.loading || !state.signature || state.signature !== previous.signature
        || state.page !== previous.page) return false;
    const normalize = value => (value || '').replace(/\\s+/g, '');
    const isVisible = el => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        return rect.width > 0
            && rect.height > 0
            && style.display !== 'none'
            && style.visibility !== 'hidden';
    };
    const isDisabled = el => {
        for (let node = el; node && node !== document.body; node = node.parentElement) {
            const cls = String(node.className || '');
            if (node.disabled
                || node.getAttribute('disabled') !== null
                || node.getAttribute('aria-disabled') === 'true'
                || /disabled|disable|pagination-disabled/i.test(cls)) {
                return true;
            }
            if (/pagination|pager/i.test(cls)) break;
        }
        return false;
    };
    const pagination = document.querySelector('.pcwencai-pagination-wrap');
    if (!pagination) return false;
    const elements = Array.from(pagination.querySelectorAll('button, a, li, span, div'));
    const candidates = elements.filter(el => {
        const text = normalize(el.innerText);
        const label = normalize(
            el.getAttribute('aria-label')
            || el.getAttribute('title')
            || el.getAttribute('data-title')
            || ''
        );
        const cls = String(el.className || '');
        return text === '下一页'
            || label.includes('下一页')
            || label.toLowerCase().includes('next')
            || /(^|[-_\\s])next($|[-_\\s])|pagination-next|pager-next|btn-next|page-next|next-page/i.test(cls);
    });

    for (const el of candidates) {
        const clickable = el.closest('button,a') || el;
        if (!isVisible(clickable) || isDisabled(clickable)) continue;
        clickable.scrollIntoView({ block: 'center', inline: 'center' });
        clickable.click();
        return true;
    }
    return false;
}
"""


def query_iwencai(
    question: str,
    *,
    headless: bool = True,
    profile_dir: Optional[str] = None,
    auth_dir: Optional[str] = None,
    login_timeout: int = 600,
    wait_ms: int = 4000,
    max_pages: Optional[int] = None,
    page_size: int = 100,
    allow_login: bool = True,
) -> Dict[str, Any]:
    """Open the iWenCai result page and scrape the stock table from the DOM.

    Returns {"rows": [...], "count": N, "headers": [...]}.
    """
    if page_size not in (50, 100):
        raise ValueError("page_size 只支持 50 或 100")

    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        raise RuntimeError("Playwright 未安装，请加 --install-playwright")

    url = RESULT_URL_TEMPLATE.format(q=quote(question))

    with sync_playwright() as p:
        auth_paths = resolve_auth_paths(
            auth_dir=auth_dir,
            profile_dir=profile_dir,
        )
        if not has_saved_auth(auth_dir, profile_dir):
            if not allow_login:
                raise RuntimeError("问财账号未登录，请先在账号管理页面登录")
            auth_paths = login(
                p,
                auth_dir=auth_dir,
                profile_dir=profile_dir,
                timeout=login_timeout,
            )

        rows_data: Optional[Dict[str, Any]] = None
        for attempt in range(2):
            ctx = launch_persistent_context(
                p.chromium,
                auth_paths,
                headless=headless,
            )
            relogin_required = False
            try:
                page_obj = ctx.pages[0] if ctx.pages else ctx.new_page()
                page_obj.goto(url, wait_until="load", timeout=30000)

                status = _wait_for_first_result(page_obj, wait_ms)
                if login_required(page_obj):
                    if attempt == 0:
                        if not allow_login:
                            raise RuntimeError("问财登录态已失效，请切换账号或重新登录")
                        relogin_required = True
                    else:
                        raise RuntimeError(
                            "问财登录态已失效，请先在账号管理页面重新登录"
                        )
                else:
                    if status == "empty":
                        return {
                            "rows": [],
                            "count": 0,
                            "headers": [],
                            "total_count": 0,
                            "complete": True,
                            "raw_text": page_obj.inner_text("body")[:500],
                        }
                    if status != "ready":
                        state = page_obj.evaluate(RESULT_STATE_SCRIPT)
                        raise RuntimeError(f"问财结果页未就绪：{state}")
                    if not _set_page_size(page_obj, page_size, wait_ms):
                        state = page_obj.evaluate(RESULT_STATE_SCRIPT)
                        raise RuntimeError(f"未能选择问财“显示{page_size}条/页”：{state}")
                    rows_data = _collect_result_pages(page_obj, wait_ms, max_pages)
                    save_auth_state(ctx, auth_paths)
            finally:
                try:
                    ctx.close()
                except Exception:
                    # 浏览器被手动关闭时，保留原始查询或登录失效错误。
                    pass

            if not relogin_required:
                break
            if not allow_login:
                raise RuntimeError("问财登录态已失效，请切换账号或重新登录")
            auth_paths = login(
                p,
                auth_dir=auth_dir,
                profile_dir=profile_dir,
                timeout=login_timeout,
            )

    if not rows_data:
        return {"rows": [], "count": 0, "headers": []}

    return {
        "rows": rows_data.get("rows", []),
        "count": len(rows_data.get("rows", [])),
        "headers": rows_data.get("headers", []),
        "pages": rows_data.get("pages", 0),
        "total_count": rows_data.get("total_count"),
        "complete": rows_data.get("complete", False),
    }


def parse_results(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    return raw.get("rows", []) if isinstance(raw, dict) else []


def _wait_for_first_result(page_obj: Any, wait_ms: int) -> Optional[str]:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    try:
        return page_obj.wait_for_function(
            FIRST_RESULT_READY_SCRIPT, timeout=max(45000, wait_ms * 3),
        ).json_value()
    except PlaywrightTimeoutError:
        return None


def _collect_result_pages(
    page_obj: Any,
    wait_ms: int,
    max_pages: Optional[int],
) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    headers: List[str] = []
    seen: Set[Tuple[Tuple[str, str], ...]] = set()
    stock_codes: Set[str] = set()
    pages = 0
    total_count = page_obj.evaluate(RESULT_TOTAL_SCRIPT)
    if not isinstance(total_count, int) or isinstance(total_count, bool) or total_count < 0:
        total_count = None
    stop_reason = "翻页未完成"

    while max_pages is None or pages < max_pages:
        _prepare_table(page_obj)
        rows_data = page_obj.evaluate(SCRAPE_TABLE_SCRIPT)
        if not rows_data:
            stop_reason = "结果表格缺失"
            break

        page_rows = rows_data.get("rows", [])
        if not headers:
            headers = rows_data.get("headers", [])
        if not page_rows:
            stop_reason = "返回空页"
            break

        previous_count = len(rows)
        _extend_unique_rows(rows, page_rows, seen)
        if len(rows) == previous_count:
            stop_reason = "返回重复页"
            break
        pages += 1
        for row in page_rows:
            for key, value in row.items():
                if str(key).startswith(("股票代码", "代码")):
                    code = "".join(char for char in str(value) if char.isdigit())
                    if len(code) == 6:
                        stock_codes.add(code)
                    break

        if max_pages is not None and pages >= max_pages:
            stop_reason = "达到请求页数上限"
            break

        state = page_obj.evaluate(RESULT_STATE_SCRIPT)
        if not _goto_next_page(page_obj, state, wait_ms):
            current = page_obj.evaluate(RESULT_STATE_SCRIPT)
            stop_reason = (
                f"下一页不可用或翻页未成功（原页码 {state['page']}，"
                f"当前页码 {current['page']}，股票行数 {current['rows']}，"
                f"加载中 {current['loading']}）"
            )
            break

    complete = total_count is not None and len(stock_codes) == total_count
    if stop_reason in ("结果表格缺失", "返回空页", "返回重复页"):
        complete = False
    if max_pages is None and not complete:
        expected = str(total_count) if total_count is not None else "未知"
        raise RuntimeError(
            f"问财数据不完整：已采集{len(stock_codes)}只 / 应采集{expected}只，"
            f"共{pages}页，{stop_reason}"
        )
    return {
        "headers": headers, "rows": rows, "pages": pages,
        "total_count": total_count, "complete": complete,
    }


def _set_page_size(page_obj: Any, page_size: int, wait_ms: int) -> bool:
    """Select the requested result-page size when the web page exposes it."""
    if page_size not in (50, 100):
        raise ValueError("page_size 只支持 50 或 100")
    deadline = time.monotonic() + max(1.0, wait_ms * 2 / 1000)
    while time.monotonic() < deadline:
        try:
            state = page_obj.evaluate(SET_PAGE_SIZE_SCRIPT, page_size)
            if state == "missing" and page_obj.evaluate(PAGE_SIZE_READY_SCRIPT, page_size):
                return True
        except Exception:
            return False
        if state != "missing":
            break
        page_obj.wait_for_timeout(100)
    else:
        return False
    if state not in ("selected", "opened"):
        return False

    if state == "opened":
        deadline = time.monotonic() + max(1.0, wait_ms * 2 / 1000)
        while time.monotonic() < deadline:
            try:
                if page_obj.evaluate(SELECT_PAGE_SIZE_OPTION_SCRIPT, page_size):
                    break
            except Exception:
                return False
            page_obj.wait_for_timeout(100)
        else:
            return False

    try:
        page_obj.wait_for_function(
            PAGE_SIZE_READY_SCRIPT,
            arg=page_size,
            timeout=max(20000, wait_ms * 2),
        )
    except Exception:
        return False
    return True


def _prepare_table(page_obj: Any) -> None:
    # Horizontal scrolling triggers lazy-rendered header columns.
    try:
        page_obj.evaluate(SCROLL_TABLES_SCRIPT)
        page_obj.wait_for_timeout(1500)
        page_obj.evaluate(RESET_TABLE_SCROLL_SCRIPT)
        page_obj.wait_for_timeout(500)
    except Exception:
        pass


def _goto_next_page(page_obj: Any, previous: Dict[str, Any], wait_ms: int) -> bool:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    for attempt in range(2):
        if not page_obj.evaluate(NEXT_PAGE_SCRIPT, previous):
            return bool(page_obj.evaluate(NEXT_RESULT_READY_SCRIPT, previous))
        try:
            page_obj.wait_for_function(
                NEXT_RESULT_READY_SCRIPT, arg=previous, timeout=max(5000, wait_ms * 2),
            )
            return True
        except PlaywrightTimeoutError:
            pass

        # 缺少页码或原页仍在加载时，只允许等待，不再点下一页。
        state = page_obj.evaluate(RESULT_STATE_SCRIPT)
        if (
            attempt or previous["page"] is None or state["loading"]
            or state["page"] != previous["page"] or state["signature"] != previous["signature"]
        ):
            return bool(page_obj.evaluate(NEXT_RESULT_READY_SCRIPT, previous))
    return False


def _extend_unique_rows(
    rows: List[Dict[str, Any]],
    page_rows: List[Dict[str, Any]],
    seen: Set[Tuple[Tuple[str, str], ...]],
) -> None:
    for row in page_rows:
        signature = tuple((str(key), str(value)) for key, value in sorted(row.items()))
        if signature in seen:
            continue
        seen.add(signature)
        rows.append(row)
