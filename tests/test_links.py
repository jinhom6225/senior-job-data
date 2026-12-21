import http.client
import io
from email.message import Message
import unittest
import urllib.error

from helpers import FakeResponse, read
from sjob.links import check_link, source_url

URL = source_url("KEC0042612180003")


class LinksTest(unittest.TestCase):
    def test_source_url(self):
        self.assertEqual(
            URL,
            "https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do?wantedAuthNo=KEC0042612180003"
            "&infoTypeCd=VALIDATION&infoTypeGroup=tb_workinfoworknet",
        )

    def test_check_link_error_page_false(self):
        self.assertIs(check_link(URL, opener=lambda r, timeout=None: FakeResponse(read("work24_error.html"))), False)

    def test_check_link_ok_true(self):
        self.assertIs(check_link(URL, opener=lambda r, timeout=None: FakeResponse(read("work24_ok.html"))), True)

    def test_check_link_network_error_is_none(self):
        def opener(r, timeout=None):
            raise urllib.error.URLError("down")

        self.assertIsNone(check_link(URL, opener=opener))

    def test_check_link_timeout_is_none(self):
        def opener(r, timeout=None):
            raise TimeoutError()

        self.assertIsNone(check_link(URL, opener=opener))

    def test_check_link_404_false_5xx_none(self):
        def raiser(code):
            def opener(r, timeout=None):
                raise urllib.error.HTTPError(URL, code, "x", Message(), io.BytesIO(b""))
            return opener

        self.assertIs(check_link(URL, opener=raiser(404)), False)
        self.assertIs(check_link(URL, opener=raiser(410)), False)
        self.assertIsNone(check_link(URL, opener=raiser(500)))

    def test_check_link_http_client_errors_are_none(self):
        def opener(r, timeout=None):
            raise http.client.BadStatusLine("x")

        self.assertIsNone(check_link(URL, opener=opener))

        class Truncated(FakeResponse):
            def read(self, n=-1):
                raise http.client.IncompleteRead(b"")

        self.assertIsNone(check_link(URL, opener=lambda r, timeout=None: Truncated("")))

    def test_check_link_reads_at_most_2mb(self):
        sizes = []

        class Spy(FakeResponse):
            def read(self, n=-1):
                sizes.append(n)
                return b"ok"

        check_link(URL, opener=lambda r, timeout=None: Spy(""))
        self.assertEqual(sizes, [2_000_000])


if __name__ == "__main__":
    unittest.main()
