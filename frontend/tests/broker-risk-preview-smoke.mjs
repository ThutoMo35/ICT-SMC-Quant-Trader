// Browser -> actual loopback HTTP backend -> fake MT5 valuation only.
// No real terminal is connected and no order API is invoked.
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try{
 const page=await browser.newPage({viewport:{width:1280,height:900},reducedMotion:'reduce'});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 const nav=page.getByRole('navigation',{name:'Workstation controls'});
 const dialog=page.getByRole('dialog');
 const postResponse=(action)=>page.waitForResponse(r=>r.url().endsWith('/api/brokers')&&r.request().method()==='POST'&&r.request().postDataJSON()?.action===action);
 async function receipt(response,action){
  const r=await response;const data=await r.json();
  if(!r.ok())throw Error(action+' failed with HTTP '+r.status()+': '+JSON.stringify(data));
  return data;
 }
 await nav.getByRole('button',{name:/^Execution/}).click();
 const response=postResponse('reconcile-demo');
 await dialog.getByRole('button',{name:'Reconcile demo inventory (read-only)'}).click();
 const inventory=await receipt(response,'reconcile-demo');
 if(!inventory.reconciliation.receipt_id||inventory.reconciliation.broker_risk_ledger_reconciled)throw Error('unexpected fixture inventory gate');
 await dialog.getByText(/Read-only broker inventory recorded/).waitFor();
 await dialog.getByRole('button',{name:'Close menu'}).click();
 await nav.getByRole('button',{name:/^Risk governor/}).click();
 await dialog.getByRole('heading',{name:'Broker risk preview (read-only)'}).waitFor();
 await dialog.getByLabel('Exact symbol').fill('EURUSD.a');
 await dialog.getByLabel('Lots').fill('0.01');
 await dialog.getByLabel('Stop price').fill('1.199');
 await dialog.getByLabel('Target price').fill('1.203');
 const risk=postResponse('preview-risk');
 await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).click();
 const valuation=(await receipt(risk,'preview-risk')).valuation;
 if(!valuation.valuation_receipt_id||valuation.inventory_receipt_id!==inventory.reconciliation.receipt_id||valuation.execution_authorized!==false||Math.abs(valuation.gross_stop_loss-1.1)>1e-8)throw Error('incorrect linked fixture risk valuation');
 await dialog.getByText(/Archived valuation/).waitFor();
 await dialog.getByText(/No order authority/).waitFor();
 const accountRisk=postResponse('reconcile-account-risk');
 // The fake host deliberately holds its lock for a full status-poll interval;
 // a competing status read must report busy rather than abort this request.
 const busyStatus=page.waitForResponse(async r=>r.url().endsWith('/api/status')&&r.ok()&&(await r.json()).mt5_latency?.state==="busy");
 await dialog.getByRole('button',{name:'Reconcile broker-account risk'}).click();
 await busyStatus;
 await dialog.getByText('Broker busy or status unavailable; no new request.').first().waitFor();
 if(!await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).isDisabled())throw Error('New risk request enabled while broker busy');
 const accountReceipt=(await receipt(accountRisk,'reconcile-account-risk')).account_risk;
 if(!accountReceipt.risk_receipt_id||accountReceipt.execution_authorized!==false||accountReceipt.position_count!==1||Math.abs(accountReceipt.gross_stop_loss-1)>1e-8||accountReceipt.official_baseline_verified!==false)throw Error('Incorrect account-risk receipt or unsafe authorization');
 await dialog.getByRole('heading',{name:'Account risk receipt'}).waitFor();
 const combinedRisk=postResponse('evaluate-combined-risk');
 await dialog.getByRole('button',{name:'Evaluate combined account risk (read-only)'}).click();
 const combined=(await receipt(combinedRisk,'evaluate-combined-risk')).decision;
 if(!combined.eligibility_receipt_id||combined.status!=='blocked'||combined.execution_authorized!==false||combined.persistent_risk_reservation_created!==false||Math.abs(combined.projection.aggregate_gross_stop_loss-2.1)>1e-8)throw Error('Unexpected evidence-bound risk decision');
 await dialog.getByRole('heading',{name:'Evidence-bound risk decision: blocked'}).waitFor();
 await dialog.getByText(/No reservation or order was created/).waitFor();
 const checked=postResponse('check-demo-order');
 await dialog.getByRole('button',{name:'Check hypothetical demo order (no send)'}).click();
 const check=(await receipt(checked,'check-demo-order')).order_check;
 if(check.check_status!=='check_passed'||check.check_retcode!==0||!check.order_check_receipt_id||check.execution_authorized!==false||check.order_submitted!==false||check.fill_verified!==false)throw Error('Incorrect demo order check or unsafe route');
 await dialog.getByRole('heading',{name:'Demo order check: check_passed'}).waitFor();
 // A transport outage retains archived evidence, blocks new risk requests,
 // and recovers on a later real successful status response.
 await page.route('**/api/status',r=>r.fulfill({status:503,contentType:'application/json',body:'{"error":"fixture outage"}'}));
 await page.getByText(/Backend unavailable; last observed status is not current/).waitFor();
 if(!await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).isDisabled())throw Error('Valuation enabled during status outage');
 await dialog.getByText(/Archived valuation/).waitFor();
 await page.unroute('**/api/status');
 await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).waitFor();
 await dialog.getByText('Broker busy or status unavailable; no new request.').first().waitFor({state:'hidden'});
 if(await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).isDisabled())throw Error('Valuation did not recover after verified status');
 console.log('Fixture MT5 browser inventory, valuation, account-risk, decision and check-only receipts passed; no order authorization');
} finally {await browser.close()}
