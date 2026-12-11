"""MCP server exposing the purifier to AI agents such as Claude.

Run with the simulator (no hardware):
    purifier-mcp --simulate

Run against the real ESP32:
    PURIFIER_HOST=purifier.local PURIFIER_KEY=<api key> purifier-mcp
"""

from __future__ import annotations

import argparse
import os
from typing import Literal

from mcp.server.mcpserver import MCPServer

from .backends import ESPHomePurifier, SimulatedPurifier
from .controller import ControlError, PurifierController
from .model import Speed

mcp = MCPServer(
    "muji-purifier",
    instructions=(
        "Controls a Muji Jet Cleaning air purifier. Every action reads the purifier's "
        "status LEDs afterwards, so the returned state is what the device actually shows. "
        "Call get_status before acting if you are unsure of the current state."
    ),
)
_controller: PurifierController | None = None


def _ctrl() -> PurifierController:
    if _controller is None:
        raise RuntimeError("Server not initialised")
    return _controller


async def _run(coro) -> dict:
    try:
        state = await coro
        return {"ok": True, "state": state.to_dict()}
    except (ControlError, ValueError) as e:
        return {"ok": False, "error": str(e)}


@mcp.tool()
async def get_status() -> dict:
    """Read the purifier's current state from its status LEDs."""
    return await _run(_ctrl().status())


@mcp.tool()
async def set_power(on: bool) -> dict:
    """Turn the purifier on or off."""
    return await _run(_ctrl().set_power(on))


@mcp.tool()
async def set_speed(speed: Literal["1", "2", "3", "auto"]) -> dict:
    """Set fan speed: 1 (quiet), 2, 3 (max), or auto (follows the air-quality sensor)."""
    return await _run(_ctrl().set_speed(Speed(speed)))


@mcp.tool()
async def set_jet_clean(on: bool) -> dict:
    """Turn jet clean (short high-power boost) on or off."""
    return await _run(_ctrl().set_jet_clean(on))


@mcp.tool()
async def set_timer(hours: Literal[0, 1, 2, 4]) -> dict:
    """Set the off-timer in hours. 0 clears the timer."""
    return await _run(_ctrl().set_timer(hours))


def main() -> None:
    global _controller
    p = argparse.ArgumentParser(description="MCP server for a modded Muji air purifier")
    p.add_argument("--simulate", action="store_true", help="use the simulator instead of hardware")
    args = p.parse_args()

    if args.simulate or not os.environ.get("PURIFIER_HOST"):
        backend = SimulatedPurifier()
    else:
        backend = ESPHomePurifier(os.environ["PURIFIER_HOST"], os.environ.get("PURIFIER_KEY"))
    _controller = PurifierController(backend)
    mcp.run()


if __name__ == "__main__":
    main()
