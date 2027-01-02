// HTTP waiting budgets, not cancellation of native MT5 operations.
// The backend rejects concurrent MT5 requests instead of queuing them.
const budgets: Record<string,number> = {
 "connect-mt5":75000,
 "reconcile-demo":18000,
 "reconcile-account-risk":28000,
 "evaluate-combined-risk":45000,
 "check-demo-order":45000,
 "preview-risk":12000,
};
export const brokerProxyTimeout=(action:string)=>Object.hasOwn(budgets,action)?budgets[action]:12000;
export const brokerClientTimeout=(action:string)=>brokerProxyTimeout(action)+3000;
export const STATUS_PROXY_TIMEOUT=8000;
export const STATUS_CLIENT_TIMEOUT=STATUS_PROXY_TIMEOUT+2000;

export function brokerRequestError(error:unknown,fallback:string){
 return error instanceof Error&&(error.name==="TimeoutError"||error.name==="AbortError")
  ?"Broker request timed out; native work may still be running. Check status before retrying."
  :error instanceof Error?error.message:fallback;
}
