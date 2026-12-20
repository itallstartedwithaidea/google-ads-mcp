"""
Offline checks. Queries are tested against the field definitions that ship with
the google-ads library, so a renamed or removed field fails here first.
"""

import asyncio
import inspect
import re
from unittest.mock import MagicMock

import pytest
from fastmcp.exceptions import ToolError
from google.ads.googleads.client import GoogleAdsClient
from google.oauth2.credentials import Credentials

import ads_mcp.server  # noqa: F401  (registers the tools)
from ads_mcp import auth, utils
from ads_mcp.tools import audit, core, write


def _real_client():
    return GoogleAdsClient(
        credentials=Credentials("x"),
        developer_token="x",
        login_customer_id="1111111111",
        use_proto_plus=True,
    )


ROW = type(_real_client().get_type("GoogleAdsRow"))


def field_exists(path: str) -> bool:
    desc = ROW.pb(ROW()).DESCRIPTOR
    for part in path.split("."):
        field = desc.fields_by_name.get(part) or desc.fields_by_name.get(part + "_")
        if field is None:
            return False
        desc = field.message_type
    return True


REPORTS = [
    (core.get_campaign_performance, {"days": 90}),
    (core.get_keyword_performance, {"days": 90}),
    (core.get_search_terms, {}),
    (core.get_ad_performance, {}),
    (core.get_account_budget_summary, {}),
    (audit.get_auction_insights, {"campaign_id": "5"}),
    (audit.get_change_history, {"resource_type": "CAMPAIGN"}),
    (audit.get_device_performance, {}),
    (audit.get_geo_performance, {}),
    (audit.get_recommendations, {"recommendation_type": "KEYWORD"}),
    (audit.get_pmax_performance, {}),
    (audit.get_impression_share, {}),
]


@pytest.mark.parametrize("tool, kwargs", REPORTS, ids=lambda v: getattr(v, "__name__", ""))
def test_report_queries_use_real_fields(monkeypatch, tool, kwargs):
    queries = []

    def fake(customer_id, query, login_customer_id=None):
        queries.append(query)
        return []

    monkeypatch.setattr(core, "_run_search", fake)
    monkeypatch.setattr(audit, "_search", fake)
    tool("123-456-7890", **kwargs)
    assert queries
    for query in queries:
        plain = re.sub(r"'[^']*'", "", query)
        fields = re.findall(r"[a-z_]+(?:\.[a-z_0-9]+)+", plain)
        assert [f for f in fields if not field_exists(f)] == []
        assert field_exists(re.search(r"FROM (\w+)", query).group(1))
        assert "LAST_90_DAYS" not in query


def test_list_accounts_keeps_going_past_a_closed_account(monkeypatch):
    monkeypatch.setattr(core, "list_accessible_customers", lambda: ["1", "2"])

    def fake(customer_id, query, login_customer_id=None):
        if customer_id.endswith("1"):
            raise ToolError("CUSTOMER_NOT_ENABLED")
        return [{"customer.id": 2, "customer.descriptive_name": "Open", "customer.manager": False}]

    monkeypatch.setattr(core, "_run_search", fake)
    result = core.list_accounts()
    assert result["total"] == 2
    assert "CUSTOMER_NOT_ENABLED" in result["accounts"][0]["error"]
    assert result["accounts"][1]["name"] == "Open"


def test_login_override_does_not_stick(monkeypatch):
    shared = _real_client()
    monkeypatch.setattr(utils, "get_ads_client", lambda: shared)
    assert utils.client_for("222-222-2222").login_customer_id == "2222222222"
    assert utils.client_for().login_customer_id == "1111111111"


def test_date_range_counts_days():
    start, end = utils.date_range(1)
    assert start == end
    with pytest.raises(ToolError):
        utils.date_range(0)


def test_env_credentials(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "_cached_client", None)
    monkeypatch.setattr(auth, "CREDENTIALS_YAML", str(tmp_path / "none.yaml"))
    monkeypatch.setattr(auth, "OAUTH_CONFIG_PATH", "")
    monkeypatch.setattr(auth, "DEVELOPER_TOKEN", "")
    with pytest.raises(OSError):
        auth.get_ads_client()
    seen = {}
    monkeypatch.setattr(
        auth.GoogleAdsClient, "load_from_dict", lambda cfg: seen.update(cfg) or "client"
    )
    for name in ("DEVELOPER_TOKEN", "ENV_CLIENT_ID", "ENV_CLIENT_SECRET", "ENV_REFRESH_TOKEN"):
        monkeypatch.setattr(auth, name, "v")
    monkeypatch.setattr(auth, "LOGIN_CUSTOMER_ID", "123-456-7890")
    assert auth.get_ads_client() == "client"
    assert seen["login_customer_id"] == "1234567890"


def test_writes_are_dry_run_by_default():
    for name, fn in inspect.getmembers(write, inspect.isfunction):
        params = inspect.signature(fn).parameters
        if "confirm" in params and not name.startswith("_"):
            assert params["confirm"].default is False, name


def test_tools_are_registered():
    from ads_mcp.coordinator import mcp

    tools = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"list_accounts", "get_auction_insights", "update_campaign_budget"} <= tools


