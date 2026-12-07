"""Building and installing a panel's firmware through the ESPHome Device Builder, with progress.

The Device Builder runs an install as a compile job and an upload job that waits for it. It reports a progress
percentage per job (parsed from the ninja, PlatformIO and esptool output). The integration starts the install
over the Device Builder's websocket API, follows the jobs on the same connection, and keeps the state per panel
so the NSPanels page can show a progress bar (also after a reload of the page).
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from . import esphome_config as esp

_LOGGER = logging.getLogger(__name__)

BUILD_TIMEOUT_S = 3600  # a first build downloads the toolchain and can take long on a small machine
LOG_LINES = 40
DEFER_WAIT_S = 15  # after a compile without an upload job: the panel is offline
# Share of the overall bar: compiling is by far the longest part.
COMPILE_SHARE = 90
ACTIVE = ("starting", "queued", "compiling", "uploading")


@dataclass
class Build:
    """The state of one panel's build and install."""

    entry_id: str
    configuration: str
    phase: str = "starting"  # starting, queued, compiling, uploading, done, deferred, failed, cancelled
    compile_progress: int | None = None
    upload_progress: int | None = None
    compile_id: str | None = None
    upload_id: str | None = None
    error: str | None = None
    started: str = field(default_factory=lambda: dt_util.utcnow().isoformat())
    finished: str | None = None
    lines: deque[str] = field(default_factory=lambda: deque(maxlen=LOG_LINES))

    @property
    def active(self) -> bool:
        """Still building or installing."""
        return self.phase in ACTIVE

    @property
    def progress(self) -> int | None:
        """Overall percentage, or None while the tools give no percentage (start of a compile)."""
        if self.phase == "done":
            return 100
        if self.phase == "uploading":
            return COMPILE_SHARE + round((self.upload_progress or 0) * (100 - COMPILE_SHARE) / 100)
        if self.phase == "deferred":
            return COMPILE_SHARE
        if self.compile_progress is None:
            return None
        return round(self.compile_progress * COMPILE_SHARE / 100)

    def as_dict(self) -> dict[str, Any]:
        """For the NSPanels page."""
        return {
            "entry_id": self.entry_id,
            "configuration": self.configuration,
            "phase": self.phase,
            "active": self.active,
            "progress": self.progress,
            "compile_progress": self.compile_progress,
            "upload_progress": self.upload_progress,
            "error": self.error,
            "started": self.started,
            "finished": self.finished,
            "log": list(self.lines),
        }

    def finish(self, phase: str, error: str | None = None) -> None:
        """End the build in this phase."""
        self.phase = phase
        self.error = error
        self.finished = dt_util.utcnow().isoformat()

    def apply(self, event: str, data: Any) -> None:
        """One event of the Device Builder's firmware/follow_jobs stream."""
        if event == "job_output" and isinstance(data, Mapping):
            if data.get("job_id") in (self.compile_id, self.upload_id):
                for line in str(data.get("line", "")).splitlines():
                    if line.strip():
                        self.lines.append(line.rstrip())
            return
        if event == "job_progress" and isinstance(data, Mapping):
            progress = data.get("progress")
            if isinstance(progress, int):
                if data.get("job_id") == self.compile_id:
                    self.compile_progress = progress
                elif data.get("job_id") == self.upload_id:
                    self.upload_progress = progress
            return
        if not isinstance(data, Mapping):
            return
        job_id, status = data.get("job_id"), data.get("status")
        if data.get("depends_on") and data.get("depends_on") == self.compile_id:
            self.upload_id = str(job_id)
        if job_id == self.compile_id:
            if isinstance(data.get("progress"), int):
                self.compile_progress = data["progress"]
            if status == "queued":
                self.phase = "queued"
            elif status == "running":
                self.phase = "compiling"
            elif status == "completed":
                self.compile_progress = 100
                self.phase = "uploading" if self.upload_id else "compiled"
            elif status in ("failed", "cancelled"):
                self.finish(str(status), data.get("error") or None)
        elif job_id == self.upload_id and job_id:
            if isinstance(data.get("progress"), int):
                self.upload_progress = data["progress"]
            if status == "running":
                self.phase = "uploading"
            elif status == "completed":
                self.upload_progress = 100
                self.finish("done")
            elif status in ("failed", "cancelled"):
                self.finish(str(status), data.get("error") or None)


