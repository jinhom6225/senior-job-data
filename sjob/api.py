"""Client for the data.go.kr SenuriService job API (15015153). Never leaks the key."""
import http.client
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://apis.data.go.kr/B552474/SenuriService"
USER_AGENT = "senior-job-data/1.0"
TIMEOUT_SECONDS = 60
RETRY_SLEEPS = (2.0, 4.0)
CALL_GAP_SECONDS = 1.0


class ApiError(Exception):
    pass


def redact(text: str, key: str) -> str:
    """Replace the key in raw, percent-quoted and quote_plus forms with ***."""
    if not key:
        return text
    forms = {key, urllib.parse.quote(key), urllib.parse.quote(key, safe=""),
             urllib.parse.quote_plus(key), urllib.parse.quote_plus(key, safe="")}
    for form in sorted(forms, key=len, reverse=True):
        text = text.replace(form, "***")
    return text


class ApiClient:
    def __init__(self, key: str, opener=urllib.request.urlopen, sleep=time.sleep):
        self._key = key
        self._opener = opener
        self._sleep = sleep
        self._called = False

    def list_page(self, page: int, rows: int = 100) -> str:
        return self._get("getJobList", {"numOfRows": str(rows), "pageNo": str(page)})

    def detail(self, job_id: str) -> str:
        return self._get("getJobInfo", {"id": job_id})

    def _get(self, operation: str, params: dict[str, str]) -> str:
        if self._called:
            self._sleep(CALL_GAP_SECONDS)
        self._called = True
        query = urllib.parse.urlencode({"serviceKey": self._key, **params})
        request = urllib.request.Request(f"{BASE_URL}/{operation}?{query}",
                                         headers={"User-Agent": USER_AGENT})
        last = "unknown error"
        for attempt in range(len(RETRY_SLEEPS) + 1):
            if attempt:
                self._sleep(RETRY_SLEEPS[attempt - 1])
            try:
                return self._fetch(request)
            except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
                if isinstance(exc, urllib.error.HTTPError):
                    exc.close()
                last = f"{type(exc).__name__}: {exc}"
        raise ApiError(redact(f"{operation} failed after retries: {last}", self._key)) from None

    def _fetch(self, request) -> str:
        resp = self._opener(request, timeout=TIMEOUT_SECONDS)
        try:
            status = getattr(resp, "status", None) or resp.getcode()
            if status != 200:
                raise ValueError(f"HTTP {status}")
            return resp.read().decode("utf-8")
        finally:
            close = getattr(resp, "close", None)
            if close:
                close()