WRITES = (
    [
        (write.update_campaign_budget, {"campaign_id": "1", "new_daily_budget_dollars": 5.0}),
        (write.update_campaign_status, {"campaign_id": "1", "status": "PAUSED"}),
        (write.update_ad_group_status, {"ad_group_id": "1", "status": "PAUSED"}),
        (
            write.update_keyword_bid,
            {"ad_group_id": "1", "criterion_id": "2", "cpc_bid_dollars": 1.5},
        ),
        (
            write.add_keywords,
            {"ad_group_id": "1", "keywords": [{"keyword": "shoes", "match_type": "EXACT"}]},
        ),
        (write.add_negative_keywords, {"campaign_id": "1", "keywords": ["free"]}),
        (
            write.remove_negative_keyword,
            {"resource_name": "customers/1234567890/campaignCriteria/1~2"},
        ),
        (write.create_ad_group, {"campaign_id": "1", "name": "A", "cpc_bid_dollars": 1.0}),
    ]
    + [
        (
            write.create_campaign,
            {
                "name": "C",
                "campaign_type": kind,
                "daily_budget_dollars": 10.0,
                "bidding_strategy": strategy,
                "target_cpa": 5.0,
                "target_roas": 2.0,
                "geo_targets": ["2840"],
                "start_date": "2030-01-01",
                "end_date": "2030-02-01",
            },
        )
        for kind, strategy in [
            ("SEARCH", "MAXIMIZE_CONVERSIONS"),
            ("DISPLAY", "TARGET_CPA"),
            ("SEARCH", "TARGET_ROAS"),
            ("SEARCH", "MANUAL_CPC"),
            ("SEARCH", "MAXIMIZE_CLICKS"),
            ("PERFORMANCE_MAX", "MAXIMIZE_CONVERSION_VALUE"),
        ]
    ]
    + [
        (
            write.switch_bidding_strategy,
            {
                "campaign_id": "1",
                "new_strategy": strategy,
                "target_cpa": 5.0,
                "target_roas": 2.0,
                "max_cpc_limit": 3.0,
            },
        )
        for strategy in (
            "MAXIMIZE_CONVERSIONS",
            "MAXIMIZE_CONVERSION_VALUE",
            "TARGET_CPA",
            "TARGET_ROAS",
            "MAXIMIZE_CLICKS",
            "MANUAL_CPC",
        )
    ]
)


@pytest.mark.parametrize("tool, kwargs", WRITES, ids=lambda v: getattr(v, "__name__", ""))
def test_confirmed_writes_build_valid_requests(monkeypatch, tool, kwargs):
    """Build the real request objects, but send them to a stand-in service."""
    client = _real_client()
    service = MagicMock()
    for method in ("campaign_path", "ad_group_path", "ad_group_criterion_path"):
        getattr(service, method).side_effect = lambda *a: "customers/" + "/".join(map(str, a))
    service.mutate_campaign_budgets.return_value.results = [MagicMock(resource_name="customers/b")]
    service.mutate_campaigns.return_value.results = [
        MagicMock(resource_name="customers/1/campaigns/9")
    ]
    row = MagicMock()
    row.campaign.campaign_budget = "customers/b"
    service.search.side_effect = lambda **k: [row]
    monkeypatch.setattr(client, "get_service", lambda *a, **k: service)
    monkeypatch.setattr(write, "client_for", lambda login=None: client)
    assert tool("1234567890", **kwargs)["dry_run"]
    result = tool("1234567890", confirm=True, **kwargs)
    assert not result.get("dry_run")
    assert "error" not in result


def test_confirm_needs_a_matching_preview(monkeypatch):
    monkeypatch.delenv("GADS_MCP_ALLOW_UNPREVIEWED", raising=False)
    monkeypatch.setattr(write, "_previews", {})
    sent = MagicMock()
    monkeypatch.setattr(write, "client_for", lambda login=None: sent)
    args = {"campaign_id": "1", "status": "PAUSED"}
    with pytest.raises(ToolError, match="not been previewed"):
        write.update_campaign_status("1234567890", confirm=True, **args)
    write.update_campaign_status("1234567890", **args)
    with pytest.raises(ToolError, match="not been previewed"):
        write.update_campaign_status("1234567890", campaign_id="2", status="PAUSED", confirm=True)
    sent.get_service.assert_not_called()


def test_preview_is_used_once_and_expires(monkeypatch):
    monkeypatch.delenv("GADS_MCP_ALLOW_UNPREVIEWED", raising=False)
    monkeypatch.setattr(write, "_previews", {})
    monkeypatch.setattr(write, "client_for", lambda login=None: MagicMock())
    args = {"campaign_id": "1", "status": "ENABLED"}
    write.update_campaign_status("1234567890", **args)
    write.update_campaign_status("1234567890", confirm=True, **args)
    with pytest.raises(ToolError):
        write.update_campaign_status("1234567890", confirm=True, **args)
    now = write.time.time()
    write.update_campaign_status("1234567890", **args)
    monkeypatch.setattr(write.time, "time", lambda: now + write.PREVIEW_TTL_SECONDS + 1)
    with pytest.raises(ToolError):
        write.update_campaign_status("1234567890", confirm=True, **args)


def test_every_tool_has_a_title_and_safety_labels():
    from ads_mcp.coordinator import mcp

    for tool in asyncio.run(mcp.list_tools()):
        assert tool.annotations, tool.name
        a = tool.annotations.model_dump(by_alias=True)
        assert a["title"], tool.name
        writes = tool.name in {
            n
            for n, f in inspect.getmembers(write, inspect.isfunction)
            if "confirm" in inspect.signature(f).parameters and not n.startswith("_")
        }
        assert a["readOnlyHint"] is (not writes), tool.name
        if writes:
            assert a["destructiveHint"] is True, tool.name
