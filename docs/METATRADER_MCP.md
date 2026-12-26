# Developer connections to MetaTrader

These project files configure Claude Code and Codex. They do not install MetaTrader or authorize orders. External MCP tools can operate outside the simulator's governor. Approve only read-only calls. Decline order submission, modification, closure, EA deployment and changes to trading permissions.

1. Invalidate previously shared credentials at their issuers. Generate replacement tokens locally.
2. Verify the local MetaEditor and terminal services on ports 22345 and 22346 and verify the market data service address with the provider before enabling access.
3. Set MT_LOCAL_MCP_TOKEN for the two loopback endpoints and MT_MARKETDATA_MCP_TOKEN for the HTTPS service in the client process environment. Use raw tokens without a Bearer prefix. Never put values in project files, issue text, logs or command history.
4. Launch the client from this trusted project on the machine running the local services. Review project server permissions, then inspect the connection list with /mcp. Use individual approvals and avoid unattended access. Restart after rotating credentials.
5. Clear the variables after use. If running remotely, loopback points to that remote host. Do not expose the local endpoints to the internet.

Run python -m pytest tests/test_mcp_config.py for offline configuration checks. No server connection is required.
