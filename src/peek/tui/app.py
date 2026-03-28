import time
import threading
import asyncio
from datetime import datetime
from typing import Optional
from pathlib import Path

from textual.app import App, ComposeResult
from textual.widgets import DataTable, Static, Input
from textual.screen import ModalScreen
from textual.containers import Container
from textual.binding import Binding
from peek.config import load_config
from peek.models import (
    AppState,
    TargetStatus,
    Status,
    Target,
    CheckResult,
    CheckType,
    Icon,
    IconStyle,
    get_icon,
)
from peek.monitor import check_target
from peek.storage import Storage, get_target_id


def get_status_color(status: Status, use_color: bool) -> str:
    if not use_color:
        return ""
    if status == Status.UP:
        return "green"
    elif status == Status.DOWN:
        return "red"
    return "grey"


def get_target_status(target: Target, result: CheckResult) -> TargetStatus:
    status = Status.UP if result.success else Status.DOWN
    return TargetStatus(
        target=target,
        status=status,
        last_check=datetime.now(),
        last_result=result,
        uptime_percent=100.0,
    )


class DetailsScreen(ModalScreen):
    BINDINGS = [
        Binding("escape", "close", "Close"),
    ]

    def __init__(
        self, target: Target, status: TargetStatus, storage: Storage, use_color: bool
    ) -> None:
        super().__init__("details_screen")
        self.target: Target = target
        self.status: TargetStatus = status
        self.storage: Storage = storage
        self.use_color: bool = use_color

    def compose(self) -> ComposeResult:
        yield Container(
            Static(
                f"Details: {self.target.name} ({self.target.host})", id="details_title"
            ),
            Static(f"Type: {self.target.type.value}", id="details_info"),
            Static("Status: ", id="details_status"),
            Static(
                "Uptime: 24h=0.0% 7d=0.0% 30d=0.0%",
                id="details_uptime",
            ),
            Static("History:", id="hist_header"),
            Static("", id="details_history"),
            Static("Press Esc to close", id="details_hint"),
            id="details_box",
        )

    def on_mount(self) -> None:
        target_id = get_target_id(self.target)
        uptime_periods = self.storage.get_uptime_periods(target_id)
        history = self.storage.get_history(target_id, limit=15)

        self.query_one("#details_uptime", Static).update(
            f"Uptime: 24h={uptime_periods.uptime_24h:.1f}% 7d={uptime_periods.uptime_7d:.1f}% 30d={uptime_periods.uptime_30d:.1f}%"
        )

        info_parts: list[str] = [f"Type: {self.target.type.value}"]
        if self.target.group:
            info_parts.append(f"Group: {self.target.group}")
        if self.target.port:
            info_parts.append(f"Port: {self.target.port}")
        if self.target.url:
            info_parts.append(f"URL: {self.target.url}")
        self.query_one("#details_info", Static).update(" | ".join(info_parts))

        if self.status:
            status_parts: list[str] = [f"Status: {self.status.status.value.upper()}"]
            if self.status.last_result:
                if self.status.last_result.latency_ms:
                    status_parts.append(
                        f"Latency: {self.status.last_result.latency_ms:.1f}ms"
                    )
                if self.status.last_result.status_code:
                    status_parts.append(f"HTTP: {self.status.last_result.status_code}")
                if self.status.last_result.resolved_ip:
                    status_parts.append(f"IP: {self.status.last_result.resolved_ip}")
                if self.status.last_result.error:
                    status_parts.append(f"Error: {self.status.last_result.error}")
            status_line = self.query_one("#details_status", Static)
            status_line.update(" | ".join(status_parts))
            if self.use_color:
                color = get_status_color(self.status.status, self.use_color)
                status_line.styles.color = color
        else:
            self.query_one("#details_status", Static).update("Status: UNKNOWN")

        history_text = ""
        for h in history:
            ts = h.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            lat = f"{h.latency_ms:.0f}ms" if h.latency_ms else "-"
            err = h.error or ""
            color = "green" if h.status == "up" else "red"
            history_text += (
                f"[{color}]{ts}  {h.status.upper():<8}  {lat:<10}  {err}[/{color}]\n"
            )
        self.query_one("#details_history", Static).update(history_text or "No history")

    def action_close(self) -> None:
        self.app.pop_screen()


