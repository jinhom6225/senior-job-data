import http.client
import io
from email.message import Message
import unittest
import urllib.error
from urllib.parse import quote, quote_plus

import helpers  # noqa: F401  (puts repo root on sys.path)
from helpers import FakeResponse
from sjob.api import ApiClient, ApiError, redact

KEY = "ab+c/d=="


class RedactTest(unittest.TestCase):
    def test_redact_hides_all_key_forms(self):
        text = f"x {KEY} {quote(KEY)} {quote_plus(KEY)}"
        out = redact(text, KEY)
        self.assertNotIn("ab", out.replace("***", ""))
        self.assertEqual(out.count("***"), 3)

    def test_redact_empty_key_is_noop(self):
        self.assertEqual(redact("abc", ""), "abc")


class ClientTest(unittest.TestCase):
    def make(self, opener):
        self.sleeps = []
        return ApiClient(KEY, opener=opener, sleep=self.sleeps.append)

    def test_detail_uses_id_param(self):
        urls = []

        def opener(req, timeout=None):
            urls.append(req.full_url)
            return FakeResponse("<x/>")

        self.make(opener).detail("KEC0042612180003")
        self.assertIn("getJobInfo", urls[0])
        self.assertIn("id=KEC0042612180003", urls[0])

    def test_list_page_params_and_user_agent(self):
        seen = []

        def opener(req, timeout=None):
            seen.append(req)
            return FakeResponse("<x/>")

        self.make(opener).list_page(3, rows=50)
        self.assertIn("getJobList", seen[0].full_url)
        self.assertIn("pageNo=3", seen[0].full_url)
        self.assertIn("numOfRows=50", seen[0].full_url)
        self.assertEqual(seen[0].get_header("User-agent"), "senior-job-data/1.0")

    def test_sleep_between_calls(self):
        client = self.make(lambda req, timeout=None: FakeResponse("<x/>"))
        client.list_page(1)
        self.assertEqual(self.sleeps, [])
        client.list_page(2)
        self.assertEqual(self.sleeps, [1.0])

    def test_http_error_raises_after_retries(self):
        calls = []

        def opener(req, timeout=None):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, 500, "boom", Message(), io.BytesIO(b""))

        client = self.make(opener)
        with self.assertRaises(ApiError) as cm:
            client.list_page(1)
        self.assertEqual(len(calls), 3)
        self.assertIn(2.0, self.sleeps)
        self.assertIn(4.0, self.sleeps)
        self.assertNotIn(KEY, str(cm.exception))
        self.assertNotIn(quote_plus(KEY), str(cm.exception))

    def test_non_200_status_retries(self):
        calls = []

        def opener(req, timeout=None):
            calls.append(1)
            return FakeResponse("", status=503)

        with self.assertRaises(ApiError):
            self.make(opener).detail("X")
        self.assertEqual(len(calls), 3)

    def test_network_error_message_redacted(self):
        def opener(req, timeout=None):
            raise urllib.error.URLError(f"fail {req.full_url}")

        with self.assertRaises(ApiError) as cm:
            self.make(opener).list_page(1)
        self.assertNotIn(quote_plus(KEY), str(cm.exception))
        self.assertNotIn(quote(KEY), str(cm.exception))

    def test_recovers_after_one_failure(self):
        state = {"n": 0}

        def opener(req, timeout=None):
            state["n"] += 1
            if state["n"] == 1:
                raise urllib.error.HTTPError(req.full_url, 502, "bad", Message(), io.BytesIO(b""))
            return FakeResponse("<ok/>")

        self.assertEqual(self.make(opener).list_page(1), "<ok/>")

    def test_incomplete_read_retries_then_api_error(self):
        calls = []

        class Truncated(FakeResponse):
            def read(self, amt=-1):
                raise http.client.IncompleteRead(b"")

        def opener(req, timeout=None):
            calls.append(1)
            return Truncated("")

        with self.assertRaises(ApiError):
            self.make(opener).list_page(1)
        self.assertEqual(len(calls), 3)
        self.assertIn(2.0, self.sleeps)

    def test_bad_status_line_is_api_error(self):
        def opener(req, timeout=None):
            raise http.client.BadStatusLine("x")

        with self.assertRaises(ApiError):
            self.make(opener).detail("X")


if __name__ == "__main__":
    unittest.main()
