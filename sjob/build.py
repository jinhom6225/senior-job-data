"""Assemble the active job list from the list API, the details cache and link checks."""
import json
import pathlib
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sjob import cache as cache_mod
from sjob.links import check_link, source_url
from sjob.parse import parse_detail, parse_list, parse_total_count
from sjob.api import ApiError
from sjob.regions import RegionTable
from sjob.tags import tags_for

SCHEMA_VERSION = 1
MIN_KEEP_RATIO = 0.3
LINK_RECHECK = timedelta(days=3)
HEARTBEAT = timedelta(hours=20)
LINK_GAP_SECONDS = 2.0
ROWS = 100


class GuardError(Exception):
    pass


@dataclass(frozen=True)
class Paths:
    jobs: pathlib.Path
    cache: pathlib.Path
    regions: pathlib.Path
    employment: pathlib.Path


def _ymd(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except (TypeError, ValueError):
        return None


def _iso(value: str) -> str | None:
    d = _ymd(value)
    return d.isoformat() if d else None


def is_active(item: dict, today: date) -> bool:
    end = _ymd(item.get("toDd", ""))
    return end is not None and end >= today and item.get("deadline") != "마감"


def guard(new_count: int, prev_count: int | None) -> None:
    if new_count <= 0:
        raise GuardError("zero active items; keeping previous file")
    if prev_count and new_count < prev_count * MIN_KEEP_RATIO:
        raise GuardError(f"count dropped from {prev_count} to {new_count} (<30%); keeping previous file")


def _headcount(value) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def to_output_item(item: dict, detail: dict | None, link_ok: bool | None,
                   regions: RegionTable, employment: dict[str, str]) -> dict:
    """Public item. Reads only phone/headcount/target from detail; never the manager or representative."""
    detail = detail or {}
    title = item.get("recrtTitle", "")
    region = regions.normalize(item.get("workPlcNm", ""))
    source = "api" if region else None
    if region is None:
        region = regions.from_title(title)
        source = "title" if region else None
    return {
        "id": item["jobId"],
        "title": title,
        "company": item.get("oranNm", ""),
        "region": {"sido": region.sido, "sigungu": region.sigungu} if region else None,
        "regionSource": source,
        "startDate": _iso(item.get("frDd", "")),
        "endDate": _iso(item.get("toDd", "")),
        "tags": tags_for(title),
        "employmentType": employment.get(item.get("emplymShp", "")) or None,
        "headcount": _headcount(detail.get("clltPrnnum")),
        "target": (detail.get("etcItm") or "").strip() or None,
        "phone": (detail.get("clerkContt") or "").strip() or None,
        "sourceUrl": None if link_ok is False else source_url(item["jobId"]),
    }


def _fetch_active(client, today: date, days: int, max_pages: int, stats: dict) -> dict[str, dict]:
    cutoff = today - timedelta(days=days)
    found: dict[str, dict] = {}
    for page in range(1, max_pages + 1):
        xml = client.list_page(page, ROWS)
        rows = parse_list(xml)
        stats["pages"] = page
        if not rows:
            break
        stats["listed"] += len(rows)
        for row in rows:
            start = _ymd(row.get("frDd", ""))
            if row.get("jobId") and start and start >= cutoff and is_active(row, today):
                found.setdefault(row["jobId"], row)
        oldest = min((_ymd(r.get("frDd", "")) or today for r in rows), default=today)
        if oldest < cutoff or page * ROWS >= parse_total_count(xml):
            break
    return found


def _read_previous(path: pathlib.Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _refresh_details(client, active: dict, cache: dict, now_kst: datetime, stats: dict) -> None:
    stamp = now_kst.isoformat(timespec="seconds")
    for job_id in active:
        if job_id in cache:
            continue
        try:
            raw = parse_detail(client.detail(job_id))
        except ApiError:
            stats["detailErrors"] += 1
            continue  # not cached: retried next run
        raw = raw or {}
        stats["detailsFetched"] += 1
        cache[job_id] = {
            "phone": (raw.get("clerkContt") or "").strip() or None,
            "headcount": _headcount(raw.get("clltPrnnum")),
            "target": (raw.get("etcItm") or "").strip() or None,
            "linkOk": True, "linkCheckedAt": None, "detailFetchedAt": stamp,
        }


def _refresh_links(active: dict, cache: dict, now_kst: datetime, link_opener, sleep, stats: dict) -> None:
    called = False
    for job_id in active:
        entry = cache.get(job_id)
        if entry is None:
            continue
        checked = entry.get("linkCheckedAt")
        if checked and now_kst - datetime.fromisoformat(checked) < LINK_RECHECK:
            continue
        if called:
            sleep(LINK_GAP_SECONDS)
        called = True
        result = check_link(source_url(job_id), opener=link_opener)
        stats["linksChecked"] += 1
        if result is None:
            continue  # unknown: keep the cached answer, recheck next run
        entry["linkOk"] = result
        entry["linkCheckedAt"] = now_kst.isoformat(timespec="seconds")


def _needs_write(prev: dict | None, items: list[dict], now_kst: datetime) -> bool:
    if prev is None or prev.get("items") != items or prev.get("schemaVersion") != SCHEMA_VERSION:
        return True
    try:
        return now_kst - datetime.fromisoformat(prev["generatedAt"]) > HEARTBEAT
    except (KeyError, TypeError, ValueError):
        return True


def run(client, paths: Paths, today: date, now_kst: datetime, days: int = 90, max_pages: int = 30,
        link_opener=urllib.request.urlopen, sleep=time.sleep) -> dict:
    stats = {"pages": 0, "listed": 0, "active": 0, "detailsFetched": 0, "detailErrors": 0,
             "linksChecked": 0, "wrote": False}
    regions = RegionTable.load(paths.regions)
    employment = json.loads(pathlib.Path(paths.employment).read_text(encoding="utf-8"))
    prev = _read_previous(pathlib.Path(paths.jobs))

    active = _fetch_active(client, today, days, max_pages, stats)  # ApiError propagates: nothing written
    stats["active"] = len(active)
    guard(len(active), prev.get("count") if prev else None)

    old_cache = cache_mod.load(paths.cache)
    cache = {k: dict(v) for k, v in old_cache.items() if k in active}
    stats["pruned"] = len(old_cache) - sum(1 for k in old_cache if k in active)
    _refresh_details(client, active, cache, now_kst, stats)
    _refresh_links(active, cache, now_kst, link_opener, sleep, stats)

    items = []
    for job_id, row in active.items():
        entry = cache.get(job_id)
        detail = None if entry is None else {"clerkContt": entry["phone"], "clltPrnnum": entry["headcount"],
                                             "etcItm": entry["target"]}
        link_ok = True if entry is None else entry.get("linkOk", True)
        items.append(to_output_item(row, detail, link_ok, regions, employment))
    items.sort(key=lambda i: (_neg(i["startDate"]), i["id"]))

    stats["items"] = len(items)
    stats["linkFalse"] = sum(1 for i in items if i["sourceUrl"] is None)
    stats["regionSource"] = {k: sum(1 for i in items if i["regionSource"] == k) for k in ("api", "title")}
    stats["regionSource"]["null"] = sum(1 for i in items if i["regionSource"] is None)
    if cache != old_cache:
        cache_mod.save(paths.cache, cache)
    if _needs_write(prev, items, now_kst):
        doc = {"schemaVersion": SCHEMA_VERSION, "generatedAt": now_kst.isoformat(timespec="seconds"),
               "count": len(items), "items": items}
        cache_mod.write_atomic(paths.jobs, cache_mod.dumps_ordered(doc))
        stats["wrote"] = True
    return stats


def _neg(start: str | None) -> tuple:
    # descending startDate: invert each char so plain ascending sort works
    return tuple(-ord(c) for c in (start or ""))

