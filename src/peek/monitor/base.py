from abc import ABC, abstractmethod
from peek.models import Target, CheckResult


class Monitor(ABC):
    @abstractmethod
    async def check(self, target: Target, timeout: int) -> CheckResult:
        pass
