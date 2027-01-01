// Decorative square stage: 900 layout pixels, transformed by the hero.
// 560 CSS px was the largest visible canvas in the workstation (560px
// network height * 60% core height / 540 * 900). Preserve the legacy
// 1.5x maximum allocation for that shell even at Retina/zoom densities.
export const ORB_STAGE_PX = 900;
export const ORB_MAX_BUFFER_PX = 840;
const MIN_BUFFER_PX = 90;

export function orbRenderDpr(scale: number, deviceDpr: number): number {
  const displayedScale = Number.isFinite(scale) && scale > 0 ? scale : 0;
  const density = Number.isFinite(deviceDpr) && deviceDpr > 0 ? deviceDpr : 1;
  const side = Math.min(ORB_MAX_BUFFER_PX, Math.max(MIN_BUFFER_PX,
    Math.floor(ORB_STAGE_PX * displayedScale * density)));
  return side / ORB_STAGE_PX;
}
