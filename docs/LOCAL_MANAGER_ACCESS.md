# Read-only broker manager

Run ict-smc-broker-manager in a private interactive terminal. Paste its temporary code into the manager access code field on the displayed loopback page. Keep the terminal and code private. Restart the manager to revoke the code. Closing the page clears the in-page input. Do not expose the port through a proxy. The manager refuses redirected output to avoid logging the code.

MT4 heartbeat requests retain the separate pairing token. Neither token grants trading permissions. MT5 polling errors invalidate displayed account data. Reconnect after a poll failure. This is a single-operator local tool with no protection against compromise of the host.
