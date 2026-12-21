import json
import pathlib
import tempfile
import unittest

from helpers import ROOT
from sjob import cache


class CacheTest(unittest.TestCase):
    def test_load_missing_is_empty(self):
        self.assertEqual(cache.load(pathlib.Path(tempfile.mkdtemp()) / "x.json"), {})

    def test_save_sorted_compact_unicode_roundtrip(self):
        path = pathlib.Path(tempfile.mkdtemp()) / "sub" / "c.json"
        data = {"b": {"target": "고령자"}, "a": {"phone": "02-1"}}
        cache.save(path, data)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text, '{"a":{"phone":"02-1"},"b":{"target":"고령자"}}')
        self.assertEqual(cache.load(path), data)
        self.assertFalse(path.with_name("c.json.tmp").exists())


if __name__ == "__main__":
    unittest.main()
