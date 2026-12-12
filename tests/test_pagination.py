import unittest

from iwencai_cli.query import (
    PAGE_SIZE_READY_SCRIPT,
    SCRAPE_TABLE_SCRIPT,
    SELECT_PAGE_SIZE_OPTION_SCRIPT,
    SET_PAGE_SIZE_SCRIPT,
    NEXT_PAGE_SCRIPT,
    _collect_result_pages,
    _set_page_size,
)


class _PageStub:
    def __init__(self) -> None:
        self.waits = []
        self.next_script_calls = 0

    def evaluate(self, script, arg=None):
        if script == SET_PAGE_SIZE_SCRIPT:
            return "opened"
        if script == SELECT_PAGE_SIZE_OPTION_SCRIPT:
            return True
        if script == PAGE_SIZE_READY_SCRIPT:
            return True
        if script == SCRAPE_TABLE_SCRIPT:
            return {"headers": ["股票代码"], "rows": [{"股票代码": "600000"}]}
        if script == NEXT_PAGE_SCRIPT:
            self.next_script_calls += 1
        return "signature"

    def wait_for_timeout(self, milliseconds: int) -> None:
        self.waits.append(milliseconds)

    def wait_for_function(self, script, *, arg=None, timeout=None) -> None:
        if script != PAGE_SIZE_READY_SCRIPT or arg != 100:
            raise AssertionError("Expected result readiness check for 100 rows")
        self.waits.append(timeout)


class _DelayedPaginationPage(_PageStub):
    def __init__(self) -> None:
        super().__init__()
        self.pagination_checks = 0

    def evaluate(self, script, arg=None):
        if script == SET_PAGE_SIZE_SCRIPT:
            self.pagination_checks += 1
            if self.pagination_checks == 1:
                return "missing"
        if script == PAGE_SIZE_READY_SCRIPT and self.pagination_checks == 1:
            return False
        return super().evaluate(script, arg)


class PaginationTests(unittest.TestCase):
    def test_page_size_selection_requires_option_and_confirms_value(self) -> None:
        page = _PageStub()

        self.assertTrue(_set_page_size(page, 100, 100))
        self.assertTrue(any(value >= 1000 for value in page.waits))

        with self.assertRaises(ValueError):
            _set_page_size(page, 75, 100)

    def test_page_size_selection_waits_for_late_pagination_control(self) -> None:
        page = _DelayedPaginationPage()

        self.assertTrue(_set_page_size(page, 100, 100))
        self.assertEqual(page.pagination_checks, 2)
        self.assertIn(100, page.waits)

    def test_max_pages_does_not_click_next_after_last_requested_page(self) -> None:
        page = _PageStub()

        result = _collect_result_pages(page, wait_ms=100, max_pages=1)

        self.assertEqual(result["pages"], 1)
        self.assertEqual(result["rows"], [{"股票代码": "600000"}])
        self.assertEqual(page.next_script_calls, 0)


class PaginationDomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from playwright.sync_api import sync_playwright

        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(channel="chrome", headless=True)
        except Exception:
            try:
                cls.browser = cls.playwright.chromium.launch(headless=True)
            except Exception as exc:
                cls.playwright.stop()
                raise unittest.SkipTest(f"Browser unavailable: {exc}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self) -> None:
        self.page = self.browser.new_page()

    def tearDown(self) -> None:
        self.page.close()

    def _render(self, total: int, rows: int, menu: bool = True) -> None:
        self.page.set_content('''
            <div class="xuangu-view">
              <div class="table-count"><span class="total-count"></span></div>
              <div class="iwc-table-wrapper-outer">
                <div class="table-loading" style="display:none">Loading</div>
                <table><tbody></tbody></table>
              </div>
              <div class="pcwencai-pagination-wrap"><div class="drop-down-box">
                <span>显示50条/页</span><ul hidden><li>显示100条/页</li></ul>
              </div></div>
            </div>
        ''')
        self.page.evaluate('''({total, rows, menu}) => {
            const root = document.querySelector('.xuangu-view');
            root.querySelector('.total-count').textContent = total;
            root.querySelector('tbody').innerHTML = '<tr><td>stock</td></tr>'.repeat(rows);
            const box = root.querySelector('.drop-down-box');
            if (!menu) { box.remove(); return; }
            box.querySelector('span').onclick = () => { box.querySelector('ul').hidden = false; };
            box.querySelector('li').onclick = () => {
                box.querySelector('span').textContent = '显示100条/页';
                root.querySelector('.table-loading').style.display = 'block';
                setTimeout(() => {
                    root.querySelector('tbody').innerHTML = '<tr><td>stock</td></tr>'
                        .repeat(Math.min(total, 100));
                    root.querySelector('.table-loading').style.display = 'none';
                    if (total <= 100) box.remove();
                }, 200);
            };
        }''', {"total": total, "rows": rows, "menu": menu})

    def test_waits_for_rows_after_page_size_label_changes(self) -> None:
        self._render(total=200, rows=50)

        self.assertTrue(_set_page_size(self.page, 100, 0))
        self.assertEqual(self.page.locator('tbody tr').count(), 100)

    def test_accepts_menu_disappearing_when_one_page_holds_all_rows(self) -> None:
        self._render(total=80, rows=50)

        self.assertTrue(_set_page_size(self.page, 100, 0))
        self.assertEqual(self.page.locator('tbody tr').count(), 80)

    def test_accepts_small_result_without_pagination(self) -> None:
        self._render(total=50, rows=50, menu=False)

        self.assertTrue(_set_page_size(self.page, 100, 0))

    def test_rejects_incomplete_result_without_pagination(self) -> None:
        self._render(total=80, rows=50, menu=False)

        self.assertFalse(self.page.evaluate(PAGE_SIZE_READY_SCRIPT, 100))

    def test_accepts_multiple_history_rows_for_each_stock(self) -> None:
        self._render(total=40, rows=80, menu=False)

        self.assertTrue(self.page.evaluate(PAGE_SIZE_READY_SCRIPT, 100))


if __name__ == "__main__":
    unittest.main()
