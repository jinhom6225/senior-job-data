import json
import pathlib
import tempfile
import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from helpers import FakeResponse, ROOT, read
from sjob import cache as cache_mod
from sjob.api import ApiError
from sjob.build import GuardError, Paths, guard, is_active, run, to_output_item
from sjob.links import source_url
from sjob.parse import parse_detail
from sjob.regions import RegionTable

KST = ZoneInfo("Asia/Seoul")
TABLE = RegionTable.load(ROOT / "data" / "regions_v1.json")
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=KST)
TODAY = date(2026, 12, 21)
ITEM = {"jobId": "KEC0042612180003", "recrtTitle": "구내식당 주방보조", "oranNm": "삼구에프에스",
        "frDd": "20261218", "toDd": "20270217", "deadline": "접수중", "emplymShp": "CM0105",
        "workPlcNm": "인천 서해구"}
OK_PAGE = lambda r, timeout=None: FakeResponse(read("work24_ok.html"))


def list_xml(rows, total=1000):
    body = "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in r.items()) + "</item>" for r in rows)
    return ("<response><header><resultCode>00</resultCode></header><body><items>" + body +
            f"</items><totalCount>{total}</totalCount></body></response>")


class FakeClient:
    def __init__(self, pages, detail_xml=None):
        self.pages = pages
        self.detail_calls = []
        self.detail_xml = detail_xml or read("detail_ok.xml")

    def list_page(self, page, rows=100):
        value = self.pages[page - 1] if page <= len(self.pages) else None
        if value is None or isinstance(value, Exception):
            raise value or ApiError("no such page")
        return value

    def detail(self, job_id):
        self.detail_calls.append(job_id)
        return self.detail_xml


