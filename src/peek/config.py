import os
import yaml
from pathlib import Path
from typing import Optional
from .models import Config, Group, Target, CheckType, IconStyle


def get_default_config_path() -> Path:
    xdg_config = os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
    return Path(xdg_config) / "peek" / "config.yaml"


def load_config(
    config_path: Optional[Path] = None,
    cli_overrides: Optional[dict] = None,
) -> tuple[Config, list[Group], list[Target], Optional[str]]:
    if config_path is None:
        config_path = get_default_config_path()

    if not config_path.exists():
        config_path = Path.home() / ".peek" / "config.yaml"

    if not config_path.exists():
        config, groups, targets = Config(), [], []
        config_path.write_text(yaml.dump(Config))
    else:
        with open(config_path) as f:
            data = yaml.safe_load(f) or {}

        peek_config = data.get("peek", {})
        icon_style_str = peek_config.get("icon_style", "nerd_font")
        no_color_override = peek_config.get("no_color")

        use_color = True
        if "NO_COLOR" in os.environ:
            use_color = False
        if no_color_override is not None:
            use_color = not no_color_override

        config = Config(
            interval=peek_config.get("interval", 60),
            timeout=peek_config.get("timeout", 2),
            history_days=peek_config.get("history_days", 30),
            icon_style=IconStyle(icon_style_str),
            use_color=use_color,
        )

        groups: list[Group] = []
        for g in data.get("groups", []):
            groups.append(
                Group(
                    id=g["id"],
                    name=g.get("name", g["id"]),
                    icon=g.get("icon", "📁"),
                )
            )

    targets: list[Target] = []
    for t in data.get("targets", []):
        group_id = t.get("group")
        group_obj = next((g for g in groups if g.id == group_id), None)
        default_icon = group_obj.icon if group_obj else "📡"

        targets.append(
            Target(
                name=t["name"],
                host=t["host"],
                type=CheckType(t["type"]),
                group=group_id,
                icon=t.get("icon", default_icon),
                port=t.get("port"),
                url=t.get("url"),
                expected_status=t.get("expected_status", 200),
                resolve=t.get("resolve"),
            )
        )

    if cli_overrides is None:
        cli_overrides = {}

    env_overrides = {
        "interval": (
            int(os.environ["PEEK_INTERVAL"]) if "PEEK_INTERVAL" in os.environ else None
        ),
        "timeout": (
            int(os.environ["PEEK_TIMEOUT"]) if "PEEK_TIMEOUT" in os.environ else None
        ),
        "filter_group": os.environ.get("PEEK_GROUP"),
        "icon_style": os.environ.get("PEEK_ICON_STYLE"),
    }

    merged = {**env_overrides, **cli_overrides}
    merged = {k: v for k, v in merged.items() if v is not None}

    if "interval" in merged:
        config.interval = int(merged["interval"])
    if "timeout" in merged:
        config.timeout = int(merged["timeout"])
    if "icon_style" in merged:
        config.icon_style = IconStyle(str(merged["icon_style"]))
    if "no_color" in merged:
        config.use_color = not bool(merged["no_color"])
    if "use_color" in merged:
        config.use_color = bool(merged["use_color"])

    filter_group: Optional[str] = None
    if "filter_group" in merged and merged["filter_group"]:
        filter_group = str(merged["filter_group"])

    return config, groups, targets, filter_group
