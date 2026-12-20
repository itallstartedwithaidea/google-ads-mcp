"""
Audit tools for Google Ads MCP.

Covers tools that go beyond standard performance reporting into competitive
intelligence, account governance, and optimization signals.

Sources:
- cohnen/mcp-google-ads (R1)                 → auction_insight field awareness
- google-ads-api-agent (R5 / your own repo)  → auction_insights_reporter,
                                               change_history_auditor,
                                               device_performance_manager,
                                               geo_location_manager,
                                               pmax_enhanced_reporting,
                                               recommendations_manager
"""

import logging
from datetime import date, timedelta
from typing import Any

from fastmcp.exceptions import ToolError

from ads_mcp.auth import normalize_customer_id
from ads_mcp.coordinator import mcp, read_only
from ads_mcp.utils import client_for, date_range, format_row, micros_to_currency

logger = logging.getLogger(__name__)


# ─── Internal search helper ───────────────────────────────────────────────────


def _search(
    customer_id: str,
    query: str,
    login_customer_id: str | None = None,
) -> list[dict[str, Any]]:
    from google.ads.googleads.errors import GoogleAdsException

    client = client_for(login_customer_id)

    ga_service = client.get_service("GoogleAdsService")
    try:
        stream = ga_service.search_stream(
            customer_id=normalize_customer_id(customer_id),
            query=query,
        )
        rows: list[dict[str, Any]] = []
        for batch in stream:
            for row in batch.results:
                rows.append(format_row(row, batch.field_mask.paths))
        return rows
    except GoogleAdsException as exc:
        raise ToolError("\n".join(str(e) for e in exc.failure.errors)) from exc


