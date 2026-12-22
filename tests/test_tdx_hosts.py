import json
import os
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from iwencai_cli import tdx_hosts


class TdxHostTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="iwencai-tdx-")
        self.addCleanup(self.temporary.cleanup)
        self.snapshot = Path(self.temporary.name) / "tdx" / "hosts.json"
        environment = {"TDX_HOST_SNAPSHOT_PATH": str(self.snapshot), "TDX_REMOTE_SOURCE_URLS": ""}
        self.environ = patch.dict(os.environ, environment, clear=True)
        self.environ.start()
        self.addCleanup(self.environ.stop)
        for name, value in (("_states", {}), ("_active_endpoint", None),
                            ("_last_refresh", None), ("_last_preflight", None),
                            ("_refresh_lock", threading.Lock()), ("_preflight_lock", threading.Lock())):
            replacement = patch.object(tdx_hosts, name, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        builtin = patch.object(tdx_hosts, "_builtin_endpoints", return_value=[])
        self.builtin = builtin.start()
        self.addCleanup(builtin.stop)

    def _save_snapshot(self, endpoints) -> None:
        self.snapshot.parent.mkdir(parents=True, exist_ok=True)
        self.snapshot.write_text(json.dumps({"endpoints": endpoints}), encoding="utf-8")

    def test_candidates_follow_configuration_snapshot_builtin_priority_and_ports(self) -> None:
        os.environ.update(TDX_HOST="1.1.1.1", TDX_PORT="80",
                          TDX_HOSTS="2.2.2.2:7709;1.1.1.1:80,1.1.1.1:7709")
        self._save_snapshot([{"host": "2.2.2.2", "port": 7709}, {"host": "3.3.3.3", "port": 80}])
        self.builtin.return_value = [tdx_hosts.TDXEndpoint("4.4.4.4")]

        endpoints = []
        while True:
            endpoint = tdx_hosts.acquire_endpoint(exclude=endpoints)
            if endpoint is None:
                break
            endpoints.append(endpoint)

        self.assertEqual([str(endpoint) for endpoint in endpoints], [
            "1.1.1.1:80", "2.2.2.2:7709", "1.1.1.1:7709", "3.3.3.3:80", "4.4.4.4:7709",
        ])

    def test_empty_candidates_are_discovered_again_when_snapshot_appears(self) -> None:
        self.assertIsNone(tdx_hosts.acquire_endpoint())
        self._save_snapshot([{"host": "1.1.1.1", "port": 7709}])
        self.assertEqual(tdx_hosts.acquire_endpoint(), tdx_hosts.TDXEndpoint("1.1.1.1"))

    def test_failure_cools_node_and_healthy_node_is_reused(self) -> None:
        os.environ["TDX_HOSTS"] = "1.1.1.1,2.2.2.2"
        first = tdx_hosts.TDXEndpoint("1.1.1.1")
        second = tdx_hosts.TDXEndpoint("2.2.2.2")
        with patch.object(tdx_hosts.time, "monotonic", return_value=100):
            tdx_hosts.report_failure(first, "empty quotes")
            self.assertEqual(tdx_hosts.acquire_endpoint(), second)
            tdx_hosts.report_success(second, 0.5)
        with patch.object(tdx_hosts.time, "monotonic", return_value=701):
            self.assertEqual(tdx_hosts.acquire_endpoint(), second)
            self.assertEqual(tdx_hosts.acquire_endpoint(exclude=[second]), first)
        state = tdx_hosts.status()
        self.assertEqual(state["active_endpoint"], "2.2.2.2:7709")
        self.assertEqual(state["endpoints"][0]["failure_count"], 1)
        self.assertEqual(state["endpoints"][0]["last_failure_reason"], "empty quotes")
        self.assertTrue(state["endpoints"][1]["verified"])
        self.assertEqual(state["endpoints"][1]["average_response_seconds"], 0.5)

    def test_report_success_is_thread_safe(self) -> None:
        os.environ["TDX_HOST"] = "1.1.1.1"
        endpoint = tdx_hosts.TDXEndpoint("1.1.1.1")
        threads = [threading.Thread(target=lambda: [tdx_hosts.report_success(endpoint, 1) for _ in range(30)])
                   for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(tdx_hosts.status()["endpoints"][0]["success_count"], 180)

    def test_invalid_environment_values_fall_back_to_defaults(self) -> None:
        os.environ.update(TDX_HOST="1.1.1.1", TDX_PORT="bad", TDX_MAX_REQUEST_ATTEMPTS="nan")
        self.assertEqual(tdx_hosts.acquire_endpoint().port, 7709)
        self.assertEqual(tdx_hosts.request_max_attempts(), 5)
        os.environ["TDX_MAX_REQUEST_ATTEMPTS"] = "2"
        self.assertEqual(tdx_hosts.request_max_attempts(), 2)
        os.environ["TDX_MAX_REQUEST_ATTEMPTS"] = "0"
        self.assertEqual(tdx_hosts.request_max_attempts(), 1)

    def test_snapshot_location_uses_data_directory_before_appdata(self) -> None:
        os.environ.pop("TDX_HOST_SNAPSHOT_PATH")
        os.environ["APPDATA"] = str(Path(self.temporary.name) / "roaming")
        self.assertEqual(Path(tdx_hosts.status()["snapshot_path"]),
                         Path(os.environ["APPDATA"]) / "iwencai-py" / "tdx" / "hosts.json")
        os.environ["IWENCAI_DATA_DIR"] = self.temporary.name
        self.assertEqual(Path(tdx_hosts.status()["snapshot_path"]), self.snapshot)

    def test_remote_shapes_support_different_ports_and_validate_addresses(self) -> None:
        payload = {"hosts": ["1.1.1.1:7709", {"ip": "1.1.1.1", "port": 80},
                             {"address": "2.2.2.2:7709"}, "not-an-ip:7709", "3.3.3.3:0"]}
        self.assertEqual([str(endpoint) for endpoint in tdx_hosts._payload_endpoints(payload)],
                         ["1.1.1.1:7709", "1.1.1.1:80", "2.2.2.2:7709"])
        with patch.object(tdx_hosts, "urlopen") as request:
            with self.assertRaises(ValueError):
                tdx_hosts._fetch_remote_source("http://example.test/hosts.json")
        request.assert_not_called()

    def test_refresh_writes_utf8_snapshot_and_failed_refresh_preserves_it(self) -> None:
        os.environ["TDX_REMOTE_SOURCE_URLS"] = "https://example.test/hosts.json"
        endpoint = tdx_hosts.TDXEndpoint("1.1.1.1", 80)
        with patch.object(tdx_hosts, "_fetch_remote_source", return_value=[endpoint]):
            refreshed = tdx_hosts.refresh_remote_tdx_hosts()
        self.assertEqual(refreshed["status"], "ok")
        original = self.snapshot.read_bytes()
        self.assertFalse(original.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(json.loads(original)["endpoints"], [{"host": "1.1.1.1", "port": 80}])
        with patch.object(tdx_hosts, "_fetch_remote_source", side_effect=OSError("offline")):
            stale = tdx_hosts.refresh_remote_tdx_hosts()
        self.assertEqual(stale["status"], "stale")
        self.assertEqual(stale["endpoint_count"], 1)
        self.assertEqual(self.snapshot.read_bytes(), original)
        self.assertEqual(tdx_hosts.status()["last_refresh"], stale)
        self.assertTrue(stale["finished_at"].endswith("+08:00"))

    def test_failed_atomic_write_preserves_previous_snapshot(self) -> None:
        os.environ["TDX_REMOTE_SOURCE_URLS"] = "https://example.test/hosts.json"
        self._save_snapshot([{"host": "1.1.1.1", "port": 80}])
        original = self.snapshot.read_bytes()
        with patch.object(tdx_hosts, "_fetch_remote_source", return_value=[tdx_hosts.TDXEndpoint("2.2.2.2")]), \
                patch.object(tdx_hosts.os, "replace", side_effect=OSError("locked")):
            result = tdx_hosts.refresh_remote_tdx_hosts()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.snapshot.read_bytes(), original)
        self.assertEqual(list(self.snapshot.parent.glob("*.tmp")), [])

    def test_refresh_and_preflight_reject_duplicate_work(self) -> None:
        tdx_hosts._refresh_lock.acquire()
        tdx_hosts._preflight_lock.acquire()
        try:
            self.assertEqual(tdx_hosts.refresh_remote_tdx_hosts()["status"], "busy")
            self.assertEqual(tdx_hosts.preflight_tdx_hosts()["status"], "busy")
        finally:
            tdx_hosts._refresh_lock.release()
            tdx_hosts._preflight_lock.release()

    def test_preflight_checks_quotes_and_bars_and_closes_every_client(self) -> None:
        os.environ["TDX_HOSTS"] = "1.1.1.1,2.2.2.2,3.3.3.3"
        clients = []

        class FakeClient:
            def __init__(self, host, port):
                self.host = host
                self.closed = False
                self.checked = []
                self.sock = types.SimpleNamespace(settimeout=lambda seconds: None)
                clients.append(self)

            def connect(self):
                if self.host == "3.3.3.3":
                    raise OSError("connect failed")

            def quotes(self, items):
                self.checked.append("quotes")
                return [{"price": 10}]

            def bars(self, *args, **kwargs):
                self.checked.append("bars")
                return [{"close": 10}] if self.host == "1.1.1.1" else []

            def close(self):
                self.closed = True

        with patch.dict("sys.modules", {"tdxdata": types.SimpleNamespace(TdxClient=FakeClient)}):
            result = tdx_hosts.preflight_tdx_hosts()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["live_hosts"], ["1.1.1.1:7709"])
        self.assertEqual(result["probe_count"], 3)
        self.assertTrue(all(client.closed for client in clients))
        self.assertEqual(next(client.checked for client in clients if client.host == "1.1.1.1"),
                         ["quotes", "bars"])
        state = tdx_hosts.status()
        self.assertEqual(state["active_endpoint"], "1.1.1.1:7709")
        self.assertEqual([row["failure_count"] for row in state["endpoints"]], [0, 1, 1])
        self.assertEqual(state["last_preflight"], result)

    def test_preflight_budget_cancels_blocked_connection_and_closes_client(self) -> None:
        os.environ["TDX_HOST"] = "1.1.1.1"
        closed = threading.Event()
        clients = []

        class SlowClient:
            def __init__(self, host, port):
                clients.append(self)
                self.sock = None

            def connect(self):
                closed.wait(1)

            def close(self):
                closed.set()

        started = time.monotonic()
        with patch.dict("sys.modules", {"tdxdata": types.SimpleNamespace(TdxClient=SlowClient)}), \
                patch.object(tdx_hosts, "_PREFLIGHT_BUDGET_SECONDS", 0.02):
            result = tdx_hosts.preflight_tdx_hosts()
            self.assertTrue(closed.wait(0.5))
            self.assertTrue(tdx_hosts._preflight_lock.acquire(timeout=0.5))
            tdx_hosts._preflight_lock.release()
        self.assertLess(time.monotonic() - started, 0.8)
        self.assertEqual(len(clients), 1)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["timed_out"])
        self.assertEqual(tdx_hosts.status()["endpoints"][0]["failure_count"], 1)


if __name__ == "__main__":
    unittest.main()
