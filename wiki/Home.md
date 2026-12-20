# googleadsagent-mcp

An MCP (Model Context Protocol) server + standalone agent SDK for the Google Ads API.

Built by [googleadsagent.ai](https://googleadsagent.ai) · MIT License

## What is this?

This package gives any MCP-compatible AI client (Claude Desktop, Claude Code, Cursor, OpenAI Agents SDK, LangChain) full read/write access to Google Ads accounts via the Google Ads API v23.

- **23 tools** covering campaign performance, keyword analysis, budget management, auction insights, and more
- **Write tools** are dry-run by default — nothing changes until you pass `confirm=True`
- **Works with every MCP client** — stdio for desktop apps, HTTP SSE for remote/cloud

## Pages

- [[Installation]] — install from PyPI or source, configure your MCP client
- [[Tool Reference]] — every tool with parameters and examples
- [[Connecting to Google Ads API]] — get your Developer Token, OAuth credentials, and Refresh Token
- [[Publishing to PyPI]] — how releases work with trusted publishing

## Where it is listed

- [Official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.itallstartedwithaidea/google-ads-mcp): `io.github.itallstartedwithaidea/google-ads-mcp`
- [Glama](https://glama.ai/mcp/servers/itallstartedwithaidea/google-ads-mcp)
- [PyPI](https://pypi.org/project/googleadsagent-mcp/): `googleadsagent-mcp`
- Submitted Dec 20, 2026: MCPServers.org, MCP.directory. The full status list is on the [ahmeego wiki](https://github.com/itallstartedwithaidea/googleadsagent-site/wiki/MCP-Directory-Listings).
