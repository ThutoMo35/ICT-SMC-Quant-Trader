export const backendOrigin = "http://127.0.0.1:8765";
export async function backendRequest(path: string, init?: RequestInit) {
  return fetch(backendOrigin + path, {...init, cache:"no-store", signal:AbortSignal.timeout(8000)});
}
