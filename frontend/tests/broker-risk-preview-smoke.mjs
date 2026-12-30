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
 // The message is set before the post-reconciliation status refresh ends.
 // Require the real status projection to contain this exact receipt.
 await dialog.getByRole('region',{name:'Broker reconciliation receipt'}).getByText(inventory.reconciliation.receipt_id,{exact:true}).waitFor();
 await dialog.getByRole('button',{name:'Close menu'}).click();
 await nav.getByRole('button',{name:/^Risk governor/}).click();
 await dialog.getByRole('heading',{name:'Broker risk preview (read-only)'}).waitFor();
 // Hold one actual background status transport, without faking healthy data
 // or retrying POSTs. The previous healthy snapshot must not enable risk work.
 let releaseStatus,observedStatus,continuedStatus,intercepted=false;
 const release=new Promise(resolve=>{releaseStatus=resolve});
 const observed=new Promise(resolve=>{observedStatus=resolve});
 const continued=new Promise(resolve=>{continuedStatus=resolve});
 const holdStatus=async route=>{
  intercepted=true;
  observedStatus();
  await release;
  // Complete the intercepted transport before unregistering its handler.
  // Signal errors to the test rather than throwing from a detached callback.
  try{await route.continue();continuedStatus(null)}
  catch(error){continuedStatus(error)}
 };
 await page.route('**/api/status',holdStatus,{times:1});
 try{
  await Promise.race([observed,new Promise((_,reject)=>{const t=setTimeout(()=>reject(Error('Background status refresh not observed')),15000);t.unref()})]);
  await dialog.getByText('Broker busy or status unavailable; no new request.').first().waitFor();
  for(const name of ['Calculate hypothetical broker risk','Reconcile broker-account risk','Evaluate combined account risk (read-only)','Check hypothetical demo order (no send)']){
   if(!await dialog.getByRole('button',{name}).isDisabled())throw Error('Risk request enabled during pending status transport: '+name);
  }
 } finally {
  releaseStatus();
  if(intercepted){
   const routeError=await continued;
   if(routeError)throw routeError;
  }else{
   await page.unroute('**/api/status',holdStatus);
  }
 }
 await dialog.getByText('Broker busy or status unavailable; no new request.').first().waitFor({state:'hidden'});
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
 // Do not launch while reconciliation's follow-up status refresh is pending.
 await dialog.getByText('Broker busy or status unavailable; no new request.').first().waitFor({state:'hidden'});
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
 await dialog.getByRole('button',{name:'Close menu'}).click();
 await nav.getByRole('button',{name:/^Portfolio/}).click();
 const paper=dialog.getByRole('region',{name:'Persistent paper performance'});
 await paper.getByText('8 recorded decisions across 8 exact scopes.',{exact:false}).waitFor();
 const matched=paper.getByRole('region',{name:'Paper cohort matched-fixture'});
 await matched.getByText(/Matched declared scope across modes/).waitFor();
 for(const mode of ['Historical replay','Prospective paper','Hybrid forward']){
  const modeRegion=matched.getByRole('region',{name:mode,exact:true});
  await modeRegion.getByText('39.00 USD',{exact:true}).first().waitFor();
  await modeRegion.getByText('Undefined: no losing episodes').waitFor();
 }
 const timed=paper.getByRole('region',{name:'Paper cohort timed-fixture'});
 await timed.getByText('0 / 0 / 1',{exact:true}).waitFor();
 await timed.getByText('4.00 s',{exact:true}).first().waitFor();
 await timed.getByText('2.00 s',{exact:true}).first().waitFor();
 const unresolved=paper.getByRole('region',{name:'Paper cohort unresolved-fixture'});
 await unresolved.getByText('1 / 0 / 1',{exact:true}).waitFor();
 await unresolved.getByText('Incomplete entry evidence').waitFor();
 const expired=paper.getByRole('region',{name:'Paper cohort expired-fixture'});
 await expired.getByText('expiry · 1').waitFor();
 await expired.getByText('0 / 1 / 0',{exact:true}).waitFor();
 const cancelled=paper.getByRole('region',{name:'Paper cohort invalidated-fixture'});
 await cancelled.getByText('invalidated · 1').waitFor();
 const filled=paper.getByRole('region',{name:'Paper cohort filled-fixture'});
 await filled.getByText('Filled without exit evidence').waitFor();
 await filled.getByText('1.00 s',{exact:true}).waitFor();
 await filled.getByText('10.10 bps',{exact:true}).waitFor();
 const paperResponse=await page.request.get('http://127.0.0.1:8766/api/telemetry/paper-performance');
 const paperData=await paperResponse.json();
 if(!paperResponse.ok()||paperData.decision_count!==8||paperData.execution_authorized!==false||paperData.groups.some(g=>'proposal' in g||'receipt_json' in g))throw Error('Paper scorecard projection invalid');
 const picked=paperData.groups.find(g=>g.scope.cohort_id==='timed-fixture');
 if(picked.exit_reason_counts.time_exit!==1||picked.max_exit_after_deadline_seconds!==2||picked.capped_closed_count!==1)throw Error('Timed exit projection missing');
 const entry=ch=>paperData.groups.find(g=>g.scope.cohort_id===ch+'-fixture').entry_summary;
 if(entry('expired').expired_count!==1||entry('invalidated').cancelled_count!==1||
    entry('filled').unsettled_fill_count!==1||entry('unresolved').fill_rate!==null||
    picked.entry_summary.mean_realized_r<=0||'ask' in entry('filled'))throw Error('Invalid entry evidence');
 const badEntries=structuredClone(paperData);
 badEntries.groups.find(g=>g.scope.cohort_id==='expired-fixture').entry_summary.filled_count=1;
 await page.route('**/api/telemetry/paper-performance',r=>r.fulfill({status:200,contentType:'application/json',body:JSON.stringify(badEntries)}));
 await paper.getByRole('button',{name:'Refresh paper scorecards'}).click();
 await paper.getByRole('alert').waitFor();
 if(await matched.count())throw Error('Invalid entry report retained stale results');
 await page.unroute('**/api/telemetry/paper-performance');
 const corruptTiming=structuredClone(paperData);corruptTiming.groups.find(g=>g.scope.cohort_id==='timed-fixture').exit_reason_counts.time_exit=2;
 await page.route('**/api/telemetry/paper-performance',r=>r.fulfill({status:200,contentType:'application/json',body:JSON.stringify(corruptTiming)}));
 await paper.getByRole('button',{name:'Refresh paper scorecards'}).click();
 await paper.getByRole('alert').waitFor();
 await page.unroute('**/api/telemetry/paper-performance');
 if((await page.request.get('http://127.0.0.1:8766/api/telemetry/paper-performance?unexpected=1')).status()!==400)throw Error('Unexpected paper filter accepted');
 await page.route('**/api/telemetry/paper-performance',r=>r.fulfill({status:200,contentType:'application/json',body:JSON.stringify({...paperData,decision_count:99})}));
 await paper.getByRole('button',{name:'Refresh paper scorecards'}).click();
 await paper.getByRole('alert').waitFor();
 if(await matched.count())throw Error('Stale paper results shown after invalid report');
 await page.unroute('**/api/telemetry/paper-performance');
 await paper.getByRole('button',{name:'Refresh paper scorecards'}).click();
 await matched.getByText(/Matched declared scope across modes/).waitFor();
 console.log('Paper ledger browser projection: matching, undefined metrics, unresolved outcomes and invalid refresh passed.');
 const coverage=dialog.getByRole('region',{name:'Paper decision coverage'});
 await coverage.getByText(/12 recorded evaluations across/).waitFor();
 await coverage.getByText('Observed scan: no setup',{exact:true}).waitFor();
 await coverage.getByText('Forecast returned no models',{exact:true}).waitFor();
 await coverage.getByText('Stale completed bars',{exact:true}).waitFor();
 await coverage.getByText('Independent risk rejected entry',{exact:true}).waitFor();
 const coverageURL='http://127.0.0.1:8766/api/telemetry/paper-coverage';
 const coverResponse=await page.request.get(coverageURL);
 const coverData=await coverResponse.json();
 if(!coverResponse.ok()||coverData.attempt_count!==12||coverData.missed_opportunity_profit!==null||coverData.execution_authorized!==false||coverData.groups.some(g=>'policy' in g||'receipt_json' in g))throw Error('Paper coverage projection invalid');
 if(coverData.groups.reduce((n,g)=>n+g.accepted_intents,0)!==8||coverData.groups.reduce((n,g)=>n+g.risk_rejections,0)!==1)throw Error('Coverage counts mismatch');
 if((await page.request.get(coverageURL+'?unexpected=1')).status()!==400)throw Error('Unexpected coverage query accepted');
 const corruptCoverage=structuredClone(coverData);corruptCoverage.groups[0].scans_skipped+=1;
 await page.route('**/api/telemetry/paper-coverage',r=>r.fulfill({status:200,contentType:'application/json',body:JSON.stringify(corruptCoverage)}));
 await coverage.getByRole('button',{name:'Refresh decision coverage'}).click();
 await coverage.getByRole('alert').waitFor();
 if(await coverage.getByText(/12 recorded evaluations across/).count())throw Error('Stale coverage shown after invalid refresh');
 await page.unroute('**/api/telemetry/paper-coverage');
 await coverage.getByRole('button',{name:'Refresh decision coverage'}).click();
 await coverage.getByText(/12 recorded evaluations across/).waitFor();
 console.log('Paper coverage browser: distinct reasons, exact counts, invalid refresh and no inferred P&L passed.');


 const accounts=dialog.getByLabel('Observed account');
 await accounts.getByRole('option',{name:/USD · 2 closed records/}).waitFor({state:'attached'});
 const profitable=await accounts.getByRole('option',{name:/USD · 2 closed records/}).getAttribute('value');
 await accounts.selectOption(profitable);
 const equity=dialog.getByLabel(/Starting equity/);
 const calculate=dialog.getByRole('button',{name:'Calculate historical performance'});
 if(!await calculate.isDisabled())throw Error('Missing baseline accepted');
 await equity.fill('10000');
 await calculate.click();
 await dialog.getByRole('heading',{name:'Archived account performance'}).waitFor();
 await dialog.getByText('15.50 USD',{exact:true}).waitFor();
 await dialog.getByText(/Partial reported costs; not final P&L/).waitFor();
 await dialog.getByText(/No losing records; ratio undefined/).waitFor();
 const episode=dialog.getByRole('region',{name:'Observed MT5 trade episodes'});
 await episode.getByText('13.50 USD',{exact:true}).first().waitFor();
 await episode.getByText(/No verified strategy attribution or complete account history/).waitFor();
 await episode.getByText('1 / 0 / 0',{exact:true}).waitFor();
 const review=await (await page.request.get('http://127.0.0.1:8766/api/telemetry/performance?account_id='+profitable+'&starting_equity=10000')).json();
 if(review.episode_review?.scored_episodes!==1||review.episode_review.metrics?.net_pnl!==13.5||review.episode_review.strategy_attribution_verified!==false||'episode_details' in review.episode_review)throw Error('Episode review mismatch or private details exposed');
 const invalid=await page.request.get('http://127.0.0.1:8766/api/telemetry/performance?account_id='+profitable+'&starting_equity=NaN');
 if(invalid.status()!==400)throw Error('Nonfinite baseline accepted');
 await dialog.getByLabel('Closed-record filter').selectOption('unattributed');
 await dialog.getByRole('heading',{name:'Archived account performance'}).waitFor({state:'hidden'});
 await calculate.click();
 await dialog.getByText('11.00 USD',{exact:true}).first().waitFor();
 if(await episode.count())throw Error('Unverified episode review shown for a filtered tag');
 const empty=await accounts.getByRole('option',{name:/EUR · 0 closed records/}).getAttribute('value');
 await accounts.selectOption(empty);
 if(!await calculate.isDisabled())throw Error('Baseline was silently carried across accounts');
 await equity.fill('10000');
 await calculate.click();
 await dialog.getByText('No closed records; profitability unavailable.').waitFor();
 const mixed=await accounts.getByRole('option',{name:/EUR, USD · 1 closed records/}).getAttribute('value');
 await accounts.selectOption(mixed);
 await dialog.getByText('Mixed or unknown account currencies; performance unavailable.').waitFor();
 if(!await calculate.isDisabled())throw Error('Mixed currency performance allowed');
 console.log('Portfolio browser: exact account, explicit baseline, filters, undefined profit factor, known empty and mixed-currency rejection passed.');
} finally {await browser.close()}
