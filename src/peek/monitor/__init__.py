from .base import Monitor as Monitor
from .ping import PingMonitor
from .tcp import TCPMonitor
from .http import HTTPMonitor
from .dns import DNSMonitor
from peek.models import CheckType, Target, CheckResult

_monitors = {
    CheckType.PING: PingMonitor(),
    CheckType.TCP: TCPMonitor(),
    CheckType.HTTP: HTTPMonitor(),
    CheckType.DNS: DNSMonitor(),
}


async def check_target(target: Target, timeout: int) -> CheckResult:
    monitor = _monitors.get(target.type)
    if not monitor:
        return CheckResult(success=False, error=f"No monitor for {target.type}")
    return await monitor.check(target, timeout)
