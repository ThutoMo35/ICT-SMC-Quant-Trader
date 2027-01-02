# Exact code-fitness baseline (30 December 2026)

Audited commit: `b0fe77c4031129b2178c9defcc5bb3f07b45649b`.
This is a point-in-time audit, not a certification of trading profitability
or deployment readiness. Subsequent changes require independent regression.

- 622 tracked files, 45,844 indexed source/configuration lines; 338 Python
  files and 406,376 Python lexical tokens parsed. JS/TS, CSS, JSON, CSV,
  YAML, TOML and HTML parsing passed. Native MQL delimiter checks are
  lexical, not proof of a successful Windows compilation.
- 1,231 regression tests passed, five skipped; 446 integration probes
  passed across 23 layers. Frontend build and type checks passed.
- Core statement coverage 13,383/15,676 (85.37%); branch coverage
  4,295/6,064 (70.83%). Scripts 1,158/3,532 statements and 309/1,178
  branches. These are exercised lines/branches, not semantic proof.
- Three core modules had no measured regression execution: MCP gateway,
  capital preservation and quant margin research. One exact normalized
  function-body duplicate; 70 E/F complexity blocks for review. Static
  analyzer findings are review candidates, not demonstrated exploits.
- Installed audited Python and locked npm dependency sets had zero known
  advisories detected at audit time; unpublished local package and
  quarantined optional media do not have a release clearance.
- Required exact-head hosted workflows passed; optional media failed and
  remains quarantined. No actual broker fills or production approval.

The confirmed and candidate findings are tracked as F28–F36 in the
existing [failed-task recovery register](failed_task_recovery_register.csv)
rather than new duplicate subsystem work. F27 was independently assigned
to the durable-risk observation-time fix in v0.3.41.