# ─── Auction Insights ─────────────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Auction insights"))
def get_auction_insights(
    customer_id: str,
    days: int = 30,
    campaign_id: str | None = None,
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return competitive auction insights — impression share, overlap rate,
    position above rate, and outranking share for competing domains.

    This is the primary competitive intelligence tool. Shows where your ads
    appear relative to competitors in the same auctions.

    Args:
        customer_id: Google Ads account ID.
        days: How many days to look back, ending yesterday. Defaults to 30.
        campaign_id: Optional — filter to a single campaign.
        login_customer_id: Optional MCC ID.

    Key metrics:
        impression_share   — % of eligible impressions you won
        overlap_rate       — % of impressions where competitor also showed
        position_above_rate — % of shared auctions competitor ranked above you
        top_of_page_rate   — % of impressions at top of page
        outranking_share   — % of auctions you outranked them OR they didn't show

    Google only returns these fields to developer tokens it has approved for
    Auction Insights. Other tokens get an access error.

    Source: google-ads-api-agent/actions/sub-agents/reporting/05_auction_insights_reporter.py
    """
    start, end = date_range(days)

    where = f"segments.date BETWEEN '{start}' AND '{end}'"
    if campaign_id:
        where += f" AND campaign.id = {campaign_id}"

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            segments.auction_insight_domain,
            metrics.auction_insight_search_impression_share,
            metrics.auction_insight_search_overlap_rate,
            metrics.auction_insight_search_position_above_rate,
            metrics.auction_insight_search_top_impression_percentage,
            metrics.auction_insight_search_absolute_top_impression_percentage,
            metrics.auction_insight_search_outranking_share
        FROM campaign
        WHERE {where}
        LIMIT 500
    """

    rows = _search(customer_id, query, login_customer_id)

    # Format as percentages — raw values are 0.0–1.0 fractions
    for r in rows:
        for pct_field in [
            "metrics.auction_insight_search_impression_share",
            "metrics.auction_insight_search_overlap_rate",
            "metrics.auction_insight_search_position_above_rate",
            "metrics.auction_insight_search_top_impression_percentage",
            "metrics.auction_insight_search_absolute_top_impression_percentage",
            "metrics.auction_insight_search_outranking_share",
        ]:
            raw = r.get(pct_field)
            if raw is not None:
                try:
                    r[pct_field + "_pct"] = round(float(raw) * 100, 1)
                except (TypeError, ValueError):
                    pass

    return {
        "data": rows,
        "date_range": f"{start} to {end}",
        "customer_id": normalize_customer_id(customer_id),
        "note": (
            "Fields ending in _pct are percentages (0–100)."
            " segments.auction_insight_domain is the competitor's domain."
        ),
    }


# ─── Change History ───────────────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Change history"))
def get_change_history(
    customer_id: str,
    days: int = 7,
    resource_type: str | None = None,
    limit: int = 500,
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return account change history — who changed what, when, and what it changed from/to.

    Invaluable for audits, debugging performance drops, and tracking unauthorized changes.

    Args:
        customer_id: Google Ads account ID.
        days: How many days to look back, 1 to 30, including today. Defaults to 7.
        resource_type: Optional filter — 'CAMPAIGN', 'AD_GROUP', 'AD', 'AD_GROUP_CRITERION',
                       'CAMPAIGN_CRITERION', 'CAMPAIGN_BUDGET', 'BIDDING_STRATEGY'
        limit: Max rows. API hard limit is 10,000.
        login_customer_id: Optional MCC ID.

    Source: google-ads-api-agent/actions/sub-agents/reporting/06_change_history_auditor.py
    """
    if not 1 <= days <= 30:
        raise ToolError("Google keeps 30 days of change history. Use days from 1 to 30.")
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    end = date.today().isoformat()
    limit = min(limit, 10000)  # API hard cap

    where = (
        f"change_event.change_date_time >= '{start} 00:00:00'"
        f" AND change_event.change_date_time <= '{end} 23:59:59'"
    )
    if resource_type:
        where += f" AND change_event.change_resource_type = '{resource_type}'"

    query = f"""
        SELECT
            change_event.change_date_time,
            change_event.change_resource_type,
            change_event.resource_change_operation,
            change_event.changed_fields,
            change_event.user_email,
            change_event.client_type,
            change_event.campaign,
            change_event.ad_group
        FROM change_event
        WHERE {where}
        ORDER BY change_event.change_date_time DESC
        LIMIT {limit}
    """

    rows = _search(customer_id, query, login_customer_id)
    return {
        "data": rows,
        "date_range": f"{start} to {end}",
        "count": len(rows),
        "note": (
            "user_email is empty for API/script changes."
            " changed_fields lists proto field paths that were modified."
        ),
    }


# ─── Device Performance ───────────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Device performance"))
def get_device_performance(
    customer_id: str,
    days: int = 30,
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return campaign performance segmented by device — MOBILE, DESKTOP, TABLET.

    Use this to identify bid adjustment opportunities and diagnose mobile
    vs. desktop conversion rate gaps.

    Args:
        customer_id: Google Ads account ID.
        days: How many days to look back, ending yesterday. Defaults to 30.
        login_customer_id: Optional MCC ID.

    Source: google-ads-api-agent/actions/main-agent/23_device_performance_manager.py
    """
    start, end = date_range(days)

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            campaign.status,
            segments.device,
            metrics.impressions,
            metrics.clicks,
            metrics.ctr,
            metrics.average_cpc,
            metrics.cost_micros,
            metrics.conversions,
            metrics.conversions_value,
            metrics.cost_per_conversion
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.status != 'REMOVED'
          AND metrics.impressions > 0
        ORDER BY metrics.cost_micros DESC
        LIMIT 1000
    """

    rows = _search(customer_id, query, login_customer_id)
    for r in rows:
        cost_micros = r.get("metrics.cost_micros", 0) or 0
        r["metrics.cost"] = micros_to_currency(int(cost_micros))

    return {"data": rows, "date_range": f"{start} to {end}"}


# ─── Geographic Performance ───────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Location performance"))
def get_geo_performance(
    customer_id: str,
    days: int = 30,
    geo_level: str = "country",
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return performance segmented by geographic location.

    Args:
        customer_id: Google Ads account ID.
        days: How many days to look back, ending yesterday. Defaults to 30.
        geo_level: 'country', 'region', or 'city'. Defaults to 'country'.
        login_customer_id: Optional MCC ID.

    Use to identify top-performing cities/regions, find areas to exclude,
    and discover geo expansion opportunities.

    Source: google-ads-api-agent/actions/main-agent/22_geo_location_manager.py
    """
    start, end = date_range(days)

    level_map = {
        "country": "geographic_view.country_criterion_id",
        "region": "geographic_view.resource_name",
        "city": "geographic_view.resource_name",
    }
    _geo_field = level_map.get(geo_level, "geographic_view.country_criterion_id")

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            geographic_view.country_criterion_id,
            geographic_view.location_type,
            metrics.impressions,
            metrics.clicks,
            metrics.ctr,
            metrics.cost_micros,
            metrics.conversions,
            metrics.conversions_value
        FROM geographic_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND metrics.impressions > 0
        ORDER BY metrics.cost_micros DESC
        LIMIT 1000
    """

    rows = _search(customer_id, query, login_customer_id)
    for r in rows:
        cost_micros = r.get("metrics.cost_micros", 0) or 0
        r["metrics.cost"] = micros_to_currency(int(cost_micros))

    return {
        "data": rows,
        "date_range": f"{start} to {end}",
        "note": (
            "country_criterion_id maps to geo target constants."
            " Use execute_gaql on geo_target_constant to resolve names."
        ),
    }


# ─── Recommendations ─────────────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Google's recommendations"))
def get_recommendations(
    customer_id: str,
    recommendation_type: str | None = None,
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return Google's optimization recommendations for the account.

    Args:
        customer_id: Google Ads account ID.
        recommendation_type: Optional filter — e.g. 'KEYWORD', 'BID', 'TARGET_CPA_OPT_IN',
                             'ENHANCED_CPC_OPT_IN', 'MOVE_UNUSED_BUDGET', 'SITELINK_ASSET',
                             'CALL_ASSET', 'CALLOUT_ASSET'. Leave None for all types.
        login_customer_id: Optional MCC ID.

    Returns recommendations with type, impact score, and recommended action.
    Use `apply_recommendation()` (write tool) to act on specific recommendations.

    Source: google-ads-api-agent/actions/main-agent/20_recommendations_manager.py
    """
    where = "recommendation.dismissed = FALSE"
    if recommendation_type:
        where += f" AND recommendation.type = '{recommendation_type}'"

    query = f"""
        SELECT
            recommendation.resource_name,
            recommendation.type,
            recommendation.impact,
            campaign.id,
            campaign.name
        FROM recommendation
        WHERE {where}
        LIMIT 500
    """

    rows = _search(customer_id, query, login_customer_id)
    return {
        "data": rows,
        "count": len(rows),
        "note": "resource_name is needed to apply or dismiss a recommendation via the write tools.",
    }


# ─── PMax Enhanced Reporting ──────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Performance Max results"))
def get_pmax_performance(
    customer_id: str,
    days: int = 30,
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return Performance Max campaign and asset group performance.

    PMax requires separate queries for campaign-level and asset-group-level data
    since asset groups can't be joined to standard metrics in a single query.

    Args:
        customer_id: Google Ads account ID.
        days: How many days to look back, ending yesterday. Defaults to 30.
        login_customer_id: Optional MCC ID.

    Returns both campaign-level aggregates and per-asset-group breakdowns.

    Source: google-ads-api-agent/actions/sub-agents/reporting/07_pmax_enhanced_reporting.py
    """
    start, end = date_range(days)

    # Campaign-level PMax metrics
    campaign_query = f"""
        SELECT
            campaign.id,
            campaign.name,
            campaign.status,
            campaign.advertising_channel_type,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.conversions_value,
            metrics.ctr
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'PERFORMANCE_MAX'
          AND campaign.status != 'REMOVED'
        ORDER BY metrics.cost_micros DESC
        LIMIT 50
    """

    # Asset group level
    asset_group_query = f"""
        SELECT
            campaign.id,
            campaign.name,
            asset_group.id,
            asset_group.name,
            asset_group.status,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions,
            metrics.conversions_value
        FROM asset_group
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'PERFORMANCE_MAX'
          AND asset_group.status != 'REMOVED'
        ORDER BY metrics.cost_micros DESC
        LIMIT 200
    """

    campaign_rows = _search(customer_id, campaign_query, login_customer_id)
    asset_rows = _search(customer_id, asset_group_query, login_customer_id)

    for r in campaign_rows:
        cost_micros = r.get("metrics.cost_micros", 0) or 0
        r["metrics.cost"] = micros_to_currency(int(cost_micros))
    for r in asset_rows:
        cost_micros = r.get("metrics.cost_micros", 0) or 0
        r["metrics.cost"] = micros_to_currency(int(cost_micros))

    return {
        "campaigns": campaign_rows,
        "asset_groups": asset_rows,
        "date_range": f"{start} to {end}",
    }


# ─── Impression Share ─────────────────────────────────────────────────────────


@mcp.tool(annotations=read_only("Impression share"))
def get_impression_share(
    customer_id: str,
    days: int = 30,
    login_customer_id: str | None = None,
) -> dict[str, Any]:
    """
    Return search impression share and lost IS reasons by campaign.

    Shows what % of eligible impressions you're winning and whether you're
    losing to budget constraints or ad rank. Critical for scaling decisions.

    Args:
        customer_id: Google Ads account ID.
        days: How many days to look back, ending yesterday. Defaults to 30.
        login_customer_id: Optional MCC ID.
    """
    start, end = date_range(days)

    query = f"""
        SELECT
            campaign.id,
            campaign.name,
            campaign.status,
            metrics.search_impression_share,
            metrics.search_rank_lost_impression_share,
            metrics.search_budget_lost_impression_share,
            metrics.search_top_impression_share,
            metrics.search_absolute_top_impression_share,
            metrics.cost_micros,
            metrics.impressions,
            metrics.clicks,
            metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND campaign.status = 'ENABLED'
          AND metrics.impressions > 0
        ORDER BY metrics.cost_micros DESC
        LIMIT 200
    """

    rows = _search(customer_id, query, login_customer_id)
    for r in rows:
        cost_micros = r.get("metrics.cost_micros", 0) or 0
        r["metrics.cost"] = micros_to_currency(int(cost_micros))

    return {
        "data": rows,
        "date_range": f"{start} to {end}",
        "note": (
            "search_rank_lost_impression_share = lost to ad rank (quality/bid)."
            " search_budget_lost_impression_share = lost to budget."
        ),
    }
