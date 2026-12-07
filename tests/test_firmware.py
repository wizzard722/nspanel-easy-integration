"""Tests of building and installing the firmware through the ESPHome Device Builder."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.nspanel_easy import esphome_config as ec
from custom_components.nspanel_easy import firmware as fw
from custom_components.nspanel_easy.const import DOMAIN

DEVICES = {"configured": [{"name": "nspanel-test", "configuration": "nspanel-test.yaml"}]}
COMPILE = {"job_id": "c1", "job_type": "compile", "status": "queued", "depends_on": ""}
UPLOAD = {"job_id": "u1", "job_type": "upload", "status": "queued", "depends_on": "c1"}


def _ev(event: str, data: Any) -> dict[str, Any]:
    return {"message_id": "2", "event": event, "data": data}


HAPPY = [
    {"message_id": "x", "result": None},
    {"message_id": "1", "event": "noise"},
    {"message_id": "1", "result": COMPILE},
    _ev("snapshot", UPLOAD),
    {"message_id": "3", "event": "job_progress", "data": {}},
    _ev("job_started", {**COMPILE, "status": "running"}),
    _ev("job_output", {"job_id": "c1", "line": "[1/10] Building\n\n"}),
    _ev("job_output", {"job_id": "other", "line": "not ours"}),
    _ev("job_progress", {"job_id": "c1", "progress": 40}),
    {"message_id": "2", "result": None},
    _ev("job_completed", {**COMPILE, "status": "completed", "progress": 100}),
    _ev("job_started", {**UPLOAD, "status": "running"}),
    _ev("job_progress", {"job_id": "u1", "progress": 50}),
    _ev("job_completed", {**UPLOAD, "status": "completed"}),
]


class Ws:
    def __init__(self, script: list[dict[str, Any]], gate: asyncio.Event | None) -> None:
        self.script = list(script)
        self.sent: list[dict[str, Any]] = []
        self.gate = gate

    async def receive_json(self) -> dict[str, Any]:
        if not self.script:
            await asyncio.sleep(3600)
        msg = self.script.pop(0)
        if msg.get("wait") and self.gate is not None:
            await self.gate.wait()
            return await self.receive_json()
        if isinstance(msg.get("raise"), BaseException):
            raise msg["raise"]
        return msg

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


class Session:
    def __init__(self, script: list[dict[str, Any]], gate: asyncio.Event | None = None) -> None:
        self.script = script
        self.gate = gate
        self.sockets: list[Ws] = []

    @asynccontextmanager
    async def ws_connect(self, url: str) -> AsyncIterator[Ws]:
        ws = Ws([{"server_version": "1"}, *self.script], self.gate)
        self.sockets.append(ws)
        yield ws


class Api:
    url = "http://esphome"

    def __init__(self, session: Any) -> None:
        self.session = session

    async def get_devices(self) -> Any:
        return DEVICES


def test_build_state() -> None:
    build = fw.Build("e", "x.yaml")
    assert build.active and build.progress is None
    build.compile_id = "c1"
    build.apply("job_started", {**COMPILE, "status": "running", "progress": 20})
    assert build.phase == "compiling" and build.progress == 18
    build.apply("job_progress", "bad")
    build.apply("job", "bad")
    build.apply("job_progress", {"job_id": "c1", "progress": "x"})
    build.apply("job_completed", {**COMPILE, "status": "completed"})
    assert build.phase == "compiled"
    build.phase = "deferred"
    assert build.progress == fw.COMPILE_SHARE
    failed = fw.Build("e", "x.yaml", compile_id="c1")
    failed.apply("job_failed", {**COMPILE, "status": "failed", "error": "boom"})
    assert failed.phase == "failed" and failed.error == "boom" and not failed.active
    up = fw.Build("e", "x.yaml", compile_id="c1", upload_id="u1")
    up.apply("job_started", {**UPLOAD, "status": "running", "progress": 10})
    assert up.phase == "uploading" and up.progress == 91
    up.apply("job_cancelled", {**UPLOAD, "status": "cancelled"})
    assert up.as_dict()["phase"] == "cancelled"


async def _wait(manager: fw.BuildManager, entry_id: str) -> fw.Build:
    for _ in range(100):
        build = manager.get(entry_id)
        if build is not None and not build.active:
            return build
        await asyncio.sleep(0.01)
    raise AssertionError("build did not end")


async def test_manager(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, config_entry: MockConfigEntry, hass_storage_profiles: Any
) -> None:
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    manager = fw.get_manager(hass)
    assert fw.get_manager(hass) is manager
    calls: list[int] = []
    manager.listeners.append(lambda: calls.append(1))
    client = await hass_ws_client(hass)

    async def send(**data: Any) -> dict[str, Any]:
        await client.send_json_auto_id(data)
        return await client.receive_json()

    session = Session(HAPPY)
    with (
        patch.object(ec, "dashboard_api", return_value=Api(session)),
        patch.object(ec, "node_names", return_value={"nspanel_test"}),
    ):
        msg = await send(type=f"{DOMAIN}/panel/build/start", entry_ids=[config_entry.entry_id, "gone"])
        assert msg["result"]["results"] == {config_entry.entry_id: "started", "gone": "not_found"}
        build = await _wait(manager, config_entry.entry_id)
    assert build.phase == "done" and build.progress == 100 and list(build.lines) == ["[1/10] Building"]
    assert session.sockets[0].sent[0]["args"] == {"configuration": "nspanel-test.yaml", "port": "OTA"}
    assert calls
    msg = await send(type=f"{DOMAIN}/builds")
    assert msg["result"][config_entry.entry_id]["phase"] == "done"
    msg = await send(type=f"{DOMAIN}/panel/build/cancel", entry_id=config_entry.entry_id)
    assert msg["error"]["message"] == "not_running"

    # Offline panel: compiled, no upload follows.
    script = [{"message_id": "1", "result": COMPILE}, _ev("job_completed", {**COMPILE, "status": "completed"})]
    with (
        patch.object(ec, "dashboard_api", return_value=Api(Session(script))),
        patch.object(ec, "node_names", return_value={"nspanel_test"}),
        patch("asyncio.timeout", side_effect=lambda t: _instant(t)),
    ):
        await manager.async_start(config_entry.entry_id, "x", None)
        assert (await _wait(manager, config_entry.entry_id)).phase == "deferred"

    # The dashboard refuses, the connection drops, a timeout.
    for script, error in (
        ([{"message_id": "1", "error_code": "not_found", "details": "x"}], "not_found: x"),
        ([{"message_id": "1", "result": COMPILE}, {"raise": OSError("gone")}], "gone"),
        ([{"message_id": "1", "result": COMPILE}, {"raise": TimeoutError()}], "timeout"),
    ):
        with (
            patch.object(ec, "dashboard_api", return_value=Api(Session(script))),
            patch.object(ec, "node_names", return_value={"nspanel_test"}),
        ):
            await manager.async_start(config_entry.entry_id, "x", None)
            build = await _wait(manager, config_entry.entry_id)
        assert build.phase == "failed" and build.error == error

    # Running: a second start is refused; cancel asks the Device Builder to stop both jobs.
    gate = asyncio.Event()
    script = [
        {"message_id": "1", "result": COMPILE},
        _ev("snapshot", UPLOAD),
        {"wait": True},
        _ev("job_cancelled", {**COMPILE, "status": "cancelled"}),
    ]
    session = Session(script, gate)
    with (
        patch.object(ec, "dashboard_api", return_value=Api(session)),
        patch.object(ec, "node_names", return_value={"nspanel_test"}),
    ):
        await manager.async_start(config_entry.entry_id, "x", None)
        await asyncio.sleep(0.05)
        msg = await send(type=f"{DOMAIN}/panel/build/start", entry_ids=[config_entry.entry_id])
        assert msg["result"]["results"][config_entry.entry_id] == "already_running"
        cancel_session = Session([{"message_id": "1", "result": None}])
        with patch.object(ec, "dashboard_api", return_value=Api(cancel_session)):
            msg = await send(type=f"{DOMAIN}/panel/build/cancel", entry_id=config_entry.entry_id)
        assert msg["success"]
        assert [ws.sent[0]["args"]["job_id"] for ws in cancel_session.sockets] == ["u1", "c1"]
        failing = Session([{"message_id": "1", "error_code": "gone"}])
        with patch.object(ec, "dashboard_api", return_value=Api(failing)):
            await manager.async_cancel(config_entry.entry_id)
        gate.set()
        assert (await _wait(manager, config_entry.entry_id)).phase == "cancelled"

    with patch.object(ec, "dashboard_api", return_value=None):
        msg = await send(type=f"{DOMAIN}/panel/build/start", entry_ids=[config_entry.entry_id])
    assert msg["result"]["results"][config_entry.entry_id] == "no_dashboard"
    with patch.object(ec, "dashboard_api", side_effect=RuntimeError("x")):
        msg = await send(type=f"{DOMAIN}/panel/build/start", entry_ids=[config_entry.entry_id])
    assert msg["result"]["results"][config_entry.entry_id] == "unreachable"


@asynccontextmanager
async def _instant(timeout: float | None) -> AsyncIterator[None]:
    """asyncio.timeout that ends a waiting receive at once (for the 15 s wait after a compile)."""
    if timeout is None or timeout != fw.DEFER_WAIT_S:
        yield
        return
    raise TimeoutError
    yield  # pragma: no cover


async def test_no_session(hass: HomeAssistant) -> None:
    build = fw.Build("e", "x.yaml")
    with pytest.raises(ec.DashboardError):
        await fw.get_manager(hass)._follow(object(), build)  # type: ignore[arg-type]
    manager = fw.get_manager(hass)

    class Boom:
        url = "x"
        session = None

    await manager._run(Boom(), build)  # type: ignore[arg-type]
    assert build.phase == "failed" and build.error == "no session"
