export const backendOrigin = "http://127.0.0.1:8765";
export async function backendRequest(path: string, init?: RequestInit, timeoutMs=8000) {
  return fetch(backendOrigin + path, {...init, cache:"no-store", signal:AbortSignal.timeout(timeoutMs)});
}
