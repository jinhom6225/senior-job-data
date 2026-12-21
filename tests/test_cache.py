import json
import pathlib
import shutil
import tempfile
import unittest

from helpers import ROOT
from sjob import cache


class CacheTest(unittest.TestCase):
    def tmp(self) -> pathlib.Path:
        path = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, path, ignore_errors=True)
        return path

    def test_load_missing_is_empty(self):
        self.assertEqual(cache.load(self.tmp() / "x.json"), {})

    def test_save_sorted_compact_unicode_roundtrip(self):
        path = self.tmp() / "sub" / "c.json"
        data = {"b": {"target": "고령자"}, "a": {"phone": "02-1"}}
        cache.save(path, data)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text, '{"a":{"phone":"02-1"},"b":{"target":"고령자"}}')
        self.assertEqual(cache.load(path), data)
        self.assertFalse(path.with_name("c.json.tmp").exists())


if __name__ == "__main__":
    unittest.main()
