from mcp.server import MCPServer

server = MCPServer("productivity")


@server.tool()
def connection_check() -> dict[str, str]:
    """Check that the productivity MCP server is reachable."""
    return {"status": "ok"}


def main() -> None:
    server.run(transport="stdio")
