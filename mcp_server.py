"""Expose two read-only Slotwise tools to any MCP client.

Run: uv run mcp dev mcp_server.py
"""
import os

from mcp.server import MCPServer

from app.config import Settings
from app.db import make_engine, make_session_factory
from app.permissions import Actor
from app.services import visits

# region: server
mcp = MCPServer("slotwise")
sessions = make_session_factory(make_engine(Settings.from_env().database_url))

# The identity comes from the server's own configuration, never from the model.
ACTOR = Actor(user_id=int(os.environ["MCP_USER_ID"]),
              org_id=int(os.environ["MCP_ORG_ID"]), role="host")


@mcp.tool()
def guests_missing_regulars(below: float = 0.75) -> list[dict]:
    """List regular guests who come less often than `below` (0 to 1)."""
    with sessions() as session:
        return visits.missing_regulars(session, ACTOR, below=min(max(below, 0), 1))
# endregion