class BuildManager:
    """The builds of all panels, kept in memory (a restart of Home Assistant forgets them)."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with no builds."""
        self.hass = hass
        self.builds: dict[str, Build] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self.listeners: list[Callable[[], None]] = []

    def get(self, entry_id: str) -> Build | None:
        """The last build of a panel."""
        return self.builds.get(entry_id)

    def _changed(self) -> None:
        for listener in list(self.listeners):
            listener()

    async def async_start(self, entry_id: str, device_id: str, prefix: str | None) -> Build:
        """Start building and installing a panel's firmware; the work goes on in the background."""
        if (current := self.builds.get(entry_id)) is not None and current.active:
            raise esp.AddonError("already_running")
        api, configuration = await esp.async_find(self.hass, device_id, prefix)
        build = Build(entry_id, configuration)
        self.builds[entry_id] = build
        self._tasks[entry_id] = self.hass.async_create_background_task(
            self._run(api, build), f"nspanel_easy build {configuration}"
        )
        self._changed()
        return build

    async def async_cancel(self, entry_id: str) -> None:
        """Ask the Device Builder to stop the running job of a panel."""
        build = self.builds.get(entry_id)
        if build is None or not build.active:
            raise esp.AddonError("not_running")
        api, _configuration = await esp.async_find(self.hass, "", None, configuration=build.configuration)
        for job_id in (build.upload_id, build.compile_id):
            if job_id:
                try:
                    await esp.async_command(api, "firmware/cancel", {"job_id": job_id})
                except esp.DashboardError:
                    continue

    async def _run(self, api: esp.DashboardApi, build: Build) -> None:
        try:
            async with asyncio.timeout(BUILD_TIMEOUT_S):
                await self._follow(api, build)
        except TimeoutError:
            build.finish("failed", "timeout")
        except esp.DashboardError as err:
            build.finish("failed", str(err))
        except Exception as err:  # the dashboard is another process; never leave a build hanging
            _LOGGER.warning("Building %s failed: %s", build.configuration, err)
            build.finish("failed", str(err) or type(err).__name__)
        if build.active or build.phase == "compiled":
            build.finish("deferred" if build.phase == "compiled" else "failed", build.error or "connection closed")
        self._changed()

    async def _follow(self, api: esp.DashboardApi, build: Build) -> None:
        session = getattr(api, "session", None)
        if session is None:
            raise esp.DashboardError("no session")
        async with session.ws_connect(f"{api.url}/ws") as ws:
            await ws.receive_json()  # server info
            args = {"configuration": build.configuration, "port": "OTA"}
            await ws.send_json({"command": "firmware/install", "message_id": "1", "args": args})
            while True:
                msg = await ws.receive_json()
                if msg.get("message_id") != "1":
                    continue
                if "error_code" in msg:
                    raise esp.DashboardError(f"{msg['error_code']}: {msg.get('details', '')}")
                if "result" in msg:
                    job = msg["result"] or {}
                    build.compile_id = str(job.get("job_id") or "")
                    build.phase = "queued"
                    build.apply("job", job)
                    break
            self._changed()
            await ws.send_json({"command": "firmware/follow_jobs", "message_id": "2", "args": {"snapshot": True}})
            while build.active or build.phase == "compiled":
                if build.phase == "compiled":
                    try:
                        async with asyncio.timeout(DEFER_WAIT_S):
                            msg = await ws.receive_json()
                    except TimeoutError:
                        return  # no upload follows: the Device Builder installs when the panel is back
                else:
                    msg = await ws.receive_json()
                if msg.get("message_id") != "2" or "event" not in msg:
                    continue
                build.apply(str(msg["event"]), msg.get("data"))
                if build.phase == "compiled" and build.upload_id:
                    build.phase = "uploading"
                self._changed()


DATA_BUILDS: HassKey[BuildManager] = HassKey("nspanel_easy_builds")


def get_manager(hass: HomeAssistant) -> BuildManager:
    """The build manager of this Home Assistant."""
    if (manager := hass.data.get(DATA_BUILDS)) is None:
        manager = hass.data[DATA_BUILDS] = BuildManager(hass)
    return manager
