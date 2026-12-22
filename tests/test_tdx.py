from datetime import date, datetime, timedelta, timezone
import json
import unittest
from unittest.mock import Mock, patch

from iwencai_cli import tdx


def quote_row(code="600000", **values):
    return {
        "code": code, "market": 1 if code.startswith("6") else 0,
        "price": 12.34, "last_close": 12, "open": 12.1, "high": 12.5,
        "low": 12, "vol": 1234, "amount": 1500000, **values,
    }


def bar_row(value, **values):
    return {
        "datetime": value, "open": 12, "high": 13, "low": 11,
        "close": 12.5, "vol": 500, "amount": 600000, **values,
    }


class TdxTests(unittest.TestCase):
    def setUp(self):
        self.endpoints = [tdx.tdx_hosts.TDXEndpoint("first", 7709), tdx.tdx_hosts.TDXEndpoint("second", 7709)]
        self.clients = []

        def acquire(exclude=()):
            return next((endpoint for endpoint in self.endpoints if endpoint not in exclude), None)

        self.patches = [
            patch.object(tdx.tdx_hosts, "acquire_endpoint", side_effect=acquire),
            patch.object(tdx.tdx_hosts, "request_max_attempts", return_value=2),
            patch.object(tdx.tdx_hosts, "report_success"),
            patch.object(tdx.tdx_hosts, "report_failure"),
            patch.object(tdx, "TdxClient", side_effect=lambda *args: self.clients.pop(0)),
        ]
        self.acquire, self.attempts, self.success, self.failure, self.client_type = [p.start() for p in self.patches]
        for patched in self.patches:
            self.addCleanup(patched.stop)

    def client(self, quotes=None, bars=None):
        client = Mock()
        if quotes is not None:
            client.quotes.side_effect = quotes
        if bars is not None:
            client.bars.side_effect = bars
        self.clients.append(client)
        return client

    def test_validates_codes_without_filling_or_guessing_market(self):
        for code in ("000001", "001400", "002001", "003021", "300001", "301001", "600000", "601001", "603001", "605001", "688001", "689009"):
            self.assertEqual(tdx.normalize_code(f" {code} "), code)
            self.assertEqual(tdx.market_of(code), 1 if code.startswith("6") else 0)
        for value in (1, None, "1", "600000.SH", "sh600000", "510300", "830001", "00001", "６０００００"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tdx.normalize_code(value)
        self.client_type.assert_not_called()

    def test_batch_reuses_one_connection_and_normalizes_fields(self):
        client = self.client(quotes=[[quote_row()], [quote_row("000001", price="10.1", last_close="10")]])
        result = tdx.get_quotes(["600000", "000001", "600000"])

        self.assertEqual(list(result["quotes"]), ["600000", "000001"])
        self.assertEqual([call.args[0] for call in client.quotes.call_args_list], [[(1, "600000")], [(0, "000001")]])
        quote = result["quotes"]["600000"]
        self.assertEqual(quote["market"], "SH")
        self.assertEqual(quote["prev_close"], 12)
        self.assertEqual(quote["change"], 0.34)
        self.assertEqual(quote["change_pct"], 2.8333)
        self.assertEqual(quote["volume"], 1234)
        self.assertEqual(quote["amount"], 1500000)
        self.assertEqual(quote["endpoint"], "first:7709")
        self.assertTrue(quote["fetched_at"].endswith("+08:00"))
        self.assertEqual(result["missing_codes"], [])
        self.client_type.assert_called_once_with("first", 7709)
        client.sock.settimeout.assert_called_once_with(5)
        client.close.assert_called_once_with()
        self.success.assert_called_once()

    def test_missing_and_suspended_prices_are_not_invented_or_node_failures(self):
        client = self.client(quotes=[[quote_row(price=0)], [], [quote_row("000002", price=float("nan"))]])
        second = self.client(quotes=[[], [quote_row("000001")]])
        result = tdx.get_quotes(["600000", "000001", "000002"])

        self.assertEqual(result["quotes"], {})
        self.assertEqual(result["missing_codes"], ["600000", "000001", "000002"])
        self.assertEqual(len(result["errors"]), 4)
        self.failure.assert_not_called()
        self.assertEqual(self.success.call_count, 2)
        client.close.assert_called_once_with()
        self.assertEqual(second.quotes.call_count, 2)

    def test_invalid_optional_numbers_are_json_safe(self):
        self.client(quotes=[[quote_row(last_close=float("nan"), open=float("inf"), high=True, low=-1, vol=-10, amount="NaN")]])
        quote = tdx.get_quotes(["600000"])["quotes"]["600000"]

        for field in ("prev_close", "change", "change_pct", "open", "high", "low", "volume", "amount"):
            self.assertIsNone(quote[field])
        json.dumps(quote, allow_nan=False)

    def test_quote_partial_success_retries_only_codes_affected_by_error(self):
        first = self.client(quotes=[[quote_row()], OSError("read failed")])
        second = self.client(quotes=[[quote_row("000001")]])
        result = tdx.get_quotes(["600000", "000001"])

        self.assertEqual(set(result["quotes"]), {"600000", "000001"})
        self.assertEqual(result["quotes"]["600000"]["endpoint"], "first:7709")
        self.assertEqual(result["quotes"]["000001"]["endpoint"], "second:7709")
        second.quotes.assert_called_once_with([(0, "000001")])
        self.failure.assert_called_once_with(self.endpoints[0], reason="read failed")
        first.close.assert_called_once_with()
        second.close.assert_called_once_with()

    def test_quote_returns_partial_data_when_remaining_nodes_fail(self):
        self.client(quotes=[[quote_row()], OSError("read failed")])
        second = self.client()
        second.connect.side_effect = OSError("offline")

        result = tdx.get_quotes(["600000", "000001"])

        self.assertEqual(list(result["quotes"]), ["600000"])
        self.assertEqual(result["missing_codes"], ["000001"])
        self.assertEqual(len(result["errors"]), 2)
        second.close.assert_called_once_with()

    def test_all_empty_or_unmatched_quotes_switch_node(self):
        first = self.client(quotes=[[], [quote_row("000001", market=1)], []])
        second = self.client(quotes=[[quote_row()], [quote_row("000001")]])

        result = tdx.get_quotes(["600000", "000001"])

        self.assertEqual(set(result["quotes"]), {"600000", "000001"})
        self.assertTrue(all(quote["endpoint"] == "second:7709" for quote in result["quotes"].values()))
        self.failure.assert_called_once()
        self.assertEqual(self.success.call_count, 1)
        first.close.assert_called_once_with()
        second.close.assert_called_once_with()

    def test_partial_empty_quotes_are_completed_by_another_healthy_node(self):
        first = self.client(quotes=[[quote_row()], []])
        second = self.client(quotes=[[quote_row("000001")]])

        result = tdx.get_quotes(["600000", "000001"])

        self.assertEqual(result["missing_codes"], [])
        self.assertEqual(result["quotes"]["000001"]["endpoint"], "second:7709")
        self.failure.assert_not_called()
        self.assertEqual(first.quotes.call_count, 2)
        second.quotes.assert_called_once_with([(0, "000001")])

    def test_all_empty_quotes_with_successful_probe_return_missing(self):
        self.client(quotes=[[], [quote_row("000001")]])
        self.client(quotes=[[], [quote_row("000001")]])

        result = tdx.get_quotes(["003999"])

        self.assertEqual(result["quotes"], {})
        self.assertEqual(result["missing_codes"], ["003999"])
        self.failure.assert_not_called()
        self.assertEqual(self.success.call_count, 2)

    def test_all_connection_or_read_errors_raise_unavailable_and_close(self):
        first = self.client()
        first.connect.side_effect = OSError("offline")
        second = self.client(quotes=[OSError("broken socket")])

        with self.assertRaisesRegex(tdx.TdxUnavailableError, "broken socket"):
            tdx.get_quotes(["600000"])

        self.assertEqual(self.failure.call_count, 2)
        first.close.assert_called_once_with()
        second.close.assert_called_once_with()

    def test_no_endpoint_raises_unavailable(self):
        self.endpoints.clear()
        with self.assertRaises(tdx.TdxUnavailableError):
            tdx.get_quotes(["600000"])
        with self.assertRaises(tdx.TdxUnavailableError):
            tdx.get_kline("600000")
        self.client_type.assert_not_called()

    def test_kline_pages_801_rows_and_sorts_without_expanding_scan_window(self):
        start = datetime(2020, 1, 1)
        rows = [bar_row(start + timedelta(days=index)) for index in range(801)]
        client = self.client(bars=[list(reversed(rows[1:])), rows[:1]])

        result = tdx.get_kline("600000", count=801)

        self.assertEqual([call.args for call in client.bars.call_args_list], [(9, "600000", 0, 800), (9, "600000", 800, 1)])
        self.assertEqual(client.bars.call_args_list[0].kwargs, {"market": 1})
        self.assertEqual(result["count"], 801)
        self.assertFalse(result["exhausted"])
        self.assertEqual(result["bars"][0]["datetime"], "2020-01-01T00:00:00+08:00")
        self.assertEqual(result["adjust"], "none")
        client.close.assert_called_once_with()

    def test_kline_deduplicates_and_marks_short_history_exhausted(self):
        client = self.client(bars=[[bar_row("2026-12-21 00:00"), bar_row("2026-12-20 00:00"), bar_row("2026-12-21 00:00", close=99)]])

        result = tdx.get_kline("000001", count=60)

        self.assertEqual(result["count"], 2)
        self.assertTrue(result["exhausted"])
        self.assertEqual(result["bars"][1]["close"], 12.5)
        self.assertEqual(result["bars"][0]["volume"], 500)
        client.bars.assert_called_once_with(9, "000001", 0, 60, market=0)

    def test_date_range_keeps_end_date_entire_day_and_converts_timezone(self):
        self.client(bars=[[
            bar_row("2026-12-21T15:00:00"),
            bar_row("2026-12-22T01:30:00+00:00"),
            bar_row("2026-12-22T15:00:00"),
            bar_row("2026-12-23T09:30:00"),
        ]])

        result = tdx.get_kline("600000", period="1m", count=10, start_time=date(2026, 12, 22), end_time="2026-12-22")

        self.assertEqual([bar["datetime"] for bar in result["bars"]], ["2026-12-22T09:30:00+08:00", "2026-12-22T15:00:00+08:00"])

    def test_datetime_range_is_inclusive_and_does_not_fetch_older_data(self):
        client = self.client(bars=[[bar_row("2026-12-22 09:30"), bar_row("2026-12-22 09:35"), bar_row("2026-12-22 09:40")]])

        result = tdx.get_kline("000001", "5m", 3, "2026-12-22T01:30:00Z", datetime(2026, 12, 22, 9, 35, tzinfo=timezone(timedelta(hours=8))))

        self.assertEqual(result["count"], 2)
        self.assertFalse(result["exhausted"])
        client.bars.assert_called_once_with(0, "000001", 0, 3, market=0)

    def test_kline_invalid_rows_do_not_put_nonfinite_values_in_json(self):
        self.client(bars=[[
            bar_row("2026-12-22 09:30", vol=float("inf"), amount=-1),
            bar_row("not a date"),
            bar_row("2026-12-22 09:35", close=float("nan")),
        ]])

        result = tdx.get_kline("600000", count=10)

        self.assertEqual(result["count"], 1)
        self.assertIsNone(result["bars"][0]["volume"])
        self.assertIsNone(result["bars"][0]["amount"])
        json.dumps(result, allow_nan=False)

    def test_kline_volume_uses_hands_for_daily_and_both_minute_periods(self):
        for period, expected_volume in (("1d", 400), ("1m", 4), ("5m", 4)):
            with self.subTest(period=period):
                self.client(bars=[[
                    bar_row("2026-12-22 09:30", vol=400),
                    bar_row("2026-12-22 09:35", vol=float("inf")),
                    bar_row("2026-12-22 09:40", vol=-1),
                    bar_row("2026-12-22 09:45", vol=0),
                ]])

                result = tdx.get_kline("600000", period=period, count=10)

                self.assertEqual(
                    [bar["volume"] for bar in result["bars"]],
                    [expected_volume, None, None, 0],
                )
                self.assertTrue(all(bar["amount"] == 600000 for bar in result["bars"]))
                json.dumps(result, allow_nan=False)

    def test_kline_restarts_all_pages_after_mid_read_failure(self):
        discarded_rows = [bar_row("2025-01-01")] * 800
        first = self.client(bars=[discarded_rows, OSError("second page failed")])
        second = self.client(bars=[[bar_row("2026-12-22")]])

        result = tdx.get_kline("600000", count=801)

        self.assertEqual(result["count"], 1)
        self.assertEqual(result["bars"][0]["datetime"], "2026-12-22T00:00:00+08:00")
        self.assertEqual(result["endpoint"], "second:7709")
        second.bars.assert_called_once_with(9, "600000", 0, 800, market=1)
        self.failure.assert_called_once_with(self.endpoints[0], reason="second page failed")
        first.close.assert_called_once_with()
        second.close.assert_called_once_with()

    def test_empty_kline_is_valid_short_history_after_endpoint_probe(self):
        client = self.client(quotes=[[quote_row("000001")]], bars=[[], [bar_row("2026-12-22")]])
        result = tdx.get_kline("600000")
        self.assertEqual(result["bars"], [])
        self.assertTrue(result["exhausted"])
        self.failure.assert_not_called()
        client.quotes.assert_called_once_with([(0, "000001")])
        self.assertEqual(client.bars.call_args_list[1].args, (9, "000001", 0, 1))

    def test_empty_kline_with_failed_quote_probe_switches_node(self):
        first = self.client(quotes=[[]], bars=[[]])
        second = self.client(bars=[[bar_row("2026-12-22")]])

        result = tdx.get_kline("600000")

        self.assertEqual(result["endpoint"], "second:7709")
        self.failure.assert_called_once()
        self.assertEqual(first.bars.call_count, 1)
        first.close.assert_called_once_with()
        second.quotes.assert_not_called()

    def test_empty_kline_with_failed_daily_probe_switches_node(self):
        self.client(quotes=[[quote_row("000001")]], bars=[[], []])
        self.client(bars=[[bar_row("2026-12-22")]])

        result = tdx.get_kline("600000", period="1m")

        self.assertEqual(result["count"], 1)
        self.failure.assert_called_once()

    def test_all_malformed_kline_rows_switch_node(self):
        self.client(bars=[[bar_row("not-a-date"), bar_row("2026-12-22", close=float("nan"))]])
        self.client(bars=[[bar_row("2026-12-22")]])

        result = tdx.get_kline("600000")

        self.assertEqual(result["endpoint"], "second:7709")
        self.failure.assert_called_once()

    def test_time_filter_without_matches_keeps_healthy_node(self):
        client = self.client(bars=[[bar_row("2026-12-22")]])

        result = tdx.get_kline("600000", start_time="2020-01-01", end_time="2020-12-31")

        self.assertEqual(result["bars"], [])
        self.failure.assert_not_called()
        client.quotes.assert_not_called()

    def test_invalid_parameters_fail_before_connecting(self):
        for codes in ([], "600000", ["600000"] * 51, [600000]):
            with self.subTest(codes=codes), self.assertRaises(ValueError):
                tdx.get_quotes(codes)
        for kwargs in ({"period": "15m"}, {"period": []}, {"count": 0}, {"count": True}, {"count": 10001}, {"count": 1.5}, {"start_time": "yesterday"}, {"end_time": "2026-13-22"}, {"start_time": 123}, {"start_time": "2026-12-23", "end_time": "2026-12-22"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                tdx.get_kline("600000", **kwargs)
        self.client_type.assert_not_called()


if __name__ == "__main__":
    unittest.main()
