"""MCP tools for the simulated car."""
import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from car import Car
from weather_client import ask_weather_agent

car = Car()

# Host names allowed to reach the server. Render sets RENDER_EXTERNAL_HOSTNAME itself.
public_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
hosts = ["127.0.0.1:*", "localhost:*"] + ([public_host] if public_host else [])

mcp = FastMCP(
    "cabinmate",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(allowed_hosts=hosts),
)


@mcp.tool()
def get_status() -> dict:
    """Read locks, windows, climate, cabin temperature, battery and charging.
    It does not check for faults or warnings; use health_check for that."""
    return car.status()


@mcp.tool()
def lock_doors() -> str:
    """Lock all doors."""
    return car.lock()


@mcp.tool()
def request_unlock() -> str:
    """Ask to unlock the doors. The user must confirm before anything unlocks."""
    return car.request_unlock()


@mcp.tool()
def set_climate(on: bool, temperature: float | None = None) -> str:
    """Turn heating or cooling on or off. Temperature is in Celsius, 16 to 28."""
    return car.set_climate(on, temperature)


@mcp.tool()
def set_windows(open_windows: bool) -> str:
    """Open (true) or close (false) all windows."""
    return car.set_windows(open_windows)


@mcp.tool()
def set_charging(on: bool, limit_percent: int | None = None) -> str:
    """Start or stop charging, with an optional charge limit from 50 to 100."""
    return car.set_charging(on, limit_percent)


@mcp.tool()
def health_check() -> dict:
    """Check the car for faults: tyre pressures and warnings. Always use this when asked
    whether anything is wrong, or about problems, health or maintenance."""
    return car.health_check()


@mcp.tool()
async def check_weather(city: str = "Zwickau") -> str:
    """Ask the weather agent (over A2A) whether rain is likely at the car's city."""
    return await ask_weather_agent(city)
