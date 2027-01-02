// Decorative square stage: 900 layout pixels, transformed by the hero.
// 560 CSS px was the largest visible canvas in the workstation (560px
// network height * 60% core height / 540 * 900). Preserve the legacy
// 1.5x maximum allocation for that shell even at Retina/zoom densities.
export const ORB_STAGE_PX = 900;
export const ORB_MAX_BUFFER_PX = 840;
const MIN_BUFFER_PX = 90;

/** Pick the narrowest valid viewport signal so zoom/emulation cannot over-allocate. */
export function narrowestViewportWidth(signals: Array<number | undefined>): number {
  const valid = signals.filter((value): value is number => typeof value === "number" && Number.isFinite(value) && value > 0);
  return valid.length ? Math.min(...valid) : 0;
}

/** Bound the stage by the responsive shell even before its layout box reflows. */
export function orbScale(clientWidth: number, clientHeight: number, viewportWidth: number): number {
  const width = Number.isFinite(clientWidth) && clientWidth > 0 ? clientWidth : 0;
  const height = Number.isFinite(clientHeight) && clientHeight > 0 ? clientHeight : 0;
  const viewport = Number.isFinite(viewportWidth) && viewportWidth > 0 ? viewportWidth : 0;
  const shellWidth = viewport * 0.4;
  return Math.min(1.6, width / 560, height / 540, shellWidth > 0 ? shellWidth / 560 : 1.6);
}

export function orbRenderDpr(scale: number, deviceDpr: number): number {
  const displayedScale = Number.isFinite(scale) && scale > 0 ? scale : 0;
  const density = Number.isFinite(deviceDpr) && deviceDpr > 0 ? deviceDpr : 1;
  const side = Math.min(ORB_MAX_BUFFER_PX, Math.max(MIN_BUFFER_PX,
    Math.floor(ORB_STAGE_PX * displayedScale * density)));
  return side / ORB_STAGE_PX;
}
