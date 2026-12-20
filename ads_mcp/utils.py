"""
Shared utilities for Google Ads MCP.

format_value / format_row adapted from googleads/google-ads-mcp (utils.py)
and google-marketing-solutions/google_ads_mcp (tools/api.py).
Both repos solve the proto → Python dict serialization problem; this
implementation consolidates them with support for Repeated fields (repo3).
"""

import copy
import json
import logging
from datetime import date, timedelta
from typing import Any

import proto
from fastmcp.exceptions import ToolError
from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.util import get_nested_attr

from ads_mcp.auth import get_ads_client, normalize_customer_id

logger = logging.getLogger(__name__)


def format_value(value: Any) -> Any:
    """
    Recursively serialize a proto value to a plain Python type.

    Handles:
    - proto.Enum → name string (repo2 pattern)
    - proto.Message → dict via JSON round-trip (repo3 pattern, avoids
      serialization edge-cases with nested messages)
    - proto.marshal.collections.repeated.Repeated → list (repo3 addition)
    - Everything else → pass-through
    """
    if isinstance(value, proto.marshal.collections.repeated.Repeated):
        return [format_value(i) for i in value]
    if isinstance(value, proto.Message):
        return json.loads(proto.Message.to_json(value, use_integers_for_enums=False))
    if isinstance(value, proto.Enum):
        return value.name
    return value


def format_row(row: proto.Message, fields: list[str]) -> dict[str, Any]:
    """Build a plain dict from a search result row given a list of field paths."""
    return {field: format_value(get_nested_attr(row, field)) for field in fields}


def micros_to_currency(micros: int, decimals: int = 2) -> float:
    """Convert Google Ads micros to currency units (1_000_000 micros = 1 unit)."""
    return round(micros / 1_000_000, decimals)


def money(amount: float) -> str:
    """
    Format an amount for a preview or receipt.

    Amounts are in the account's own currency, which is often not US dollars,
    so no currency symbol is assumed.
    """
    return f"{amount:.2f} (account currency)"


def date_range(days: int) -> tuple[str, str]:
    """
    Return (start, end) as YYYY-MM-DD for the last N full days, ending yesterday.

    GAQL has no LAST_90_DAYS literal, so every tool uses explicit dates. This
    also lets callers ask for any number of days.
    """
    if days < 1:
        raise ToolError("days must be 1 or more.")
    end = date.today() - timedelta(days=1)
    return (end - timedelta(days=days - 1)).isoformat(), end.isoformat()


def client_for(login_customer_id: str | None = None) -> GoogleAdsClient:
    """
    Return the shared client, or a copy that signs in through another manager.

    The override must not be set on the shared client: it would stay in place
    for every later call.
    """
    client = get_ads_client()
    if not login_customer_id:
        return client
    client = copy.copy(client)
    client.login_customer_id = normalize_customer_id(login_customer_id)
    return client