class PeekApp(App):
    CSS = """
    Screen {
        background: $surface;
    }
    #title {
        height: 1;
        text-style: bold;
    }
    #group_bar {
        height: 1;
    }
    #status_bar {
        height: 1;
        background: $panel;
    }
    DataTable {
        height: 1fr;
    }
    #details_screen {
        background: $surface;
    }
    #details_box {
        width: 80;
        height: 80%;
        background: $surface;
        border: solid $primary;
        padding: 1 2;
    }
    #details_title {
        text-style: bold;
        color: $accent;
    }
    #details_info {
        color: $text-muted;
    }
    #details_uptime {
        color: $text;
    }
    #details_history {
        color: $text-muted;
    }
    #details_hint {
        color: $text-muted;
        text-style: italic;
    }
    """

    BINDINGS = [
        Binding("j", "cursor_down", "Down"),
        Binding("k", "cursor_up", "Up"),
        Binding("g", "toggle_group", "Group"),
        Binding("p", "toggle_pause", "Pause"),
        Binding("r", "refresh", "Refresh"),
        Binding("o", "show_details", "Details"),
        Binding("/", "toggle_search", "Search"),
        Binding("s", "cycle_sort", "Sort"),
        Binding("S", "toggle_sort_dir", "RevSort"),
        Binding("q", "do_quit", "Quit"),
    ]

    def __init__(
        self, state: AppState, storage: Storage, filter_group: Optional[str] = None
    ) -> None:
        super().__init__()
        self.state: AppState = state
        self.storage: Storage = storage
        self.filter_group: Optional[str] = filter_group
        self.refresh_paused: bool = False
        self.last_refresh_time: float = time.time()
        self.spinner_frame: int = 0

        self.icon_style: IconStyle = state.config.icon_style
        self.check_interval: int = state.config.interval
        self.use_color: bool = state.config.use_color

        self.checker_running: bool = True

        self.search_query: str = ""
        self.search_active: bool = False
        self.sort_by: str = "status"
        self.sort_asc: bool = False

        if not self.use_color:
            self.color_system: bool = False

    def compose(self) -> ComposeResult:
        yield Static("Peek - Network Monitor", id="title")
        yield Static(id="group_bar")
        yield DataTable(id="table")
        yield Static(id="status_bar")

    def on_mount(self) -> None:
        table = self.query_one("#table", DataTable)
        table.add_columns("STATUS", "NAME", "GROUP", "LATENCY", "RESPONSE", "UPTIME")
        table.cursor_type = "row"

        self._populate_table()
        self._update_group_bar()
        self._update_status_bar()

        self.set_interval(0.15, self._on_timer)

        self.checker_thread: threading.Thread = threading.Thread(
            target=self._do_checks, daemon=True
        )
        self.checker_thread.start()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "search_input":
            self.search_active = False
            event.input.remove()
            self.query_one("#table").focus()
            self._update_status_bar()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search_input":
            self.search_query = event.input.value
            self._populate_table()

    def on_input_blur(self, event: Input.Blurred) -> None:
        if event.input.id == "search_input" and self.search_active:
            if not event.input.value:
                self.search_active = False
                self.search_query = ""
                self._populate_table()
                self._update_status_bar()

    def on_key(self, event) -> None:
        if event.key == "escape" and self.search_active:
            try:
                search_input = self.query_one("#search_input")
                if search_input in self.screen._nodes:
                    search_input.remove()
            except Exception:
                pass
            self.search_active = False
            self.search_query = ""
            self.query_one("#table").focus()
            self._populate_table()
            self._update_status_bar()
            event.stop()

    def action_toggle_search(self) -> None:
        self.search_active = not self.search_active

        if self.search_active:
            search_input = Input("", placeholder="Search by name...")
            search_input.id = "search_input"
            self.mount(search_input)
            search_input.focus()
        else:
            try:
                search_input = self.query_one("#search_input")
                search_input.remove()
            except Exception:
                pass
            self.query_one("#table").focus()
            self.search_query = ""

        self._populate_table()
        self._update_status_bar()

    def action_cycle_sort(self) -> None:
        focused = self.focused
        if focused and focused.id == "search_input":
            return
        sort_options = ["status", "name", "latency", "response"]
        if self.sort_by not in sort_options:
            self.sort_by = "status"
        idx = sort_options.index(self.sort_by)
        self.sort_by = sort_options[(idx + 1) % len(sort_options)]
        self._populate_table()
        self._update_status_bar()

    def action_toggle_sort_dir(self) -> None:
        focused = self.focused
        if focused and focused.id == "search_input":
            return
        self.sort_asc = not self.sort_asc
        self._populate_table()
        self._update_status_bar()

    def _get_filtered_targets(self) -> list[Target]:
        targets: list[Target] = self.state.targets

        if self.filter_group:
            targets = [t for t in targets if t.group == self.filter_group]

        if self.search_query:
            query = self.search_query.lower()
            targets = [t for t in targets if query in t.name.lower()]

        def get_sort_key(t):
            target_id = get_target_id(t)
            status = self.state.target_statuses.get(target_id)

            if self.sort_by == "status":
                return (
                    0 if status and status.status == Status.UP else 1,
                    t.name.lower(),
                )
            elif self.sort_by == "name":
                return (0, t.name.lower())
            elif self.sort_by == "latency":
                latency = (
                    status.last_result.latency_ms
                    if status and status.last_result
                    else 999999
                )
                return (latency, t.name.lower())
            elif self.sort_by == "response":
                if status and status.last_result:
                    if status.last_result.status_code:
                        return (0, status.last_result.status_code)
                    elif status.last_result.resolved_ip:
                        return (0, status.last_result.resolved_ip)
                return (1, t.name.lower())
            return (0, t.name.lower())

        targets.sort(key=get_sort_key, reverse=not self.sort_asc)

        return targets

    def _populate_table(self) -> None:
        table = self.query_one("#table", DataTable)
        table.clear()

        filtered_targets = self._get_filtered_targets()

        for target in filtered_targets:
            target_id = get_target_id(target)
            status = self.state.target_statuses.get(target_id)

            name = f"{target.icon} {target.name}"[:19]
            group = (target.group or "-")[:9]

            if status and status.last_result:
                result = status.last_result

                if status.status == Status.UP:
                    status_icon = get_icon(self.icon_style, Icon.UP)
                elif status.status == Status.DOWN:
                    status_icon = get_icon(self.icon_style, Icon.DOWN)
                else:
                    status_icon = get_icon(self.icon_style, Icon.UNKNOWN)

                response_val = "-"
                if target.type == CheckType.HTTP and result.status_code:
                    response_val = str(result.status_code)
                elif target.type == CheckType.DNS and result.resolved_ip:
                    response_val = result.resolved_ip

                latency = f"{result.latency_ms:.0f}ms" if result.latency_ms else "-"
                uptime = f"{status.uptime_percent:.1f}%"
            else:
                status_icon = get_icon(self.icon_style, Icon.UNKNOWN)
                response_val = "-"
                latency = "-"
                uptime = "100.0%"

            status_value = status.status.value.upper() if status else "UNKNOWN"
            if status and status.status == Status.UP:
                color = "green"
            elif status and status.status == Status.DOWN:
                color = "red"
            else:
                color = "grey"
            status_display = f"[{color}]{status_icon} {status_value}[/{color}]"

            table.add_row(
                status_display,
                name,
                group,
                latency,
                response_val,
                uptime,
            )

    def _update_group_bar(self) -> None:
        group_bar = self.query_one("#group_bar", Static)

        group_items = []
        for g in self.state.groups:
            if self.filter_group == g.id:
                group_items.append(f"[reverse]{g.name}[/reverse]")
            else:
                group_items.append(g.name)
        if self.filter_group is None:
            group_items.insert(0, "[reverse]All[/reverse]")
        else:
            group_items.insert(0, "All")

        group_bar.update(" | ".join(group_items))

    def _update_status_bar(self) -> None:
        status_bar = self.query_one("#status_bar", Static)

        spinner_frames = get_icon(self.icon_style, Icon.SPINNER)
        spinner = spinner_frames[self.spinner_frame % len(spinner_frames)]

        if self.refresh_paused:
            status_line = "[PAUSED]"
        else:
            elapsed = time.time() - self.last_refresh_time
            remaining = max(0, self.check_interval - int(elapsed))
            status_line = f"[{spinner} {remaining}s]"

        sort_indicator = f"[{self.sort_by} {'↑' if self.sort_asc else '↓'}]"

        status_bar.update(
            f"{status_line} {sort_indicator} j/k: navigate  /: search  s: sort  S: rev  o: details  g: group  p: pause  r: refresh  q: quit"
        )

    def _on_timer(self) -> None:
        self.spinner_frame += 1

        if not self.refresh_paused:
            elapsed = time.time() - self.last_refresh_time

            if elapsed >= self.check_interval:
                self._do_refresh()
                self.last_refresh_time = time.time()

        self._update_status_bar()

    def _do_checks(self) -> None:
        async def run_checks():
            while self.checker_running:
                for target in self.state.targets:
                    try:
                        result = await check_target(target, self.state.config.timeout)
                        status = get_target_status(target, result)
                        target_id = get_target_id(target)
                        self.state.target_statuses[target_id] = status

                        if status.last_result:
                            self.storage.save_check(target_id, status.last_result)
                    except Exception:
                        pass
                await asyncio.sleep(self.check_interval)

        asyncio.run(run_checks())

    def _do_refresh(self) -> None:
        async def refresh():
            for target in self.state.targets:
                try:
                    result = await check_target(target, self.state.config.timeout)
                    status = get_target_status(target, result)
                    target_id = get_target_id(target)
                    self.state.target_statuses[target_id] = status

                    if status.last_result:
                        self.storage.save_check(target_id, status.last_result)
                except Exception:
                    pass
            self.call_from_thread(self._populate_table)

        asyncio.create_task(refresh())

    def action_cursor_down(self) -> None:
        table = self.query_one("#table", DataTable)
        table.action_cursor_down()

    def action_cursor_up(self) -> None:
        table = self.query_one("#table", DataTable)
        table.action_cursor_up()

    def action_toggle_group(self) -> None:
        groups_list = [None] + [g.id for g in self.state.groups]
        current_idx = (
            groups_list.index(self.filter_group)
            if self.filter_group in groups_list
            else 0
        )
        next_idx = (current_idx + 1) % len(groups_list)
        self.filter_group = groups_list[next_idx]
        self._populate_table()
        self._update_group_bar()

    def action_toggle_pause(self) -> None:
        self.refresh_paused = not self.refresh_paused

    def action_refresh(self) -> None:
        self._do_refresh()
        self.last_refresh_time = time.time()

    def action_show_details(self) -> None:
        focused = self.focused
        if focused and focused.id == "search_input":
            return
        try:
            table = self.query_one("#table", DataTable)
            row_index = table.cursor_row

            if row_index is None:
                return

            filtered_targets = self._get_filtered_targets()
            if row_index >= len(filtered_targets):
                return

            target = filtered_targets[row_index]
            target_id = get_target_id(target)
            status = self.state.target_statuses.get(target_id)

            if status is not None:
                self.push_screen(
                    DetailsScreen(target, status, self.storage, self.use_color)
                )
        except Exception:
            pass

    def action_do_quit(self) -> None:
        self.checker_running = False
        self.exit()


def run(
    config_path: Optional[Path] = None, cli_overrides: Optional[dict] = None
) -> None:
    config, groups, targets, filter_group = load_config(config_path, cli_overrides)

    state = AppState(config=config, groups=groups, targets=targets)

    storage = Storage()
    storage.connect()

    for target in state.targets:
        result = asyncio.run(check_target(target, config.timeout))
        status = get_target_status(target, result)
        target_id = get_target_id(target)
        state.target_statuses[target_id] = status

        if status.last_result:
            storage.save_check(target_id, status.last_result)

    app = PeekApp(state, storage, filter_group)
    app.run()
