import asyncio
import tempfile
import unittest
from datetime import datetime
from importlib.metadata import PackagePath
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from iwencai_cli import server, tdx, tdx_routes


class TdxApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        with tdx_routes._maintenance_state_lock:
            self.original_state = dict(tdx_routes._maintenance_state)
            tdx_routes._maintenance_state.update(running=None, last_error=None)

    def tearDown(self):
        self.client.close()
        with tdx_routes._maintenance_state_lock:
            tdx_routes._maintenance_state.update(self.original_state)

    def test_quotes_work_without_accounts_and_do_not_use_browser_or_cache(self):
        store = Mock()
        results = [
            {"quotes": {"000001": {"price": 10}}, "missing_codes": [], "errors": []},
            {"quotes": {"000001": {"price": 11}}, "missing_codes": [], "errors": []},
        ]
        server._browser_lock.acquire()
        try:
            with patch.object(server, "_account_store", store), patch.object(tdx, "get_quotes", side_effect=results) as read:
                first = self.client.post("/api/tdx/quotes", json={"codes": [" 000001 ", "000001"]})
                second = self.client.post("/api/tdx/quotes", json={"codes": ["000001"]})
        finally:
            server._browser_lock.release()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.json()["quotes"]["000001"]["price"], 11)
        self.assertIn("no-store", first.headers["Cache-Control"])
        self.assertEqual(read.call_args_list[0].args, (["000001"],))
        self.assertEqual(read.call_count, 2)
        self.assertFalse(store.mock_calls)

    def test_quote_validation_rejects_unsupported_codes_and_array_sizes(self):
        payloads = [
            {"codes": []}, {"codes": ["000001"] * 51}, {"codes": [1]},
            {"codes": ["510300"]}, {"codes": ["600519.SH"]}, {"codes": ["920001"]},
        ]
        with patch.object(tdx, "get_quotes") as read:
            for payload in payloads:
                with self.subTest(payload=payload):
                    response = self.client.post("/api/tdx/quotes", json=payload)
                    self.assertEqual(response.status_code, 422)
            read.assert_not_called()

    def test_missing_quotes_are_exposed_to_caller(self):
        partial = {"quotes": {}, "missing_codes": ["000001"], "errors": [{"message": "未返回有效现价"}]}
        with patch.object(tdx, "get_quotes", return_value=partial):
            response = self.client.post("/api/tdx/quotes", json={"codes": ["000001"]})
        self.assertTrue(response.json()["success"])
        self.assertEqual(response.json()["missing_codes"], ["000001"])

    def test_unavailable_nodes_return_retryable_service_error(self):
        with patch.object(tdx, "get_quotes", side_effect=tdx.TdxUnavailableError("没有可用节点")):
            response = self.client.post("/api/tdx/quotes", json={"codes": ["000001"]})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["Retry-After"], "5")
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_kline_forwards_period_window_and_count(self):
        with patch.object(tdx, "get_kline", return_value={"bars": [], "count": 0}) as read:
            response = self.client.get("/api/tdx/kline", params={
                "code": "600519", "period": "5m", "count": 801,
                "start_time": "2026-12-01", "end_time": "2026-12-22",
            })
        self.assertEqual(response.status_code, 200)
        read.assert_called_once_with(
            "600519", period="5m", count=801, start_time="2026-12-01", end_time="2026-12-22",
        )
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_kline_parameter_errors_do_not_contact_nodes(self):
        invalid = [
            {"period": "15m"}, {"count": 0}, {"count": 10001}, {"code": "bad"},
            {"start_time": "not-a-date"}, {"start_time": "2026-12-22", "end_time": "2026-12-01"},
        ]
        with patch.object(tdx.tdx_hosts, "acquire_endpoint") as acquire:
            for params in invalid:
                with self.subTest(params=params):
                    response = self.client.get("/api/tdx/kline", params={"code": "000001", **params})
                    self.assertEqual(response.status_code, 422)
            acquire.assert_not_called()

    def test_tdx_concurrency_limit_does_not_queue_requests(self):
        for _ in range(4):
            self.assertTrue(tdx_routes._data_slots.acquire(blocking=False))
        try:
            with patch.object(tdx, "get_quotes") as read:
                response = self.client.post("/api/tdx/quotes", json={"codes": ["000001"]})
                read.assert_not_called()
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.headers["Retry-After"], "2")
            self.assertEqual(self.client.get("/api/health").status_code, 200)
        finally:
            for _ in range(4):
                tdx_routes._data_slots.release()

    def test_status_is_read_only_and_exposes_maintenance_state(self):
        with patch.object(tdx_routes.tdx_hosts, "status", return_value={"endpoints": []}), patch.object(tdx_routes.tdx_hosts, "refresh_remote_tdx_hosts") as refresh, patch.object(tdx_routes.tdx_hosts, "preflight_tdx_hosts") as probe:
            response = self.client.get("/api/tdx/status")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["maintenance"]["running"])
        refresh.assert_not_called()
        probe.assert_not_called()

    def test_maintenance_business_failure_is_visible_and_recovery_clears_error(self):
        with patch.object(tdx_routes.tdx_hosts, "preflight_tdx_hosts", side_effect=[
            {"status": "failed", "live_count": 0}, {"status": "ok", "live_count": 2},
        ]):
            failed = self.client.post("/api/tdx/hosts/preflight")
            self.assertEqual(failed.status_code, 200)
            self.assertIsNotNone(tdx_routes._maintenance_state["last_error"])
            recovered = self.client.post("/api/tdx/hosts/preflight")
            self.assertEqual(recovered.status_code, 200)
            self.assertIsNone(tdx_routes._maintenance_state["last_error"])

    def test_maintenance_busy_and_cleanup_window_both_return_429(self):
        tdx_routes._maintenance_lock.acquire()
        try:
            self.assertEqual(self.client.post("/api/tdx/hosts/refresh").status_code, 429)
        finally:
            tdx_routes._maintenance_lock.release()
        with patch.object(tdx_routes.tdx_hosts, "preflight_tdx_hosts", return_value={"status": "busy"}):
            response = self.client.post("/api/tdx/hosts/preflight")
            self.assertEqual(response.status_code, 429)
        self.assertIsNone(tdx_routes._maintenance_state["running"])

    def test_maintenance_exception_releases_lock_and_reports_error(self):
        with patch.object(tdx_routes.tdx_hosts, "refresh_remote_tdx_hosts", side_effect=OSError("test failure")):
            with self.assertLogs("iwencai_cli.tdx_routes", level="ERROR"):
                response = self.client.post("/api/tdx/hosts/refresh")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(tdx_routes._maintenance_state["last_error"], "test failure")
        self.assertTrue(tdx_routes._maintenance_lock.acquire(blocking=False))
        tdx_routes._maintenance_lock.release()

    def test_new_docs_are_listed_and_served(self):
        index = self.client.get("/api/docs").json()
        self.assertIn("tdx-api", [doc["name"] for doc in index["docs"]])
        raw = self.client.get("/api/docs/tdx-api.md")
        wrapped = self.client.get("/api/docs/tdx-api").json()
        self.assertEqual(raw.status_code, 200)
        self.assertIn("text/plain", raw.headers["Content-Type"])
        self.assertEqual(wrapped["content"], raw.text)
        self.assertIn("/api/tdx/quotes", raw.text)

    def test_installed_documentation_is_located_from_package_record(self):
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory) / "tdx-api.md"
            document.write_text("TDX 接入说明", encoding="utf-8")
            installed = Mock()
            installed.files = [PackagePath("../../../share/iwencai-py/docs/tdx-api.md")]
            installed.locate_file.return_value = document
            with patch.dict(server._DOCS, {"tdx-api": Path(directory) / "missing" / "tdx-api.md"}), patch.object(server, "distribution", return_value=installed):
                response = self.client.get("/api/docs/tdx-api.md")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.text, "TDX 接入说明")


class TdxMaintenanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_lifespan_starts_background_work_and_stops_it(self):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def maintain(stop):
            started.set()
            await stop.wait()
            stopped.set()

        with patch.object(server, "_prepare_startup"), patch.object(server, "maintain_tdx_hosts", side_effect=maintain):
            async with server.lifespan(server.app):
                await asyncio.wait_for(started.wait(), timeout=1)
                self.assertFalse(stopped.is_set())
        self.assertTrue(stopped.is_set())

    async def test_startup_refresh_is_followed_by_preflight_and_stop_interrupts_wait(self):
        stop = asyncio.Event()
        operations = []

        async def run(_function, operation):
            operations.append(operation)
            if operation == "preflight":
                asyncio.get_running_loop().call_soon(stop.set)

        with patch.object(tdx_routes.asyncio, "to_thread", side_effect=run):
            await asyncio.wait_for(tdx_routes.maintain_tdx_hosts(stop), timeout=1)
        self.assertEqual(operations, ["refresh", "preflight"])

    async def test_schedule_uses_china_time_and_skips_weekends(self):
        now = datetime(2026, 12, 25, 16, 0, tzinfo=tdx_routes.SHANGHAI)
        first, operation = tdx_routes._scheduled_jobs(now)[0]
        self.assertEqual(first, datetime(2026, 12, 28, 9, 10, tzinfo=tdx_routes.SHANGHAI))
        self.assertEqual(operation, "refresh")
        morning = datetime(2026, 12, 22, 9, 10, tzinfo=tdx_routes.SHANGHAI)
        self.assertEqual(tdx_routes._scheduled_jobs(morning)[0][1], "preflight")


if __name__ == "__main__":
    unittest.main()
