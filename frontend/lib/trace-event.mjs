// Stable identity of the observed UI event, not object identity or reasoning.
function nodeIdFromHelper(helper) {
  const id=String(helper||"").replace(/^(ask_|call_|run_|fetch_|get_|delegate_to_|delegate_)/,"");
  return ({create_visual:"design",render_visual:"design",visual:"design"})[id]||id;
}

export function traceEventKey(trace) {
  return trace ? JSON.stringify([trace.n,(Array.isArray(trace.trace)?trace.trace:[]).map(h=>nodeIdFromHelper(h.helper))]) : null;
}

export function traceIdsForRoster(event,roster) {
  const validIds=new Set(roster.map(row=>row[0]));
  return event ? JSON.parse(event)[1].filter(id=>validIds.has(id)) : [];
}
