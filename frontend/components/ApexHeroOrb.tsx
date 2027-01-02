"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import ApexOrb from "./ApexOrb";
import { ORB_STAGE_PX, narrowestViewportWidth, orbRenderDpr, orbScale } from "@/lib/orb-render-budget";
import "./apex-orb.css";

// three/fiber must never SSR
const ApexCore3D = dynamic(() => import("./ApexCore3D"), { ssr: false });

// Stage matches the Apex app's on-screen proportions: the ring renders at its
// natural 900×520 and the particle canvas gets ~900px of height, so the awake
// ball (~166px) fills the R=155 ring exactly like in the app. The whole stage
// scales down to fit whatever container the hero gives it.
const STAGE_W = ORB_STAGE_PX;
const STAGE_H = ORB_STAGE_PX;

export type OrbState = "idle" | "thinking" | "speaking";

export default function ApexHeroOrb({ state: controlled, onStateChange, interactive = true, motionEnabled = false }: { state?: OrbState; onStateChange?: (s: OrbState) => void; interactive?: boolean; motionEnabled?: boolean } = {}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0.6);
  const [deviceDpr, setDeviceDpr] = useState(1);
  const [inner, setInner] = useState<OrbState>("idle");
  const state = controlled ?? inner;
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const update = (s: OrbState) => { setInner(s); onStateChange?.(s); };

  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const measure = () => {
      // clientWidth/Height = layout size, immune to the column's framer-motion
      // entrance scale (getBoundingClientRect under-measured mid-animation).
      // Visible art ≈ 520px tall / 560px wide (ring + waves) - fill the column
      // aggressively, up to 1.6× the natural size on large screens.
      // Browser zoom and CDP device emulation can expose different CSS widths
      // through innerWidth, the document root, and visualViewport.  Use the
      // narrowest observed viewport so a narrow layout cannot retain a large
      // framebuffer allocation.
      const cssViewport = window.innerWidth;
      const outerViewport = window.outerWidth;
      const viewportWidth = narrowestViewportWidth([
        cssViewport,
        // Chromium's emulation can expose the requested narrow layout only
        // through outerWidth; ignore ordinary browser chrome differences.
        outerViewport > 0 && outerViewport < cssViewport * 0.8 ? outerViewport : undefined,
        document.documentElement.clientWidth,
        window.visualViewport?.width,
        window.screen?.width,
      ]) || window.innerWidth;
      setScale(orbScale(el.clientWidth, el.clientHeight, viewportWidth));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    window.addEventListener("resize", measure);
    window.visualViewport?.addEventListener("resize", measure);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", measure);
      window.visualViewport?.removeEventListener("resize", measure);
    };
  }, []);

  // Device pixel density can change without a layout resize (monitor/zoom).
  // Re-arm the resolution query to observe successive changes, no polling.
  useEffect(() => {
    if (!motionEnabled) return;
    let query: MediaQueryList | undefined;
    const updateDensity = () => {
      query?.removeEventListener("change", updateDensity);
      const density = window.devicePixelRatio;
      setDeviceDpr(density);
      query = window.matchMedia(`(resolution: ${density}dppx)`);
      query.addEventListener("change", updateDensity);
    };
    updateDensity();
    window.addEventListener("resize", updateDensity);
    return () => {
      window.removeEventListener("resize", updateDensity);
      query?.removeEventListener("change", updateDensity);
    };
  }, [motionEnabled]);

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  // Tap 1 → the core surges (expands, boils faster, bright sound-waves).
  // Tap 2 → voice mode: the fast rippling waves the app shows while Apex speaks.
  // Tap 3 (or 8s of no taps) → back to the slow idle boil.
  const boost = () => {
    const next: OrbState = state === "idle" ? "thinking" : state === "thinking" ? "speaking" : "idle";
    update(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => update("idle"), 8000);
  };

  return (
    <div
      ref={boxRef}
      {...(interactive
        ? {
            onClick: boost,
            onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); boost(); } },
            onMouseDown: (e: React.MouseEvent) => e.preventDefault(), // clicks don't leave a focus ring; keyboard focus still shows
            role: "button",
            tabIndex: 0,
            "aria-label": "ICT-SMC core - tap to energize",
          }
        : { "aria-hidden": true as const })}
      style={{ position: "relative", width: "100%", height: "100%", cursor: interactive ? "pointer" : "default", pointerEvents: interactive ? "auto" : "none", borderRadius: "50%", userSelect: "none" }}
    >
      <div
        data-apex-stage
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          width: STAGE_W,
          height: STAGE_H,
          transform: `translate(-50%, -50%) scale(${scale})`,
        }}
      >
        {/* golden ring frame - same SVG as the app, label/equalizer hidden */}
        <div style={{ position: "absolute", left: 0, top: (STAGE_H - 520) / 2, pointerEvents: "none" }}>
          <ApexOrb state={state} variant="frame" onRingClick={undefined} />
        </div>
        {/* cyan particle core - contained to this stage instead of full-screen.
            Skipped entirely when workstation motion is paused (static ring remains). */}
        {motionEnabled && <ApexCore3D state={state} variant="particles" contained renderDpr={orbRenderDpr(scale, deviceDpr)} observedDensity={deviceDpr} onDensityChange={setDeviceDpr} onClick={undefined} />}
      </div>
    </div>
  );
}
