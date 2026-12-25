import unittest

from iwencai_cli.query import (
    PAGE_SIZE_READY_SCRIPT,
    SCRAPE_TABLE_SCRIPT,
    SELECT_PAGE_SIZE_OPTION_SCRIPT,
    SET_PAGE_SIZE_SCRIPT,
    NEXT_PAGE_SCRIPT,
    RESULT_TOTAL_SCRIPT,
    RESULT_STATE_SCRIPT,
    NEXT_RESULT_READY_SCRIPT,
    _goto_next_page,
    _wait_for_first_result,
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


class _FirstResultPageStub:
    def __init__(self) -> None:
        self.timeout = None

    def wait_for_function(self, script, *, timeout=None):
        self.timeout = timeout
        return type("Result", (), {"json_value": lambda self: "ready"})()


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


class _ResultPagesStub(_PageStub):
    def __init__(self, pages, total):
        super().__init__()
        self.pages = pages
        self.total = total
        self.index = 0

    def evaluate(self, script, arg=None):
        if script == RESULT_TOTAL_SCRIPT:
            return self.total
        if script == SCRAPE_TABLE_SCRIPT:
            return {"headers": ["股票代码"], "rows": self.pages[self.index]}
        if script == RESULT_STATE_SCRIPT:
            return {
                "page": self.index + 1, "signature": str(self.index), "loading": False,
                "rows": len(self.pages[self.index]),
            }
        if script == NEXT_RESULT_READY_SCRIPT:
            return self.index + 1 == arg["page"] + 1
        if script == NEXT_PAGE_SCRIPT:
            self.next_script_calls += 1
            if self.index + 1 >= len(self.pages):
                return False
            self.index += 1
            return True
        return super().evaluate(script, arg)

    def wait_for_function(self, script, *, arg=None, timeout=None):
        pass


class _StalledPage(_PageStub):
    def __init__(self, state_after_first_click):
        super().__init__()
        self.previous = {"page": 3, "signature": "600000", "loading": False}
        self.state_after_first_click = {**self.previous, **state_after_first_click}

    def evaluate(self, script, arg=None):
        if script == NEXT_PAGE_SCRIPT:
            self.next_script_calls += 1
            return True
        if script == RESULT_STATE_SCRIPT:
            return self.state_after_first_click
        if script == NEXT_RESULT_READY_SCRIPT:
            return False
        return super().evaluate(script, arg)

    def wait_for_function(self, script, *, arg=None, timeout=None):
        from playwright.sync_api import TimeoutError

        if self.next_script_calls == 1:
            raise TimeoutError("模拟第一次下一页点击没有完成")


class PaginationTests(unittest.TestCase):
    def test_first_result_wait_allows_slow_screener_load(self) -> None:
        page = _FirstResultPageStub()

        self.assertEqual(_wait_for_first_result(page, 0), "ready")
        self.assertEqual(page.timeout, 45000)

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

    def test_full_collection_verifies_all_unique_stocks(self) -> None:
        page = _ResultPagesStub([
            [{"股票代码": "600000"}, {"股票代码": "600001"}],
            [{"股票代码": "600002"}],
        ], total=3)

        result = _collect_result_pages(page, wait_ms=100, max_pages=None)

        self.assertEqual(result["total_count"], 3)
        self.assertTrue(result["complete"])
        self.assertEqual(result["pages"], 2)

    def test_full_collection_rejects_premature_last_page(self) -> None:
        page = _ResultPagesStub([[{"股票代码": "600000"}]], total=3)

        with self.assertRaisesRegex(RuntimeError, "已采集1只 / 应采集3只.*共1页"):
            _collect_result_pages(page, wait_ms=100, max_pages=None)

    def test_full_collection_rejects_duplicate_and_empty_pages(self) -> None:
        first = [{"股票代码": "600000"}]
        for last in (first, []):
            with self.subTest(last=last):
                page = _ResultPagesStub([first, last], total=2)

                with self.assertRaisesRegex(RuntimeError, "问财数据不完整"):
                    _collect_result_pages(page, wait_ms=100, max_pages=None)

    def test_full_collection_rejects_unknown_total(self) -> None:
        page = _ResultPagesStub([[{"股票代码": "600000"}]], total=None)

        with self.assertRaisesRegex(RuntimeError, "应采集未知只"):
            _collect_result_pages(page, wait_ms=100, max_pages=None)

    def test_retries_one_click_when_page_is_unchanged(self) -> None:
        page = _StalledPage({})

        self.assertTrue(_goto_next_page(page, page.previous, 0))
        self.assertEqual(page.next_script_calls, 2)

    def test_does_not_click_again_when_loading_or_page_number_changed(self) -> None:
        for changed in ({"loading": True}, {"page": 4}, {"page": None}):
            with self.subTest(changed=changed):
                page = _StalledPage(changed)

                self.assertFalse(_goto_next_page(page, page.previous, 0))
                self.assertEqual(page.next_script_calls, 1)

    def test_requested_page_limit_can_return_partial_result(self) -> None:
        page = _ResultPagesStub([[{"股票代码": "600000"}]], total=3)

        result = _collect_result_pages(page, wait_ms=100, max_pages=1)

        self.assertFalse(result["complete"])
        self.assertEqual(result["total_count"], 3)
        self.assertEqual(page.next_script_calls, 0)

    def test_history_rows_are_counted_by_stock(self) -> None:
        page = _ResultPagesStub([
            [{"股票代码": "600000", "日期": "2026-12-10"},
             {"股票代码": "600000", "日期": "2026-12-11"}],
        ], total=1)

        result = _collect_result_pages(page, wait_ms=100, max_pages=None)

        self.assertTrue(result["complete"])
        self.assertEqual(len(result["rows"]), 2)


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

    def test_grouped_headers_pair_each_date_with_its_indicator(self) -> None:
        self.page.set_content("""
            <div class="iwc-table-header table-right-thead" style="width: 800px"><ul>
              <li><div class="cell-box doubleLine">
                <span class="thead-span">概念龙头</span>
                <span class="thead-span">2026.12.25</span>
              </div></li>
              <li><div class="cell-box">
                <span class="thead-span">竞价匹配金额(元)</span>
                <div class="thead-sub-box">
                  <i class="sub-thead"><div>2026.12.25</div><i class="thead-order"></i></i>
                  <i class="sub-thead"><div>2026.12.24</div></i>
                </div>
              </div></li>
              <li><div class="cell-box">
                <span class="thead-span">竞价异动说明</span>
                <div class="thead-sub-box">
                  <i class="sub-thead"><div>2026.12.25</div></i>
                  <i class="sub-thead"><div>2026.12.24</div></i>
                </div>
              </div></li>
              <li>最新价</li>
            </ul></div>
            <div class="iwc-table-header" style="width: 100px"><ul><li>股票代码</li></ul></div>
            <table><tbody><tr>
              <td>000837</td><td>工业母机</td><td>1.31亿</td><td>380.24万</td>
              <td>大幅高开9.98%</td><td>--</td><td>13.29</td>
            </tr></tbody></table>
            <table><tbody><tr><td>000837</td></tr></tbody></table>
        """)

        result = self.page.evaluate(SCRAPE_TABLE_SCRIPT)

        self.assertEqual(result["headers"], [
            "股票代码", "概念龙头 2026.12.25",
            "竞价匹配金额(元) 2026.12.25", "竞价匹配金额(元) 2026.12.24",
            "竞价异动说明 2026.12.25", "竞价异动说明 2026.12.24", "最新价",
        ])
        self.assertEqual(list(result["rows"][0]), result["headers"])
        self.assertEqual(list(result["rows"][0].values()), [
            "000837", "工业母机", "1.31亿", "380.24万", "大幅高开9.98%", "--", "13.29",
        ])

    def test_waits_for_actual_result_instead_of_accepting_empty_table(self) -> None:
        self.page.set_content("""
            <div class="xuangu-view">
              <div class="table-count"><span class="total-count">1</span></div>
              <table><tbody></tbody></table>
            </div>
            <script>
              setTimeout(() => {
                document.querySelector('tbody').innerHTML = '<tr><td>600000.SH</td></tr>';
              }, 200);
            </script>
        """)

        self.assertEqual(_wait_for_first_result(self.page, 0), "ready")
        self.assertEqual(self.page.locator('tbody tr').count(), 1)

    def test_explicit_no_result_does_not_require_pagination(self) -> None:
        self.page.set_content('<main>抱歉，未选出符合条件的股票</main>')

        self.assertEqual(_wait_for_first_result(self.page, 0), "empty")

    def test_page_identity_ignores_quote_changes_and_waits_for_stock_rows(self) -> None:
        self.page.set_content("""
            <div class="xuangu-view">
              <div class="table-count"><span class="total-count">2</span></div>
              <table><tbody><tr><td>600000.SH</td><td>12.00</td></tr></tbody></table>
              <div class="pcwencai-pagination-wrap">
                <span aria-current="page">1</span><button>下一页</button>
              </div>
            </div>
            <script>
              document.querySelector('button').onclick = () => {
                document.querySelector('[aria-current]').textContent = '2';
                document.querySelector('td:last-child').textContent = '12.01';
                setTimeout(() => {
                    document.querySelector('td:first-child').textContent = '600001.SH';
                }, 200);
              };
            </script>
        """)

        previous = self.page.evaluate(RESULT_STATE_SCRIPT)
        self.assertTrue(_goto_next_page(self.page, previous, 0))
        self.assertEqual(self.page.locator('td:first-child').inner_text(), "600001.SH")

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
