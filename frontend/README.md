# ICT-SMC Command Center

The interface of ICT-SMC Quant Trader / ICT-SMC Brain v3.0. It is a separate adaptation, not an official upstream product or an endorsement.
Adapted from RubenM1990/APEX-UI at a8732fad1078a809cadfa810cb0d89cf4445dbed. MIT notices retained in LICENSE and CREDITS.md. Run broker manager on loopback port 8765, then npm ci, npm run build, npm run start -- --hostname 127.0.0.1. Node 22 recommended. The UI connects to the local backend for observed status, risk previews, portfolio telemetry, credential configuration and paper-test diagnostics. It does not grant order authority. Unverified or unavailable evidence is labeled; the orb is decorative navigation, not hidden reasoning. No upstream weather/social integrations. Build, audits and commissioning are subject to the existing release gates.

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
small TypeScript contract tests. The Windows interface CI (historical workflow name `APEX Windows integration`) runs lint, contracts,
production build and browser fixtures, including product identity, late chart responses
and timezone refresh isolation. Browser fixtures use non-routing local
synthetic/read-only inputs, not actual trading or deployment.
