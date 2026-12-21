# data/

Fixed inputs for the job list builder. Both files are generated or copied once and
committed; the daily job only reads them.

## regions_v1.json

```json
{
  "schemaVersion": 1,
  "source": "...",
  "sidoAliases": {"경기도": "경기", "서울특별시": "서울", "...": "..."},
  "regions": [
    {"sido": "서울", "sigungu": "서초구", "aliases": ["서초구"]},
    {"sido": "경기", "sigungu": "김포시", "aliases": ["김포시", "김포"]},
    {"sido": "경기", "sigungu": "고양시 덕양구", "aliases": ["고양시 덕양구", "덕양구", "고양시", "고양"]}
  ],
  "ambiguous": ["중구", "동구", "서구", "남구", "북구", "강서구", "고성군", "고성", "광주", "광주시"]
}
```

- **Source (decided 2026-12-21):** 행정표준코드관리시스템 (https://www.code.go.kr)
  "법정동코드 전체자료", downloaded 2026-12-21, rows with 폐지여부 = 존재 at 시군구 level.
  The extracted rows are kept in `tools/bjd_sigungu_2026-12-21.tsv`, and
  `tools/make_regions.py` builds this file from them.
  - Option 1 (the 15057083 code API, `B552474/OdsnCodeInquiryService2/getOdsnAreaCodeInquiryList2`)
    was tried twice on 2026-12-21 (`paramType=A`, and `paramType=B&contRegnStr1=서울`). Both
    calls returned HTTP 403 `SERVICE_KEY_IS_NOT_REGISTERED_ERROR`: this key is not approved
    for that API. So we used option 2 (the legal-dong code list), as controller ruling R3 allows.
- **Cross-check:** we fetched 40 live `getJobList` pages (4,000 postings, frDd 2026-04 to 2026-12-18)
  on 2026-12-21. All 108 distinct non-empty `workPlcNm` values map to a region
  (`tools/observed_workplcnm_2026-12-21.tsv`). Only recent postings carry `workPlcNm`:
  211 of the 4,000 had a value, and all 211 are in the 362 active postings.
- **Regions:** 256. Each one is a 시군구, or the 일반구 of a 시 that has 구
  (`"고양시 덕양구"`, not `"고양시"`). The list is in picker order (서울, 부산, 대구, 인천,
  전남광주, 대전, 울산, 세종, 경기, 강원, 충북, 충남, 전북, 경북, 경남, 제주); inside each
  시도 it follows legal-code order.
- **시도 names** use the API's short forms: 서울 부산 대구 인천 전남광주 대전 울산 세종 경기
  강원 충북 충남 전북 경북 경남 제주.
- **2026 changes included:** 인천 제물포구·영종구·서해구·검단구 (중구/동구/서구 retired,
  2026-07). 전남광주통합특별시 = the old 광주광역시 5 구 + 전라남도 22 시군 (27). 경기
  화성시 만세구·효행구·병점구·동탄구. 대구 군위군 (2023).
- **세종** has no 시군구 in the legal code. The region is `{"sido":"세종","sigungu":"세종시"}`,
  and the API writes just `"세종"`.

### Aliases (for finding a region in a title)
- the full name; for a single 시/군, also the name without 시/군 if at least 2 characters
  remain (`김포시` → `김포`, `옹진군` → `옹진`). 구 names are never shortened.
- for `"X시 Y구"`: `Y구`, `X시`, `X` (so `고양` matches all three 고양 구, and a title
  with only `고양` gives no single region).
- 세종: only `세종시`. Plain `세종` is left out because it shows up in other names
  (세종대로 is in Seoul, and so on).

### ambiguous
An alias here counts only if the same title also has that region's 시도 short name
(e.g. `서울 중구`). The list = the brief's list + every alias that appears in two or more
시도 (2026-12-21: no extra ones) + `광주`/`광주시`. The last two were added by hand:
경기 광주시's aliases would otherwise catch titles like "광주 광산구 …", which mean the old
광주광역시 (now 전남광주).

### sidoAliases and the normalize rule (`workPlcNm` → region)
The API mostly writes the short 시도 name, but it wrote `"경기도 화성시 동탄구"` and
`"경기도 화성시 효행구"` for the new 화성 구. `sidoAliases` maps official and old names to the
short form. It is only for the **first token of `workPlcNm`**, never for titles.
Reference implementation: `normalize()` in `tools/make_regions.py`.
1. Split on whitespace. If there are no tokens, return `null`.
2. Map the first token through `sidoAliases` (if it is not there, use it as is).
3. Join the remaining tokens with one space to get the sigungu. Return the region whose
   `(sido, sigungu)` matches exactly.
4. If nothing remains after the first token and that 시도 has exactly one region (세종),
   return that region.
5. Otherwise return `null`. A missing `<workPlcNm>` element counts the same as an empty one:
   the API leaves the element out instead of sending it empty.

### Regenerate / re-check
```sh
python3 -I tools/make_regions.py --observed tools/observed_workplcnm_2026-12-21.tsv   # offline
DATA_GO_KR_API_KEY="$(cat ~/.config/data_go_kr_key)" python3 -I tools/make_regions.py --live 40
```
The script exits 1 and lists the values if any observed `workPlcNm` does not map.

## employment_types.json

`emplymShp` code → name. The `emplymShpNm` field only repeats the code, so we need this map.
- Source: the API's own spec on https://www.data.go.kr/data/15015153/openapi.do (response
  field `emplymShp`: "CM0101 : 정규직 CM0102 : 계약직 CM0103 : 시간제일자리 CM0104 : 일당직
  CM0105 : 기타"), read 2026-12-21. The 15057083 code API is not approved for this key (see
  above), and its spec only has area and organization code operations.
- Seen in 4,000 postings on 2026-12-21: CM0105 = 3,293, CM0103 = 707.
