import asyncio
import time
from .base import Monitor
from peek.models import Target, CheckResult


class PingMonitor(Monitor):
    async def check(self, target: Target, timeout: int) -> CheckResult:
        start_time = time.time()
        try:
            proc = await asyncio.create_subprocess_exec(
                "ping",
                "-c",
                "1",
                "-W",
                str(timeout),
                target.host,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            latency_ms = (time.time() - start_time) * 1000

            if proc.returncode == 0:
                return CheckResult(success=True, latency_ms=round(latency_ms, 1))
            else:
                return CheckResult(
                    success=False,
                    latency_ms=round(latency_ms, 1),
                    error=stderr.decode().strip() or "No response",
                )
        except FileNotFoundError:
            return CheckResult(success=False, error="ping command not found")
        except Exception as e:
            return CheckResult(success=False, error=str(e))
