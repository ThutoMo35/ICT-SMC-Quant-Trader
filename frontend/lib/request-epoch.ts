/** Invalidate the latest in-flight request, not the generation captured
 * when an effect mounted. Numeric refs are not React-managed DOM refs. */
export function invalidateRequestEpoch(epoch: {current:number}): void {
  epoch.current += 1;
}
