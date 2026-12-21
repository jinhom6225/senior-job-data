# senior-job-data

시니어 구인 공고 데이터를 모아 공개 JSON 한 개로 내보내는 저장소입니다. "어르신 일자리 알리미" 앱이 이 파일을 읽습니다. 앱에는 API 키가 들어가지 않습니다.

비공식 데이터입니다. 공공기관이 만든 것이 아니며, 아래 출처의 공개 정보를 가공했습니다.

## 공개 파일

https://jinhom6225.github.io/senior-job-data/jobs_v1.json

(GitHub Pages, main 브랜치 `/docs`)

### 봉투(envelope)

| 키 | 뜻 |
| --- | --- |
| `schemaVersion` | 형식 버전 (현재 1) |
| `generatedAt` | 만든 시각 (Asia/Seoul, ISO 8601) |
| `count` | `items` 개수 |
| `items` | 공고 목록 |

### 공고(item) 필드 13개

| 키 | 뜻 |
| --- | --- |
| `id` | 공고 번호 |
| `title` | 제목 |
| `company` | 회사 이름 |
| `region` | `{sido, sigungu}`; 지역을 못 찾으면 `null` (앱은 알리지 않음) |
| `regionSource` | `"api"` 또는 `"title"`(제목에서 찾은 지역) 또는 `null` |
| `startDate` | 등록일 (YYYY-MM-DD) |
| `endDate` | 마감일 (YYYY-MM-DD) |
| `tags` | 분류 태그 목록 |
| `employmentType` | 고용 형태 |
| `headcount` | 모집 인원 |
| `target` | 우대·대상 |
| `phone` | 전화번호 (담당자 이름은 싣지 않음) |
| `sourceUrl` | 원문 주소; 원문이 내려갔으면 `null` |

마감된 공고는 파일에서 빠집니다. 진행 중 = `endDate`가 오늘(Asia/Seoul) 이후이고 마감 표시가 아닌 공고, 수집 범위는 등록 90일 이내입니다.

## 실행 방식

- `.github/workflows/build-jobs.yml`이 하루 3번(한국 시각 06:17, 12:17, 18:17) 돌고 `python -I scripts/build_jobs.py`로 파일을 만듭니다. 단위 테스트가 먼저 돌고, 바뀐 경우만 `docs/jobs_v1.json`과 `cache/details_v1.json`을 커밋합니다.
- 안전장치(guard): 결과가 0건이거나 직전 개수의 30% 미만이면 이전 파일을 그대로 두고 실행을 실패 처리합니다. 수집 도중 API 오류가 나도 일부만 담은 파일로 덮어쓰지 않습니다.
- 원문 링크 규칙: 원문 페이지가 오류 문구("일시적인 문제가 발생")나 404/410이면 오류로 세고, 2번 연속일 때만 `sourceUrl`을 `null`로 바꿉니다. 네트워크 오류·5xx는 "모름"으로 두고 다음 실행에서 다시 확인합니다.
- 링크 확인 상한: 한 번에 최대 60건만 확인합니다(오류 1회 → 한 번도 안 확인 → 오래된 순). 연속 5건이 "모름"이면 그 실행의 링크 확인을 멈춥니다. 확인하지 못한 공고는 이전 상태를 그대로 둡니다.
- 심장박동: 공고가 안 바뀌어도 이전 `generatedAt`이 20시간보다 오래되면 파일을 새로 씁니다. 앱은 48시간이 지나면 오래됨 안내를 보여 주기 때문입니다.
- 텔레그램 알림: 실패는 항상, 성공은 06:17 실행과 수동 실행에서만 보냅니다. 텔레그램 secret이 없으면 경고만 남기고 실패하지 않습니다.
- `.github/workflows/keepalive.yml`이 매주 월요일 `build-jobs.yml`과 `keepalive.yml`을 다시 켜서 60일 비활동 정지를 막습니다.

## 출처

- https://www.data.go.kr/data/15015153/openapi.do (구인 공고 OpenAPI)
- https://www.work24.go.kr (공고 원문)
- https://www.kordi.or.kr

## 저장소 secret (저장소 관리자가 직접 추가, 값은 이 저장소에 적지 않음)

Settings > Secrets and variables > Actions:

1. `DATA_GO_KR_API_KEY`
2. `TELEGRAM_BOT_TOKEN`
3. `TELEGRAM_CHAT_ID`

## 로컬 실행

```
python -I -m unittest discover -s tests -v
DATA_GO_KR_API_KEY=... python -I scripts/build_jobs.py --verbose
```
# senior-job-data
