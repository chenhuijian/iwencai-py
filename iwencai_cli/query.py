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

    // Headers live in .iwc-table-header > ul > li.
    // Multiple header containers overlap; pair each by matching
    // column count with the data tables.
    const headerContainers = Array.from(
        document.querySelectorAll('.iwc-table-header')
    ).map(el => {
        const lis = Array.from(el.querySelectorAll('ul > li'));
        return {
            el,
            items: lis.map(li => li.innerText.trim().replace(/\\s+/g, ' ')),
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
            obj[key] = c.innerText.trim().replace(/\\s+/g, ' ');
        });
        data.push(obj);
    }
    return { headers: allHeaders, rows: data };
}
"""

RESULT_SIGNATURE_SCRIPT = """
() => {
    const rows = Array.from(document.querySelectorAll('table tbody tr'))
        .map(row => Array.from(row.cells).map(c => c.innerText.trim()).join('|'))
        .filter(Boolean);
    return rows.slice(0, 5).join('||');
}
"""

RESULT_SIGNATURE_CHANGED_SCRIPT = """
previous => {
    const rows = Array.from(document.querySelectorAll('table tbody tr'))
        .map(row => Array.from(row.cells).map(c => c.innerText.trim()).join('|'))
        .filter(Boolean);
    const signature = rows.slice(0, 5).join('||');
    return Boolean(signature) && signature !== previous;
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

NEXT_PAGE_SCRIPT = """
() => {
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
    const elements = Array.from(document.querySelectorAll('button, a, li, span, div'));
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

                # Wait for either the results table or a "no results" message
                try:
                    page_obj.wait_for_selector(
                        "table, text=未选出, text=抱歉",
                        timeout=20000,
                    )
                except Exception:
                    pass
                page_obj.wait_for_timeout(wait_ms)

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
                    # Detect "no results"
                    body_text = page_obj.inner_text("body")
                    if "未选出" in body_text or "抱歉，未选出" in body_text:
                        return {
                            "rows": [],
                            "count": 0,
                            "headers": [],
                            "raw_text": body_text[:500],
                        }

                    if not _set_page_size(page_obj, page_size, wait_ms):
                        raise RuntimeError(
                            f"未能选择问财“显示{page_size}条/页”"
                        )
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
    }


def parse_results(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    return raw.get("rows", []) if isinstance(raw, dict) else []


def _collect_result_pages(
    page_obj: Any,
    wait_ms: int,
    max_pages: Optional[int],
) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    headers: List[str] = []
    seen: Set[Tuple[Tuple[str, str], ...]] = set()
    pages = 0

    while max_pages is None or pages < max_pages:
        _prepare_table(page_obj)
        rows_data = page_obj.evaluate(SCRAPE_TABLE_SCRIPT)
        if not rows_data:
            break

        page_rows = rows_data.get("rows", [])
        if not headers:
            headers = rows_data.get("headers", [])
        _extend_unique_rows(rows, page_rows, seen)
        pages += 1

        if not page_rows:
            break

        if max_pages is not None and pages >= max_pages:
            break

        signature = page_obj.evaluate(RESULT_SIGNATURE_SCRIPT)
        if not _goto_next_page(page_obj, signature, wait_ms):
            break

    return {"headers": headers, "rows": rows, "pages": pages}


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


def _goto_next_page(page_obj: Any, signature: str, wait_ms: int) -> bool:
    try:
        clicked = page_obj.evaluate(NEXT_PAGE_SCRIPT)
    except Exception:
        return False

    if not clicked:
        return False

    try:
        page_obj.wait_for_function(
            RESULT_SIGNATURE_CHANGED_SCRIPT,
            arg=signature,
            timeout=max(5000, wait_ms * 2),
        )
        return True
    except Exception:
        page_obj.wait_for_timeout(min(max(wait_ms, 1000), 3000))
        return page_obj.evaluate(RESULT_SIGNATURE_SCRIPT) != signature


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
