# ICT-SMC Quant Trader UI
Adapted from RubenM1990/APEX-UI at a8732fad1078a809cadfa810cb0d89cf4445dbed. MIT notices retained in LICENSE and CREDITS.md. Run broker manager on loopback port 8765, then npm ci, npm run build, npm run start -- --hostname 127.0.0.1. Node 22 recommended. Read-only status proxy; no credential or order routes. Other panels explicitly unavailable until wired. Orb is decorative navigation, not live reasoning. Portfolio telemetry intentionally not exposed by proxy yet. No original weather/social integrations. Build and dependency security audit pending.

## Reproducible frontend checks

```sh
npm ci
npm run lint
npm run test:contracts
npm run build
npx tsc --noEmit
```

The lint command is noninteractive ESLint with the installed Next.js 15
Core Web Vitals and TypeScript presets; warnings fail the command.
Dependencies are lockfile-bound. Node 22 or later is required for the
small TypeScript contract tests. The APEX Windows CI runs lint, contracts,
production build and browser fixtures, including late chart responses
and timezone refresh isolation. Browser fixtures use non-routing local
synthetic/read-only inputs, not actual trading or deployment.
