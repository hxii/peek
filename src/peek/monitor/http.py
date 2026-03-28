import urllib.request
import urllib.error
import asyncio
import time
from .base import Monitor
from peek.models import Target, CheckResult


class HTTPMonitor(Monitor):
    async def check(self, target: Target, timeout: int) -> CheckResult:
        url = target.url or f"http://{target.host}"
        if not url:
            return CheckResult(
                success=False, error="URL or host required for HTTP check"
            )

        start_time = time.time()
        try:
            req = urllib.request.Request(url, method=target.method or "HEAD")

            def do_request() -> tuple[int, str | None]:
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        return resp.getcode(), None
                except urllib.error.HTTPError as e:
                    return e.code, str(e)

            status_code, error = await asyncio.wait_for(
                asyncio.to_thread(do_request), timeout=timeout
            )
            latency_ms = (time.time() - start_time) * 1000

            if status_code == target.expected_status:
                return CheckResult(
                    success=True,
                    latency_ms=round(latency_ms, 1),
                    status_code=status_code,
                )
            else:
                return CheckResult(
                    success=False,
                    latency_ms=round(latency_ms, 1),
                    status_code=status_code,
                    error=error or f"Status {status_code}",
                )
        except asyncio.TimeoutError:
            return CheckResult(success=False, error="Timeout")
        except urllib.error.URLError as e:
            return CheckResult(success=False, error=str(e.reason))
        except Exception as e:
            return CheckResult(success=False, error=str(e))
