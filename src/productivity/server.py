from mcp.server import MCPServer

from productivity.planned_blocks import list_planned_blocks

server = MCPServer("productivity")
server.tool(
    description="Read timed productivity calendar blocks intersecting a local date (YYYY-MM-DD).",
    structured_output=True,
)(list_planned_blocks)


@server.tool()
def connection_check() -> dict[str, str]:
    """Check that the productivity MCP server is reachable."""
    return {"status": "ok"}


def main() -> None:
    server.run(transport="stdio")
