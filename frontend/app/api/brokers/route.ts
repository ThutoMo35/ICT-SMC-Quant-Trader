import {backendRequest, backendOrigin} from "@/lib/backend";
import {brokerProxyTimeout} from "@/lib/broker-deadlines";
export const dynamic = "force-dynamic";
export async function POST(request: Request) {
  const origin = request.headers.get("origin");
  if (origin !== "http://127.0.0.1:8766" && origin !== "http://localhost:8766") return Response.json({error:"Local desktop origin required"},{status:403});
  try {
    const raw = await request.text();
    if (raw.length > 16384) return Response.json({error:"Request too large"},{status:413});
    const {action, ...payload} = JSON.parse(raw);
    const paths: Record<string,string> = {"connect-mt5":"/api/mt5/connect","disconnect-mt5":"/api/mt5/disconnect","forget-mt5":"/api/mt5/forget","pair-mt4":"/api/mt4/pair","inspect-symbol":"/api/mt5/contract","reconcile-demo":"/api/mt5/reconcile","preview-risk":"/api/mt5/risk-preview","reconcile-account-risk":"/api/mt5/account-risk","evaluate-combined-risk":"/api/mt5/risk-eligibility","check-demo-order":"/api/mt5/order-check"};
    if (!Object.hasOwn(paths,action)) return Response.json({error:"Unsupported action"},{status:400});
    const response = await backendRequest(paths[action], {method:"POST",headers:{"Content-Type":"application/json",Origin:backendOrigin},body:JSON.stringify(action==="connect-mt5"?{...payload,environment:"demo"}:action==="inspect-symbol"?{symbol:payload.symbol}:["preview-risk","evaluate-combined-risk","check-demo-order"].includes(action)?{symbol:payload.symbol,side:payload.side,volume:payload.volume,stop:payload.stop,target:payload.target}:{})},brokerProxyTimeout(action));
    if (response.status===409) return Response.json({code:"broker_busy",execution_authorized:false,error:"Broker operation in progress; check status before requesting another."},{status:409});
    if (!response.ok) return Response.json({error:"Broker request rejected; verify terminal and account settings"},{status:response.status});
    const data = await response.json();
    return Response.json(action==="pair-mt4"?{pairing_token:data.pairing_token}:action==="inspect-symbol"?{contract:data.contract}:action==="reconcile-demo"?{reconciliation:data.reconciliation}:action==="preview-risk"?{valuation:data.valuation}:action==="reconcile-account-risk"?{account_risk:data.account_risk}:action==="evaluate-combined-risk"?{decision:data.decision,valuation:data.valuation}:action==="check-demo-order"?{decision:data.decision,valuation:data.valuation,order_check:data.order_check}:{success:true},{headers:{"Cache-Control":"no-store"}});
  } catch (error) {
    if(error instanceof Error&&(error.name==="TimeoutError"||error.name==="AbortError"))
      return Response.json({code:"broker_timeout",execution_authorized:false,error:"Broker request timed out; native work may still be running. Check status before retrying."},{status:504});
    return Response.json({error:"Broker service unavailable or request invalid"},{status:503});
  }
}
