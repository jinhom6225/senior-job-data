import unittest

from helpers import read
from sjob.api import ApiError
from sjob.parse import parse_detail, parse_list, parse_total_count


class ParseTest(unittest.TestCase):
    def test_parse_list_fixture(self):
        items = parse_list(read("list_page1.xml"))
        self.assertEqual(len(items), 11)
        self.assertEqual(items[0]["jobId"], "KEC0042612180003")
        self.assertEqual(items[0]["deadline"], "접수중")
        self.assertEqual(items[0]["workPlcNm"], "인천 서해구")

    def test_missing_workplace_tag_is_absent_or_empty(self):
        items = parse_list(read("list_page1.xml"))
        self.assertTrue(any(not i.get("workPlcNm") for i in items))

    def test_total_count(self):
        self.assertIsInstance(parse_total_count(read("list_page1.xml")), int)

    def test_list_last_parses(self):
        self.assertGreater(len(parse_list(read("list_last.xml"))), 0)

    def test_gateway_error_raises(self):
        with self.assertRaises(ApiError):
            parse_list(read("gateway_error.xml"))
        with self.assertRaises(ApiError):
            parse_detail(read("gateway_error.xml"))

    def test_broken_xml_raises(self):
        with self.assertRaises(ApiError):
            parse_list("<response><header>")

    def test_non_zero_result_code_raises(self):
        xml = "<response><header><resultCode>30</resultCode></header></response>"
        with self.assertRaises(ApiError):
            parse_list(xml)

    def test_detail_ok(self):
        d = parse_detail(read("detail_ok.xml"))
        self.assertEqual(d["wantedAuthNo"], "KEC0042612180003")
        self.assertEqual(d["clerkContt"], "02-2639-2174")

    def test_detail_empty_is_none(self):
        self.assertIsNone(parse_detail(read("detail_empty.xml")))


if __name__ == "__main__":
    unittest.main()
