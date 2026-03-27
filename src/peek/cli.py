import argparse
from peek.tui.app import run as run_tui


def main() -> None:
    parser = argparse.ArgumentParser(description="Peek - Network monitoring dashboard")
    parser.add_argument("--config", "-c", type=str, help="Path to config file")
    parser.add_argument("--group", "-g", type=str, help="Filter by group")
    parser.add_argument("--interval", "-i", type=int, help="Check interval in seconds")
    parser.add_argument(
        "--timeout", "-t", type=int, help="Timeout per check in seconds"
    )
    parser.add_argument(
        "--icon-style",
        type=str,
        choices=["basic", "nerd_font", "emoji"],
        default="nerd_font",
        help="Icon style (default: nerd_font)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored output",
    )

    args = parser.parse_args()

    overrides = {}
    if args.group:
        overrides["filter_group"] = args.group
    if args.interval:
        overrides["interval"] = args.interval
    if args.timeout:
        overrides["timeout"] = args.timeout
    if args.icon_style:
        overrides["icon_style"] = args.icon_style
    if args.no_color:
        overrides["no_color"] = True

    config_path = args.config if args.config else None

    run_tui(config_path=config_path, cli_overrides=overrides)


if __name__ == "__main__":
    main()
