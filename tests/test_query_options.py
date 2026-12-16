import argparse
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from iwencai_cli import cli, server
from iwencai_cli.accounts import AccountStore


class QueryOptionTests(unittest.TestCase):
    def test_cli_defaults_to_100_rows_and_all_pages(self) -> None:
        parser = argparse.ArgumentParser()
        cli._add_query_args(parser)

        args = parser.parse_args(["-q", "上证50"])

        self.assertEqual(args.page_size, 100)
        self.assertIsNone(args.max_pages)

    def test_cli_accepts_50_rows_and_page_limit(self) -> None:
        parser = argparse.ArgumentParser()
        cli._add_query_args(parser)

        args = parser.parse_args(
            ["-q", "上证50", "--page-size", "50", "--max-pages", "2"]
        )

        self.assertEqual(args.page_size, 50)
        self.assertEqual(args.max_pages, 2)

    def test_cli_forwards_page_options(self) -> None:
        parser = argparse.ArgumentParser()
        cli._add_query_args(parser)
        args = parser.parse_args(
            ["-q", "上证50", "--page-size", "50", "--max-pages", "2"]
        )
        calls = []

        def fake_query(question, **kwargs):
            calls.append((question, kwargs))
            return {"rows": [{"股票代码": "600000"}], "headers": [], "pages": 1}

        with patch("iwencai_cli.query.query_iwencai", side_effect=fake_query):
            cli.cmd_query(args)

        self.assertEqual(calls[0][0], "上证50")
        self.assertEqual(calls[0][1]["page_size"], 50)
        self.assertEqual(calls[0][1]["max_pages"], 2)

    def test_api_rejects_unsupported_page_size(self) -> None:
        with self.assertRaises(ValidationError):
            server.QueryRequest(question="上证50", page_size=75)

    def test_api_forwards_default_page_options(self) -> None:
        temp_dir = Path(tempfile.mkdtemp(prefix="iwencai-query-options-"))
        try:
            store = AccountStore(temp_dir / "accounts.json", temp_dir / "accounts")
            account = store.create("主账号")
            auth_dir = Path(account.auth_dir)
            auth_dir.mkdir(parents=True, exist_ok=True)
            (auth_dir / "storage-state.json").write_text("{}", encoding="utf-8")
            store.mark_auth(account.id, True)
            calls = []

            def fake_query(question, **kwargs):
                calls.append((question, kwargs))
                return {
                    "rows": [{"股票代码": "600000"}], "headers": [], "pages": 1,
                    "total_count": 1, "complete": True,
                }

            server._query_activity.finish()
            server._query_throttle.configure(min_interval=0, max_queue=50)
            try:
                with patch.object(server, "_account_store", store):
                    with patch.object(server, "query_iwencai", side_effect=fake_query):
                        result = server.query(server.QueryRequest(question="上证50"))
            finally:
                server._query_throttle.configure(min_interval=5, max_queue=50)

            self.assertTrue(result["success"])
            self.assertEqual(result["total_count"], 1)
            self.assertTrue(result["complete"])
            self.assertEqual(calls[0][1]["page_size"], 100)
            self.assertIsNone(calls[0][1]["max_pages"])
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
