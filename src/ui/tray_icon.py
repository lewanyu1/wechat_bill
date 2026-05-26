import threading
from collections.abc import Callable
from enum import Enum
from io import BytesIO

from loguru import logger
from PIL import Image, ImageDraw
from pystray import Icon, Menu, MenuItem

ICON_SIZE = 64
APP_NAME = "WeChat Collector"


class TrayStatus(Enum):
    OK = "green"
    WECHAT_NOT_RUNNING = "yellow"
    ERROR = "red"


def _make_icon_image(color: str) -> Image.Image:
    img = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    margin = 4
    draw.ellipse(
        [margin, margin, ICON_SIZE - margin, ICON_SIZE - margin],
        fill=color,
    )
    return img


class SystemTray:
    def __init__(
        self,
        on_sync_trigger: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self._on_sync_trigger = on_sync_trigger
        self._on_quit = on_quit
        self._status = TrayStatus.OK
        self._sync_count = 0
        self._icon: Icon | None = None
        self._running = False

    @property
    def status(self) -> TrayStatus:
        return self._status

    @status.setter
    def status(self, value: TrayStatus) -> None:
        self._status = value
        if self._icon:
            self._icon.icon = _make_icon_image(value.value)

    @property
    def sync_count(self) -> int:
        return self._sync_count

    @sync_count.setter
    def sync_count(self, value: int) -> None:
        self._sync_count = value
        if self._icon:
            self._icon.title = f"{APP_NAME} — {value} synced"
            self._icon.update_menu()

    def _build_menu(self) -> Menu:
        status_text = f"Status: {self._status.value}"
        sync_text = f"Synced: {self._sync_count} records"

        return Menu(
            MenuItem(status_text, action=None, enabled=False),
            MenuItem(sync_text, action=None, enabled=False),
            Menu.SEPARATOR,
            MenuItem("Sync Now", action=self._handle_sync_trigger),
            Menu.SEPARATOR,
            MenuItem("Quit", action=self._handle_quit),
        )

    def _handle_sync_trigger(self) -> None:
        if self._on_sync_trigger:
            self._on_sync_trigger()

    def _handle_quit(self) -> None:
        if self._on_quit:
            self._on_quit()
        if self._icon:
            self._icon.stop()
        self._running = False

    def run(self) -> None:
        image = _make_icon_image(self._status.value)
        self._icon = Icon(
            name=APP_NAME,
            icon=image,
            title=APP_NAME,
            menu=self._build_menu(),
        )
        self._running = True
        logger.info("Starting system tray icon")
        self._icon.run()

    def run_in_thread(self) -> threading.Thread:
        t = threading.Thread(target=self.run, name="tray-icon", daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        if self._icon:
            self._icon.stop()
        self._running = False

    def update_status(self, status: TrayStatus) -> None:
        self.status = status

    def update_sync_count(self, count: int) -> None:
        self.sync_count = count
