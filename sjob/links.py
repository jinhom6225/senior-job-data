"""work24 source link: build it and check that the page is not the error page."""
import http.client
import urllib.error
import urllib.request

USER_AGENT = "senior-job-data/1.0"
ERROR_MARKER = "일시적인 문제가 발생"
TIMEOUT_SECONDS = 20
MAX_BODY_BYTES = 2_000_000
_BASE = "https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do"


def source_url(job_id: str) -> str:
    return f"{_BASE}?wantedAuthNo={job_id}&infoTypeCd=VALIDATION&infoTypeGroup=tb_workinfoworknet"


def check_link(url: str, opener=urllib.request.urlopen) -> bool | None:
    """False: the page is the error page or HTTP 404/410. True: page looks fine.
    None: unknown (network error, timeout, 5xx), so the caller keeps its old answer."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        resp = opener(request, timeout=TIMEOUT_SECONDS)
        try:
            body = resp.read(MAX_BODY_BYTES).decode("utf-8", errors="replace")
        finally:
            close = getattr(resp, "close", None)
            if close:
                close()
    except urllib.error.HTTPError as exc:
        exc.close()
        return False if exc.code in (404, 410) else None
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
        return None
    return ERROR_MARKER not in body
