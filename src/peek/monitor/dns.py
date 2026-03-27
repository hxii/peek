import socket
import asyncio
import time
from .base import Monitor
from peek.models import Target, CheckResult


class DNSMonitor(Monitor):
    async def check(self, target: Target, timeout: int) -> CheckResult:
        resolve_to = target.resolve or target.host
        start_time = time.time()

        try:
            resolved_ip = await asyncio.wait_for(
                asyncio.to_thread(socket.gethostbyname, resolve_to), timeout=timeout
            )
            latency_ms = (time.time() - start_time) * 1000
            return CheckResult(
                success=True, latency_ms=round(latency_ms, 1), resolved_ip=resolved_ip
            )
        except asyncio.TimeoutError:
            return CheckResult(success=False, error="Timeout")
        except socket.gaierror as e:
            return CheckResult(success=False, error=f"DNS: {e}")
        except Exception as e:
            return CheckResult(success=False, error=str(e))
