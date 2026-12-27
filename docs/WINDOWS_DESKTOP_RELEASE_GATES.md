# Windows desktop release gates

The imported Reznikov APEX frontend is the primary application UI. The existing loopback broker manager is a diagnostic fallback, not the product shell. Preserve upstream attribution, orb, graph and pulse effects.

## Current verified source gaps
- release_installer.py excludes frontend from release copying and launches the broker HTML in a detached server.
- frontend/app/page.tsx only connects status; most modules have no backend integration.
- Detached server has no application-owned shutdown protocol or verified single-instance lifecycle.

## Required implementation (not yet certified)
Use a Windows desktop host with WebView2 (proposed), bundled reproducible frontend build, authenticated local IPC, per-user permissions, and a supervisor owning only its own children. No external browser as primary shell. Build and dependency security checks must precede activation. Preserve previous validated release and data on update failure.
Track each worker with unique job ID, state, deadline, cancellation, checkpoint, result/error and resource ownership. State transitions queued/running/cancelling/succeeded/failed/cancelled/interrupted. On exit disable new orders, reconcile pending requests, preserve broker-side protections, checkpoint jobs, close connections and database handles, stop owned children with bounded waits, report forced cleanup; never terminate independent MT4/MT5 terminals. Explicitly consent to background mode. Do not silently resume live execution after restart.
Expose real MT4/MT5 simultaneous connection, historical data opt-in, backtest and forward-test runners, execution controls, separate live and automation gates, independent risk governor. No fake metrics or buttons presented as functional. Preserve protected strategy baseline.
## Acceptance tests
Clean install with/without historical data; upgrade without dependency reinstall where compatible; desktop shortcut; startup readiness and timeout; second launch; occupied port; frontend build and browser smoke; worker success/failure/cancel/timeout; shutdown with active backtest and forward test; crash/restart; Windows sign-out; database file release; no owned orphan processes; independently launched terminals survive; offline operation; rollback; no secrets in logs; demo execution and risk rejection; live disabled by default and after restart. Each test requires actual evidence, not screenshots alone. No production-ready claim until gates pass.
