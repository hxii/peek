import asyncio
import time
from .base import Monitor
from peek.models import Target, CheckResult


class TCPMonitor(Monitor):
    async def check(self, target: Target, timeout: int) -> CheckResult:
        if not target.port:
            return CheckResult(success=False, error="Port required for TCP check")

        start_time = time.time()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(target.host, target.port), timeout=timeout
            )
            latency_ms = (time.time() - start_time) * 1000
            writer.close()
            await writer.wait_closed()
            return CheckResult(success=True, latency_ms=round(latency_ms, 1))
        except asyncio.TimeoutError:
            return CheckResult(success=False, error="Timeout")
        except ConnectionRefusedError:
            return CheckResult(success=False, error="Connection refused")
        except Exception as e:
            return CheckResult(success=False, error=str(e))
