"""
Coordinator module — declares the singleton FastMCP instance.

All tool modules import `mcp` from here and register their tools via
@mcp.tool() decorators. This pattern (borrowed from googleads/google-ads-mcp
and google-marketing-solutions/google_ads_mcp) keeps the server entry point
clean and allows tools to be organized across multiple modules.

The annotation helpers below give every tool a plain title and tell the
client whether it only reads or can change an account. MCP clients and app
directories use these labels to decide when to ask the user first.
"""

from typing import Any

from fastmcp import FastMCP

INSTRUCTIONS = """\
Google Ads tools for accounts the signed-in Google login can reach.

- Start with list_accounts to find customer IDs. Name the account and its ID
  whenever you report its numbers.
- Report only numbers a tool returned. If a tool fails, say so plainly; do not
  estimate or fill in figures.
- Amounts are in each account's own currency, which is not always US dollars.
- Every tool that changes an account previews first and changes nothing. Show
  the user that preview, wait for a clear yes, then call the same tool again
  with the same arguments and confirm=True. A confirm without a matching
  preview is refused.
"""

mcp = FastMCP(
    name="Google Ads MCP (ahmeego.com)",
    instructions=INSTRUCTIONS,
    mask_error_details=False,  # Set True in production for security
)


def read_only(title: str) -> dict[str, Any]:
    """A tool that reads Google Ads data and changes nothing."""
    return {"title": title, "readOnlyHint": True, "openWorldHint": True}


def reference(title: str) -> dict[str, Any]:
    """A tool that returns built-in reference text, with no API call."""
    return {"title": title, "readOnlyHint": True, "openWorldHint": False}


def change(title: str) -> dict[str, Any]:
    """A tool that changes existing settings. Running it twice has the same effect."""
    return {
        "title": title,
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
        "openWorldHint": True,
    }


def create(title: str) -> dict[str, Any]:
    """A tool that adds something new. Running it twice adds it twice."""
    return {
        "title": title,
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }
