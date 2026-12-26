"""Run the Content Studio MCP server over stdio, for MCP clients that launch a local command.

    python -m server.mcp_stdio        (run from the content-studio-agent folder)
"""

from .mcp_server import mcp

if __name__ == "__main__":
    mcp.run("stdio")