def job(job_id, frdd="20261218", **extra):
    return {**ITEM, "jobId": job_id, "frDd": frdd, **extra}


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.paths = Paths(self.dir / "jobs.json", self.dir / "cache.json",
                           ROOT / "data" / "regions_v1.json", ROOT / "data" / "employment_types.json")
        self.sleeps = []

    def go(self, client, now=NOW, **kw):
        return run(client, self.paths, TODAY, now, link_opener=kw.pop("link_opener", OK_PAGE),
                   sleep=self.sleeps.append, **kw)

    def one_page(self, *rows):
        return FakeClient([list_xml(rows, total=len(rows))])

    def test_is_active(self):
        self.assertTrue(is_active({"toDd": "20261221", "deadline": "접수중"}, TODAY))
        self.assertFalse(is_active({"toDd": "20261220", "deadline": "접수중"}, TODAY))
        self.assertFalse(is_active({"toDd": "20270101", "deadline": "마감"}, TODAY))

    def test_output_has_no_clerk_name(self):
        detail = parse_detail(read("detail_ok.xml"))
        detail["clerk"] = "김가명"
        detail["repr"] = "홍길동"
        out = to_output_item(ITEM, detail, True, TABLE, {})
        text = json.dumps(out, ensure_ascii=False)
        for bad in ("clerk", "김가명", "홍길동", "repr"):
            self.assertNotIn(bad, text)
        self.assertEqual(out["phone"], "02-2639-2174")
        self.assertEqual(out["headcount"], 3)
        self.assertEqual(out["target"], "(준)고령자(50세이상), 장애인")
        self.assertEqual(list(out), ["id", "title", "company", "region", "regionSource", "startDate",
                                     "endDate", "tags", "employmentType", "headcount", "target",
                                     "phone", "sourceUrl"])

    def test_region_from_title_when_api_empty(self):
        out = to_output_item({**ITEM, "workPlcNm": "", "recrtTitle": "아파트 미화원 모집 - 옹진군 연평면"},
                             None, None, TABLE, {})
        self.assertEqual(out["region"], {"sido": "인천", "sigungu": "옹진군"})
        self.assertEqual(out["regionSource"], "title")

    def test_region_api_and_none(self):
        self.assertEqual(to_output_item(ITEM, None, True, TABLE, {})["regionSource"], "api")
        out = to_output_item({**ITEM, "workPlcNm": "", "recrtTitle": "경비원"}, None, True, TABLE, {})
        self.assertIsNone(out["region"])
        self.assertIsNone(out["regionSource"])

    def test_employment_and_missing_detail(self):
        out = to_output_item(ITEM, None, True, TABLE, {"CM0105": "기타"})
        self.assertEqual(out["employmentType"], "기타")
        self.assertEqual((out["phone"], out["headcount"], out["target"]), (None, None, None))
        self.assertEqual(out["startDate"], "2026-12-18")
        self.assertEqual(out["endDate"], "2027-02-17")

    def test_link_false_nulls_source_url(self):
        self.assertIsNone(to_output_item(ITEM, None, False, TABLE, {})["sourceUrl"])
        self.assertEqual(to_output_item(ITEM, None, True, TABLE, {})["sourceUrl"], source_url(ITEM["jobId"]))
        self.assertEqual(to_output_item(ITEM, None, None, TABLE, {})["sourceUrl"], source_url(ITEM["jobId"]))

    def test_guard(self):
        with self.assertRaises(GuardError):
            guard(0, 362)
        with self.assertRaises(GuardError):
            guard(0, None)
        with self.assertRaises(GuardError):
            guard(100, 362)
        guard(120, 362)
        guard(5, None)

    def test_page_failure_keeps_previous_file(self):
        first = self.go(self.one_page(job("A")))
        self.assertTrue(first["wrote"])
        previous = self.paths.jobs.read_bytes()
        prev_cache = self.paths.cache.read_bytes()
        client = FakeClient([list_xml([job("A"), job("B")], total=500), list_xml([job("C")], total=500),
                             ApiError("page 3 down")])
        with self.assertRaises(ApiError):
            self.go(client)
        self.assertEqual(self.paths.jobs.read_bytes(), previous)
        self.assertEqual(self.paths.cache.read_bytes(), prev_cache)

    def test_guard_failure_keeps_previous_file(self):
        self.go(self.one_page(*[job(f"J{i}") for i in range(10)]))
        previous = self.paths.jobs.read_bytes()
        with self.assertRaises(GuardError):
            self.go(self.one_page(job("J1"), job("J2")))
        self.assertEqual(self.paths.jobs.read_bytes(), previous)

    def test_stops_at_90_days(self):
        client = FakeClient([read("list_page1.xml"), read("list_last.xml"), ApiError("page 3 must not be read")])
        stats = self.go(client)
        self.assertEqual(stats["pages"], 2)
        self.assertGreater(stats["items"], 0)
        data = json.loads(self.paths.jobs.read_text(encoding="utf-8"))
        self.assertEqual(data["count"], len(data["items"]))
        self.assertTrue(all(i["startDate"] >= "2026-09-22" for i in data["items"]))

    def test_inactive_items_excluded(self):
        stats = self.go(self.one_page(job("A"), job("B", toDd="20261220"), job("C", deadline="마감")))
        self.assertEqual(stats["items"], 1)

    def test_items_sorted_start_desc_then_id(self):
        self.go(self.one_page(job("B", "20261218"), job("A", "20261218"), job("Z", "20261220"), job("C", "20261201")))
        ids = [i["id"] for i in json.loads(self.paths.jobs.read_text(encoding="utf-8"))["items"]]
        self.assertEqual(ids, ["Z", "A", "B", "C"])

    def test_detail_only_for_new_ids(self):
        cache_mod.save(self.paths.cache, {"A": {"phone": "02-1", "headcount": 1, "target": None,
                                                "linkOk": True, "linkCheckedAt": NOW.isoformat(),
                                                "detailFetchedAt": NOW.isoformat()}})
        client = self.one_page(job("A"), job("B"))
        self.go(client)
        self.assertEqual(client.detail_calls, ["B"])
        items = {i["id"]: i for i in json.loads(self.paths.jobs.read_text(encoding="utf-8"))["items"]}
        self.assertEqual(items["A"]["phone"], "02-1")
        self.assertEqual(items["B"]["phone"], "02-2639-2174")

    def test_cache_never_stores_clerk(self):
        self.go(self.one_page(job("A")))
        text = self.paths.cache.read_text(encoding="utf-8")
        self.assertNotIn("clerk", text)
        self.assertNotIn("담당자", text)
        self.assertNotIn("대표자", text)

    def test_closed_ids_pruned_from_cache(self):
        self.go(self.one_page(job("A"), job("B")))
        self.go(self.one_page(job("B")))
        self.assertEqual(list(cache_mod.load(self.paths.cache)), ["B"])

    def test_link_recheck_after_3_days(self):
        calls = []

        def opener(r, timeout=None):
            calls.append(r.full_url)
            return FakeResponse(read("work24_ok.html"))

        self.go(self.one_page(job("A")), link_opener=opener)
        self.assertEqual(len(calls), 1)
        self.go(self.one_page(job("A")), now=NOW + timedelta(days=2), link_opener=opener)
        self.assertEqual(len(calls), 1)
        self.go(self.one_page(job("A")), now=NOW + timedelta(days=4), link_opener=opener)
        self.assertEqual(len(calls), 2)

    def seq_opener(self, *bodies):
        calls = []
        pages = list(bodies)

        def opener(r, timeout=None):
            calls.append(r.full_url)
            return FakeResponse(read(pages.pop(0) if len(pages) > 1 else pages[0]))

        opener.calls = calls
        return opener

    def first_item(self):
        return json.loads(self.paths.jobs.read_text(encoding="utf-8"))["items"][0]

    def test_false_then_true_in_run_counts_ok(self):
        opener = self.seq_opener("work24_error.html", "work24_ok.html")
        stats = self.go(self.one_page(job("A")), link_opener=opener)
        self.assertEqual(len(opener.calls), 2)
        self.assertIn(10.0, self.sleeps)
        entry = cache_mod.load(self.paths.cache)["A"]
        self.assertEqual((entry["linkErrorStreak"], entry["linkOk"]), (0, True))
        self.assertEqual(stats["linkFalse"], 0)

    def test_two_false_in_run_counts_error_streak_1_url_kept(self):
        opener = self.seq_opener("work24_error.html")
        stats = self.go(self.one_page(job("A")), link_opener=opener)
        self.assertEqual(len(opener.calls), 2)
        entry = cache_mod.load(self.paths.cache)["A"]
        self.assertEqual(entry["linkErrorStreak"], 1)
        self.assertEqual(self.first_item()["sourceUrl"], source_url("A"))
        self.assertEqual(stats["linkFalse"], 0)

    def test_streak_1_rechecked_next_run(self):
        opener = self.seq_opener("work24_error.html")
        self.go(self.one_page(job("A")), link_opener=opener)
        n = len(opener.calls)
        self.go(self.one_page(job("A")), now=NOW + timedelta(hours=3), link_opener=opener)
        self.assertEqual(len(opener.calls), n + 2)

    def test_streak_2_nulls_source_url(self):
        opener = self.seq_opener("work24_error.html")
        self.go(self.one_page(job("A")), link_opener=opener)
        stats = self.go(self.one_page(job("A")), now=NOW + timedelta(hours=3), link_opener=opener)
        entry = cache_mod.load(self.paths.cache)["A"]
        self.assertEqual((entry["linkErrorStreak"], entry["linkOk"]), (2, False))
        self.assertIsNone(self.first_item()["sourceUrl"])
        self.assertEqual(stats["linkFalse"], 1)
        # streak 2: rechecked only after 3 days
        n = len(opener.calls)
        self.go(self.one_page(job("A")), now=NOW + timedelta(hours=6), link_opener=opener)
        self.assertEqual(len(opener.calls), n)
        self.go(self.one_page(job("A")), now=NOW + timedelta(days=4), link_opener=opener)
        self.assertEqual(len(opener.calls), n + 2)

    def test_ok_resets_streak(self):
        bad = self.seq_opener("work24_error.html")
        self.go(self.one_page(job("A")), link_opener=bad)
        self.go(self.one_page(job("A")), now=NOW + timedelta(hours=3), link_opener=bad)
        good = self.seq_opener("work24_ok.html")
        self.go(self.one_page(job("A")), now=NOW + timedelta(days=4), link_opener=good)
        entry = cache_mod.load(self.paths.cache)["A"]
        self.assertEqual((entry["linkErrorStreak"], entry["linkOk"]), (0, True))
        self.assertEqual(self.first_item()["sourceUrl"], source_url("A"))

    def test_migration_false_without_streak_is_streak_1(self):
        cache_mod.save(self.paths.cache, {"A": {"phone": None, "headcount": None, "target": None,
                                                "linkOk": False, "linkCheckedAt": NOW.isoformat(timespec="seconds"),
                                                "detailFetchedAt": NOW.isoformat()}})
        opener = self.seq_opener("work24_error.html")
        self.go(self.one_page(job("A")), now=NOW + timedelta(hours=1), link_opener=opener)
        self.assertEqual(len(opener.calls), 2)  # streak 1 is rechecked immediately
        self.assertEqual(cache_mod.load(self.paths.cache)["A"]["linkErrorStreak"], 2)
        self.assertIsNone(self.first_item()["sourceUrl"])

    def test_migration_false_shows_url_before_recheck(self):
        cache_mod.save(self.paths.cache, {"A": {"phone": None, "headcount": None, "target": None,
                                                "linkOk": False, "linkCheckedAt": NOW.isoformat(timespec="seconds"),
                                                "detailFetchedAt": NOW.isoformat()}})
        down = lambda r, timeout=None: (_ for _ in ()).throw(TimeoutError())
        self.go(self.one_page(job("A")), now=NOW + timedelta(hours=1), link_opener=down)
        self.assertEqual(self.first_item()["sourceUrl"], source_url("A"))

    def test_link_unknown_keeps_cached_answer_and_rechecks(self):
        def down(r, timeout=None):
            raise TimeoutError()

        bad = self.seq_opener("work24_error.html")
        self.go(self.one_page(job("A")), link_opener=bad)
        self.go(self.one_page(job("A")), now=NOW + timedelta(hours=3), link_opener=bad)  # streak 2
        self.go(self.one_page(job("A")), now=NOW + timedelta(days=4), link_opener=down)
        self.assertIsNone(self.first_item()["sourceUrl"])  # cached streak kept
        entry = cache_mod.load(self.paths.cache)["A"]
        self.assertEqual(entry["linkCheckedAt"], (NOW + timedelta(hours=3)).isoformat(timespec="seconds"))

    def test_corrupt_cache_raises_value_error(self):
        self.paths.cache.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.go(self.one_page(job("A")))

    def test_guard_uses_items_length_not_count_field(self):
        self.go(self.one_page(*[job(f"J{i}") for i in range(10)]))
        data = json.loads(self.paths.jobs.read_text(encoding="utf-8"))
        data["count"] = 1
        self.paths.jobs.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(GuardError):
            self.go(self.one_page(job("J1"), job("J2")))

    def test_link_unknown_for_new_item_defaults_ok(self):
        def down(r, timeout=None):
            raise TimeoutError()

        self.go(self.one_page(job("A")), link_opener=down)
        item = json.loads(self.paths.jobs.read_text(encoding="utf-8"))["items"][0]
        self.assertEqual(item["sourceUrl"], source_url("A"))
        self.assertIsNone(cache_mod.load(self.paths.cache)["A"]["linkCheckedAt"])

    def test_link_checks_are_2s_apart(self):
        self.go(self.one_page(job("A"), job("B"), job("C")))
        self.assertEqual(self.sleeps.count(2.0), 2)

    def test_unchanged_items_keep_file_bytes(self):
        self.go(self.one_page(job("A")))
        before = self.paths.jobs.read_bytes()
        stats = self.go(self.one_page(job("A")), now=NOW + timedelta(hours=2))
        self.assertFalse(stats["wrote"])
        self.assertEqual(self.paths.jobs.read_bytes(), before)

    def test_heartbeat_rewrites_after_20h(self):
        self.go(self.one_page(job("A")))
        stats = self.go(self.one_page(job("A")), now=NOW + timedelta(hours=21))
        self.assertTrue(stats["wrote"])
        data = json.loads(self.paths.jobs.read_text(encoding="utf-8"))
        self.assertEqual(data["generatedAt"], (NOW + timedelta(hours=21)).isoformat(timespec="seconds"))
        self.assertTrue(data["generatedAt"].endswith("+09:00"))

    def test_changed_items_write(self):
        self.go(self.one_page(job("A")))
        stats = self.go(self.one_page(job("A"), job("B")), now=NOW + timedelta(hours=1))
        self.assertTrue(stats["wrote"])

    def test_file_shape(self):
        self.go(self.one_page(job("A")))
        data = json.loads(self.paths.jobs.read_text(encoding="utf-8"))
        self.assertEqual(list(data), ["schemaVersion", "generatedAt", "count", "items"])
        self.assertEqual(data["schemaVersion"], 1)


if __name__ == "__main__":
    unittest.main()
