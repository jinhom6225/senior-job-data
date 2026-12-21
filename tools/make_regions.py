"""One-off generator for data/regions_v1.json (어르신 일자리 알리미, senior-job-data).

Source: 행정표준코드관리시스템 (code.go.kr) "법정동코드 전체자료" — the current
(폐지여부 == 존재) 시군구 rows, extracted once into tools/bjd_sigungu_2026-12-21.tsv.
The 15057083 code API was not usable for this key (see data/README.md).

Usage (Python 3.12 stdlib only, run with -I):
  # 1) (once) extract the current 시군구 rows from the downloaded zip/txt
  python3 -I tools/make_regions.py --bjd "법정동코드 전체자료.zip"
  # 2) build data/regions_v1.json and check observed workPlcNm values
  python3 -I tools/make_regions.py --observed tools/observed_workplcnm_2026-12-21.tsv
  # 3) optional: collect fresh workPlcNm values from N live list pages and check them
  DATA_GO_KR_API_KEY="$(cat ~/.config/data_go_kr_key)" python3 -I tools/make_regions.py --live 40

Every run also checks the workPlcNm values in tests/fixtures/list_*.xml.
Exit code 1 when any observed non-empty workPlcNm does not map to a region.
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SIGUNGU_TSV = ROOT / "tools" / "bjd_sigungu_2026-12-21.tsv"
OBSERVED_TSV = ROOT / "tools" / "observed_workplcnm_2026-12-21.tsv"
OUT_JSON = ROOT / "data" / "regions_v1.json"
FIXTURES = ROOT / "tests" / "fixtures"

LIST_URL = "https://apis.data.go.kr/B552474/SenuriService/getJobList"
USER_AGENT = "senior-job-data/1.0"

SOURCE = (
    "code.go.kr 법정동코드 전체자료 (현존 시군구, downloaded 2026-12-21) "
    "cross-checked with SenuriService getJobList workPlcNm values"
)

# Official 시도 name -> the short form the API uses in workPlcNm ("서울", "경기", "전남광주").
# Order = order of regions in the output (picker order).
SIDO_SHORT = {
    "서울특별시": "서울",
    "부산광역시": "부산",
    "대구광역시": "대구",
    "인천광역시": "인천",
    "전남광주통합특별시": "전남광주",
    "대전광역시": "대전",
    "울산광역시": "울산",
    "세종특별자치시": "세종",
    "경기도": "경기",
    "강원특별자치도": "강원",
    "충청북도": "충북",
    "충청남도": "충남",
    "전북특별자치도": "전북",
    "경상북도": "경북",
    "경상남도": "경남",
    "제주특별자치도": "제주",
}

# Extra spellings seen (or plausible) as the FIRST token of workPlcNm.
# e.g. the API wrote "경기도 화성시 동탄구" for the 2026 화성시 구 postings.
OLD_SIDO_NAMES = {
    "강원도": "강원",
    "전라북도": "전북",
    "전라남도": "전남광주",
    "광주광역시": "전남광주",
    "전남": "전남광주",
    "광주": "전남광주",
    "제주도": "제주",
}

# Seen in the brief; kept even if the computed set changes.
BASE_AMBIGUOUS = ["중구", "동구", "서구", "남구", "북구", "강서구", "고성군", "고성"]
# 경기 광주시: titles like "광주 광산구 ..." mean the old 광주광역시 (now 전남광주),
# so "광주"/"광주시" only count when the title also says "경기".
MANUAL_AMBIGUOUS = ["광주", "광주시"]

# 세종 has no 시군구 in the legal code; the API writes just "세종".
SEJONG_SIGUNGU = "세종시"


# ---------------------------------------------------------------- extraction
def read_bjd_text(path: pathlib.Path) -> str:
    raw = path.read_bytes()
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            raw = z.read(z.infolist()[0])
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"cannot decode {path}")


def extract_sigungu(text: str) -> list[tuple[str, str]]:
    """Current (존재) rows at 시군구 level (code ends with 00000), plus 세종."""
    rows = []
    for line in text.splitlines()[1:]:
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) < 3 or parts[2] != "존재":
            continue
        code, name = parts[0], " ".join(parts[1].split())
        if len(code) != 10 or code[5:] != "00000":
            continue
        if code[2:5] == "000":
            continue  # 시도 row; 세종 has no 시도-only row, only 3611000000 (kept)
        rows.append((code, name))
    return rows


# ---------------------------------------------------------------- building
def short_name(word: str) -> str | None:
    """'김포시' -> '김포', '옹진군' -> '옹진'; 구 names are not shortened."""
    if word[-1] in "시군" and len(word) - 1 >= 2:
        return word[:-1]
    return None


def aliases_for(sigungu: str) -> list[str]:
    words = sigungu.split()
    out = [sigungu]
    if len(words) == 1:
        s = short_name(words[0])
        if s:
            out.append(s)
    else:  # "고양시 덕양구" -> 덕양구, 고양시, 고양
        city, gu = words[0], words[-1]
        out += [gu, city]
        s = short_name(city)
        if s:
            out.append(s)
    seen: list[str] = []
    for a in out:
        if a not in seen:
            seen.append(a)
    return seen


def build_regions(rows: list[tuple[str, str]]) -> list[dict]:
    names = {name for _, name in rows}
    parents = {n.rsplit(" ", 1)[0] for n in names if len(n.split()) == 3}
    by_sido: dict[str, list[dict]] = collections.defaultdict(list)
    for code, name in sorted(rows):
        words = name.split()
        sido_full = words[0]
        if sido_full not in SIDO_SHORT:
            raise SystemExit(f"unknown 시도 in source: {name}")
        sido = SIDO_SHORT[sido_full]
        if name in parents:
            continue  # 시 that has 일반구: the 구 rows are the regions
        if len(words) == 1:
            sigungu = SEJONG_SIGUNGU
            aliases = [SEJONG_SIGUNGU]
        else:
            sigungu = " ".join(words[1:])
            aliases = aliases_for(sigungu)
        by_sido[sido].append({"sido": sido, "sigungu": sigungu, "aliases": aliases})
    regions = []
    for sido in SIDO_SHORT.values():
        regions += by_sido.get(sido, [])
    return regions


def compute_ambiguous(regions: list[dict]) -> list[str]:
    sidos_of: dict[str, set[str]] = collections.defaultdict(set)
    for r in regions:
        for a in r["aliases"]:
            sidos_of[a].add(r["sido"])
    computed = {a for a, s in sidos_of.items() if len(s) > 1}
    ordered = list(BASE_AMBIGUOUS)
    for a in sorted(computed | set(MANUAL_AMBIGUOUS)):
        if a not in ordered:
            ordered.append(a)
    return ordered


def sido_aliases() -> dict[str, str]:
    out = {full: short for full, short in SIDO_SHORT.items()}
    out.update(OLD_SIDO_NAMES)
    return out


def build_table(rows: list[tuple[str, str]]) -> dict:
    regions = build_regions(rows)
    return {
        "schemaVersion": 1,
        "source": SOURCE,
        "sidoAliases": sido_aliases(),
        "regions": regions,
        "ambiguous": compute_ambiguous(regions),
    }


# ---------------------------------------------------------------- reference normalize
def normalize(table: dict, work_plc_nm: str) -> tuple[str, str] | None:
    """Reference rule for workPlcNm -> (sido, sigungu); Phase 1 must match it.

    1. split on whitespace; empty -> None
    2. first token -> sido via sidoAliases (else as-is)
    3. rest joined by one space = sigungu; exact (sido, sigungu) match
    4. no rest and the sido has exactly one region (세종) -> that region
    """
    words = work_plc_nm.split()
    if not words:
        return None
    sido = table["sidoAliases"].get(words[0], words[0])
    rest = " ".join(words[1:])
    in_sido = [r for r in table["regions"] if r["sido"] == sido]
    if not rest:
        return (sido, in_sido[0]["sigungu"]) if len(in_sido) == 1 else None
    for r in in_sido:
        if r["sigungu"] == rest:
            return (sido, rest)
    return None


# ---------------------------------------------------------------- observed values
def values_from_xml(text: str) -> collections.Counter:
    root = ET.fromstring(text)
    code = root.findtext(".//resultCode")
    if code != "00":
        raise ValueError(f"resultCode={code}")
    return collections.Counter((i.findtext("workPlcNm") or "").strip() for i in root.iter("item"))


def values_from_file(path: pathlib.Path) -> collections.Counter:
    text = path.read_text(encoding="utf-8")
    if text.lstrip().startswith("<"):
        return values_from_xml(text)
    counts: collections.Counter = collections.Counter()
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        value, _, n = line.partition("\t")
        counts[value.strip()] += int(n or 1)
    return counts


def redact(text: str, key: str) -> str:
    for k in {key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)}:
        text = text.replace(k, "***")
    return text


def fetch_live(pages: int) -> collections.Counter:
    key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not key:
        raise SystemExit("DATA_GO_KR_API_KEY is not set")
    counts: collections.Counter = collections.Counter()
    for page in range(1, pages + 1):
        query = urllib.parse.urlencode({"serviceKey": key, "numOfRows": "100", "pageNo": str(page)})
        req = urllib.request.Request(f"{LIST_URL}?{query}", headers={"User-Agent": USER_AGENT})
        counts += values_from_xml(fetch_with_retry(req, page, key))
        time.sleep(1.2)
    return counts


def fetch_with_retry(req: urllib.request.Request, page: int, key: str, tries: int = 3) -> str:
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError) as e:
            msg = redact(f"page {page} try {attempt}: {type(e).__name__}: {e}", key)
            if attempt == tries:
                raise SystemExit(msg)
            print(msg, file=sys.stderr)
            time.sleep(2.0 * attempt)
    raise AssertionError("unreachable")


def write_observed(counts: collections.Counter, path: pathlib.Path) -> None:
    lines = ["# workPlcNm\tcount (non-empty values from SenuriService getJobList)"]
    lines += [f"{v}\t{n}" for v, n in sorted(counts.items()) if v]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def check(table: dict, counts: collections.Counter) -> list[str]:
    return sorted(v for v in counts if v and normalize(table, v) is None)


# ---------------------------------------------------------------- main
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bjd", type=pathlib.Path, help="code.go.kr 법정동코드 전체자료 download (zip or txt) to extract once")
    ap.add_argument("--observed", type=pathlib.Path, action="append", default=[],
                    help="XML list page or value<TAB>count file (repeatable)")
    ap.add_argument("--live", type=int, default=0, help="fetch N live list pages and save observed values")
    args = ap.parse_args(argv)

    if args.bjd:
        rows = extract_sigungu(read_bjd_text(args.bjd))
        SIGUNGU_TSV.write_text(
            "# code\tname (code.go.kr 법정동코드 전체자료, 존재, 시군구 level)\n"
            + "".join(f"{c}\t{n}\n" for c, n in rows), encoding="utf-8")
        print(f"extracted {len(rows)} rows -> {SIGUNGU_TSV.relative_to(ROOT)}")

    rows = [tuple(l.split("\t", 1)) for l in SIGUNGU_TSV.read_text(encoding="utf-8").splitlines()
            if l and not l.startswith("#")]
    table = build_table(rows)  # type: ignore[arg-type]
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON.relative_to(ROOT)}: {len(table['regions'])} regions, "
          f"{len(table['ambiguous'])} ambiguous aliases")

    counts: collections.Counter = collections.Counter()
    for f in sorted(FIXTURES.glob("list_*.xml")):
        counts += values_from_file(f)
    for f in args.observed:
        counts += values_from_file(f)
    if args.live:
        live = fetch_live(args.live)
        write_observed(live, OBSERVED_TSV)
        print(f"saved {sum(1 for v in live if v)} live values -> {OBSERVED_TSV.relative_to(ROOT)}")
        counts += live

    non_empty = {v: n for v, n in counts.items() if v}
    missing = check(table, counts)
    print(f"checked {len(non_empty)} distinct non-empty workPlcNm values "
          f"({sum(non_empty.values())} items, {counts.get('', 0)} empty)")
    if missing:
        print("UNMAPPED workPlcNm values:")
        for v in missing:
            print(f"  {v!r} x{counts[v]}")
        return 1
    print("all observed workPlcNm values map to a region")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
