# ICT-SMC Command Center: native-style workstation design direction

Owner preference, 30 Dec 21:47 CAT: sleek, fluid interaction combining
Windows, Android, Linux and Apple design strengths while retaining the
existing ICT-SMC orbital navigation (adapted from the credited upstream APEX-UI project). This is a
CSS/React adaptation, not implementation of proprietary OS APIs.

Keep the existing Next/React/TypeScript interface, all 19 linked
cockpits, existing Lucide icons, orbital graph and pywebview Windows
EdgeChromium host (`scripts/desktop_host.py`). No separate SPA, Tauri
migration or new heavyweight packages are needed to achieve the first
design milestone. Meaningful motion and readable data beat decorative
effects; use current 5800U-class hardware as the performance target.

References (design inspiration):
- [Windows Fluent materials](https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/materials):
  layered surfaces, restrained contrast and depth.
- [Apple HIG motion](https://developer.apple.com/design/human-interface-guidelines/motion):
  brief feedback and contextual transitions.
- [Material Design 3 motion](https://m3.material.io/m3/pages/motion-overview/):
  consistent time/easing tokens and responsive interactions.
- [GNOME adaptive layout](https://developer.gnome.org/hig/guidelines/adaptive.html)
  and [keyboard](https://developer.gnome.org/hig/guidelines/keyboard.html):
  efficient navigation, narrow-window usability and focus.

## D2.5 shell implementation

- Shared dark surface, outline, spacing and motion tokens; layered
  title bar and status chips for actual backend availability, MT5
  state and permanently read-only/live-disabled boundary.
- Existing orbital network beside a grouped command center on wide
  screens, stacked on smaller screens, touch-sized icon controls
  and search, all 19 original labels and API destinations preserved.
- Native HTML dialog remains the accessible cockpit container:
  maximize/restore without re-mounting content, sticky title bar
  and explicit close, full-width mobile window. Existing keyboard
  focus and Escape behavior retained. No OS-level child window
  or multi-window claim.
- Short transform/opacity animation and subtle hover, with reduced
  motion and forced-color fallback. No additional animation dependency
  or heavy full-screen backdrop blur. Decorative visuals not claimed
  as model reasoning or market state.

Next incremental milestones: inspect actual rendered desktop/mobile
screens; benchmark responsiveness and frame time on the owner's PC,
then persistent tabbed/docked workspace and keyboard command palette,
real chart/agent/task panels, safe status transitions and layout
personalization. Keep risk/position/account evidence immediately legible;
do not sacrifice accessibility or backend reliability for effects.
No release/deployment or brokerage authority.

Local v0.3.37: prior v0.3.36 required hosted checks passed. Locked
production build/type check and npm audit zero vulnerabilities;
actual SSR loopback page contained all 19 controls and read-only
state. 1,165 Python regressions passed, five skipped; compile,
dependency and wheel passed, SHA-256
`ab70f0da7b07f535726592ddb9fc77c25220fe7cf5db8c5243245981bad5312d`.
Cloud browser could not reach isolated loopback UI (connection refused);
no current rendered screenshot or measured frame rate claim. New
hosted browser assertions cover 19 controls, maximize/restore,
reduced motion, existing panel/data interactions and mobile search.
Exact hosted checks pending.
