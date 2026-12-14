"""Exercise real MPRIS events against a private bus and fake compositor sockets."""

import asyncio
import os
from pathlib import Path
import sys
import tempfile

from dbus_next.aio import MessageBus
from dbus_next.constants import PropertyAccess
from dbus_next.service import ServiceInterface, dbus_property


class Identity(ServiceInterface):
    def __init__(self, desktop):
        super().__init__("org.mpris.MediaPlayer2")
        self.desktop = desktop

    @dbus_property(access=PropertyAccess.READ)
    def DesktopEntry(self) -> "s":
        return self.desktop


class Player(ServiceInterface):
    def __init__(self, status):
        super().__init__("org.mpris.MediaPlayer2.Player")
        self.status = status

    @dbus_property(access=PropertyAccess.READ)
    def PlaybackStatus(self) -> "s":
        return self.status

    def change(self, status):
        self.status = status
        self.emit_properties_changed({"PlaybackStatus": status})


async def eventually(predicate):
    for _ in range(200):
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Timed out waiting for media opacity transition")


async def main():
    executable = str(Path(sys.argv[1]).resolve())
    requests, events, buses = [], [], []

    async def control(reader, writer):
        request = (await reader.read(1024)).decode()
        assert request.startswith("eval if librewolfMediaRule then "), request
        assert request.endswith(":set_enabled(true) end") or request.endswith(":set_enabled(false) end")
        requests.append(":set_enabled(true)" in request)
        writer.write(b"ok")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    async def event_connection(reader, writer):
        events.append(writer)
        try:
            await reader.read()
        finally:
            writer.close()
            await writer.wait_closed()

    async def player(instance, desktop, status):
        bus = await MessageBus().connect()
        buses.append(bus)
        media = Player(status)
        bus.export("/org/mpris/MediaPlayer2", Identity(desktop))
        bus.export("/org/mpris/MediaPlayer2", media)
        await bus.request_name("org.mpris.MediaPlayer2." + instance)
        return bus, media

    with tempfile.TemporaryDirectory() as directory:
        socket_dir = Path(directory) / "hypr/test"
        socket_dir.mkdir(parents=True)
        control_server = await asyncio.start_unix_server(control, path=str(socket_dir / ".socket.sock"))
        event_server = await asyncio.start_unix_server(event_connection, path=str(socket_dir / ".socket2.sock"))
        env = dict(os.environ, XDG_RUNTIME_DIR=directory, HYPRLAND_INSTANCE_SIGNATURE="test")

        # An already-playing Firefox is not LibreWolf, despite the shared name.
        foreign_bus, foreign = await player("firefox.foreign", "firefox", "Playing")
        process = await asyncio.create_subprocess_exec(executable, env=env)
        try:
            await eventually(lambda: requests == [False])
            first_bus, first = await player("firefox.first", "librewolf", "Paused")
            await asyncio.sleep(0.1)
            first.change("Playing")
            await eventually(lambda: requests == [False, True])
            second_bus, second = await player("firefox.second", "librewolf", "Playing")
            await asyncio.sleep(0.1)
            first.change("Paused")
            await asyncio.sleep(0.1)
            assert requests == [False, True], requests  # The second instance still plays.

            # Reloading Lua recreates the disabled rule; reapply current state.
            events[-1].write(b"configreloaded>>\n")
            await events[-1].drain()
            await eventually(lambda: requests == [False, True, True])
            second_bus.disconnect()
            await eventually(lambda: requests == [False, True, True, False])
            first.change("Playing")
            await eventually(lambda: requests[-1] is True)
            first.change("Stopped")
            await eventually(lambda: requests[-1] is False)
            first.change("Playing")
            await eventually(lambda: requests[-1] is True)
        finally:
            process.terminate()
            await process.wait()

        # Service cleanup restores normal opacity even after an abrupt exit.
        reset = await asyncio.create_subprocess_exec(executable, "--reset", env=env)
        assert await reset.wait() == 0
        assert requests[-1] is False

        # Restart while already playing, then close LibreWolf entirely.
        process = await asyncio.create_subprocess_exec(executable, env=env)
        try:
            await eventually(lambda: requests[-1] is True)
            first_bus.disconnect()
            await eventually(lambda: requests[-1] is False)
            # Paused reloads retain the normal state as well.
            count = len(requests)
            events[-1].write(b"configreloaded>>\n")
            await events[-1].drain()
            await eventually(lambda: len(requests) == count + 1)
            assert requests[-1] is False
            # Losing the compositor exits so systemd can reconnect on restart.
            events[-1].close()
            await events[-1].wait_closed()
            assert await asyncio.wait_for(process.wait(), 3) == 1
        finally:
            if process.returncode is None:
                process.terminate()
                await process.wait()
            for bus in buses:
                bus.disconnect()
            control_server.close()
            event_server.close()
            await control_server.wait_closed()
            await event_server.wait_closed()
    print("MPRIS opacity integration checks passed")


async def bounded_main():
    await asyncio.wait_for(main(), 15)


asyncio.run(bounded_main())
