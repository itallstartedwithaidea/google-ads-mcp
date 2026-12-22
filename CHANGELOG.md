# Changelog

## 1.1.1 - 2026-12-21

### Changed
- The command-line agent (`scripts/cli.py`) uses Claude Sonnet 5.6 by default. Use `--model claude-opus-5-6` for Opus. The MCP server and its tools are unchanged.

## 1.1.0 - 2026-12-20

### Added
- Every tool has a plain title and MCP safety labels: read-only tools say so, and write tools are marked as changing the account.
- Server instructions for the AI client: name the account, report only numbers a tool returned, amounts are in the account's currency, and show each preview and wait for a yes.

### Changed
- A write with `confirm=True` runs only if the same call was previewed in the last 30 minutes. Skipping the preview, or changing an argument after it, is refused and nothing changes. Set `GADS_MCP_ALLOW_UNPREVIEWED=1` to turn this off for trusted scripts.
- Links now point to ahmeego.com. googleadsagent.ai still redirects there.
- Needs fastmcp 2.10 or later.

## 1.0.3 - 2026-12-20

### Added
- Listed in the official MCP Registry as `io.github.itallstartedwithaidea/google-ads-mcp`.
- `googleadsagent-mcp` command, so `uvx googleadsagent-mcp` starts the server. `gads-mcp` still works.

## 1.0.2 - 2026-12-19

### Fixed
- Budget, bid and target CPA previews no longer print "$" on accounts in other currencies. They say "account currency".

## 1.0.1 - 2026-12-10

### Fixed
- `get_keyword_performance` asks for quality score where the API keeps it (#3).
- `get_recommendations` reads the impact field in its current form (#3).
- `list_accounts` lists closed, suspended and not-yet-enabled accounts with an `error` note and carries on (#3).
- `get_auction_insights` queried a table that does not exist. It now uses the campaign auction insights fields. Google only returns them to developer tokens it has approved for this.
- 90-day reports failed because Google has no `LAST_90_DAYS` range. Every report now uses dates and accepts any number of days.
- `get_change_history` filters on the change date, which is the only date that table supports.
- `create_campaign` works with the current API: start and end dates, Maximize Clicks, and the EU political ads answer Google now requires. It checks your inputs before it creates the budget.
- `switch_bidding_strategy` works for Maximize Clicks and names the exact fields it changes.
- Setting `login_customer_id` on one call no longer changes the manager account for later calls.
- Credentials in `GOOGLE_ADS_*` environment variables work. They were documented but never read.
- Enum values come back as names when you sign in with OAuth or an access token.

### Changed
- The example agent (`scripts/cli.py`) and `scripts/validate.py` use Claude Sonnet 5.5 and Haiku 5.5.
- Version goes from 0.2.0 to 1.0.1 because PyPI already has 1.0.0.
- Needs `google-ads` 30 or later.
- Added tests that check every report query and every write request against the API definitions, without an account.
