from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, Dict
from enum import Enum


class CheckType(str, Enum):
    PING = "ping"
    TCP = "tcp"
    HTTP = "http"
    DNS = "dns"


class Status(str, Enum):
    UP = "up"
    DOWN = "down"
    UNKNOWN = "unknown"


class IconStyle(str, Enum):
    BASIC = "basic"
    NERD_FONT = "nerd_font"
    EMOJI = "emoji"


class Icon(str, Enum):
    MONITOR = "monitor"
    GROUP = "group"
    UP = "up"
    DOWN = "down"
    UNKNOWN = "unknown"
    SPINNER = "spinner"


def get_icon(style: IconStyle, icon: Icon) -> str:
    return ICON_MAPS.get(style, ICON_MAPS[IconStyle.BASIC]).get(icon, "?")


_nerd_font_codepoints = {
    Icon.MONITOR: 0xF0430,
    Icon.GROUP: 0xEF09,
    Icon.UP: 0xF058,
    Icon.DOWN: 0xF530,
    Icon.UNKNOWN: 0xF059,
    Icon.SPINNER: 0xEE06,
}

_nerd_font_spinner_frames = [
    0xEE06,
    0xEE07,
    0xEE08,
    0xEE09,
    0xEE0A,
    0xEE0B,
]

_emoji_codepoints = {
    Icon.MONITOR: 0x1F5A1,
    Icon.GROUP: 0x1F4C1,
    Icon.UP: 0x2705,
    Icon.DOWN: 0x274C,
    Icon.UNKNOWN: 0x2753,
}

_emoji_spinner_frames = [0x1F319, 0x1F312, 0x1F313, 0x1F314, 0x1F315]

ICON_MAPS = {
    IconStyle.BASIC: {
        Icon.MONITOR: "[M]",
        Icon.GROUP: "[G]",
        Icon.UP: "[+]",
        Icon.DOWN: "[x]",
        Icon.UNKNOWN: "[?]",
        Icon.SPINNER: "|/-\\",
    },
    IconStyle.NERD_FONT: {
        Icon.MONITOR: chr(_nerd_font_codepoints[Icon.MONITOR]),
        Icon.GROUP: chr(_nerd_font_codepoints[Icon.GROUP]),
        Icon.UP: chr(_nerd_font_codepoints[Icon.UP]),
        Icon.DOWN: chr(_nerd_font_codepoints[Icon.DOWN]),
        Icon.UNKNOWN: chr(_nerd_font_codepoints[Icon.UNKNOWN]),
        Icon.SPINNER: "".join(chr(c) for c in _nerd_font_spinner_frames),
    },
    IconStyle.EMOJI: {
        Icon.MONITOR: chr(_emoji_codepoints[Icon.MONITOR]),
        Icon.GROUP: chr(_emoji_codepoints[Icon.GROUP]),
        Icon.UP: chr(_emoji_codepoints[Icon.UP]),
        Icon.DOWN: chr(_emoji_codepoints[Icon.DOWN]),
        Icon.UNKNOWN: chr(_emoji_codepoints[Icon.UNKNOWN]),
        Icon.SPINNER: "".join(chr(c) for c in _emoji_spinner_frames),
    },
}


@dataclass
class Config:
    interval: int = 30
    timeout: int = 2
    history_days: int = 30
    icon_style: IconStyle = IconStyle.NERD_FONT
    use_color: bool = True


@dataclass
class Group:
    id: str
    name: str
    icon: str = "📁"


@dataclass
class Target:
    name: str
    host: str
    type: CheckType
    group: Optional[str] = None
    icon: str = "📡"
    port: Optional[int] = None
    url: Optional[str] = None
    expected_status: int = 200
    resolve: Optional[str] = None
    method: Optional[str] = None
    headers: Optional[Dict[str, Any]] = None


@dataclass
class CheckResult:
    success: bool
    latency_ms: Optional[float] = None
    status_code: Optional[int] = None
    resolved_ip: Optional[str] = None
    error: Optional[str] = None


@dataclass
class TargetStatus:
    target: Target
    status: Status = Status.UNKNOWN
    last_check: Optional[datetime] = None
    last_result: Optional[CheckResult] = None
    uptime_percent: float = 100.0


@dataclass
class AppState:
    config: Config
    groups: list[Group] = field(default_factory=list)
    targets: list[Target] = field(default_factory=list)
    target_statuses: dict[str, TargetStatus] = field(default_factory=dict)
