// Executed against a freshly started loopback app; no broker accounts.
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{} )});
try {
  const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'reduce',timezoneId:'America/New_York'});
  const errors=[];page.on('pageerror',err=>errors.push(String(err)));
  await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
  await page.getByRole('heading',{name:'ICT-SMC Quant Trader'}).waitFor();
  await page.getByText(/Adaptive quantitative trading and financial intelligence/).waitFor();
  const checks=[
    ['Backtesting','Run historical scanner and risk metrics','Cost sensitivity and risk-adjusted performance'],
    ['Optimisation','Run sniper challenger comparison','Full diagnostic result'],
    ['Trading strategy','Run top-down analysis','Top-down alignment: abstain'],
    ['HCIDM','Generate today’s trading plan','Daily plan ·'],
    ['Execution','Run synthetic paper execution test','Trade validation — hypothetical fills only']
  ];
  for(const [node,button,expected] of checks){
    await page.locator(`svg [aria-label="${node}"]`).first().click();
    const response=page.waitForResponse(r=>r.url().endsWith("/api/tasks")&&r.request().method()==="POST"&&r.status()===202);
    await page.getByRole('button',{name:button,exact:true}).click();
    const job=await (await response).json();
    await page.getByText(expected,{exact:false}).first().waitFor({timeout:45000});
    if(node==='Optimisation'){await page.getByRole('heading',{name:'HCIDM optimization and fine-tuning needs'}).waitFor();await page.getByRole('heading',{name:'Selection-bias and overfitting audit'}).waitFor();await page.getByText(/Negative selected OOS Sharpe: 100.0%/).waitFor();}
    if(node==='Trading strategy'){const poi=page.getByRole('region',{name:'Chronological POI entry review'});await poi.getByRole('heading',{name:'POI → sweep → MSS → FVG'}).waitFor();for(const pair of ['D1/H1','H4/M15','H1/M5']){await poi.getByRole('rowheader',{name:pair,exact:true}).waitFor()}await poi.getByRole('row').filter({hasText:'H1/M5'}).getByText(/Abstain:/).waitFor();await poi.getByText(/No observed fill or order authorization/).waitFor();const keys=page.getByRole('region',{name:'Market key levels'});await keys.getByRole('heading',{name:'Market key levels and analytics'}).waitFor();await keys.getByText(/Reference close:/).waitFor();await keys.getByText(/Nearest above:/).waitFor();if(await keys.getByRole('row').count()<2)throw Error('No ranked key levels rendered');await page.getByRole('heading',{name:'Validated FVGs and order blocks'}).waitFor();await page.getByRole('heading',{name:'ICT/SMC market structure labels'}).waitFor();await page.getByRole('rowheader',{name:'M30'}).waitFor();await page.getByRole('heading',{name:'Session opening ranges (first two M15 candles)'}).waitFor();await page.getByRole('heading',{name:'Premium, discount and equilibrium arrays'}).waitFor();await page.getByRole('heading',{name:'Consolidated strategy knowledge catalogue'}).waitFor();await page.getByLabel('Find strategy concept').fill('Girsanov’s Theorem');await page.getByRole('cell',{name:/Girsanov/}).waitFor();await page.getByText(/1 matching concepts/).waitFor();}
    if(node==='HCIDM'){await page.getByRole('heading',{name:'Economic release observations'}).waitFor();if(process.env.EXPECT_MACRO_FIXTURE)await page.getByText(/Federal Open Market Committee/).first().waitFor();if(process.env.EXPECT_MACRO_VINTAGE_FIXTURE){const row=page.getByRole('row').filter({hasText:'Fixture CPI vintage'});await row.getByText('observed pre release forecast comparison',{exact:true}).waitFor();const cells=row.getByRole('cell');for(const [index,value] of [[4,'6'],[5,'7'],[6,'3'],[7,'5'],[8,'2'],[9,'2.5']]){const content=await cells.nth(index).textContent();if(!content?.startsWith(value))throw Error('Incorrect vintage field '+index+': '+content);}}}
    await page.getByText(job.id.slice(0,8)+" · completed").waitFor({timeout:45000});
    await page.getByRole('button',{name:'Close menu'}).click();
    console.log(`${node}: click -> actual backend task -> result passed`);
  }
  await page.locator('svg [aria-label="Market data"]').first().click();
  await page.getByText(/Indicative FX session clock/).waitFor();
  const timezone=page.getByRole('region',{name:'Display timezone settings'});
  await timezone.getByText(/Active timezone: Africa\/Gaborone \(\+02:00\)/).waitFor();
  await timezone.getByText(/Detected device timezone: America\/New_York/).waitFor();
  await timezone.getByRole('button',{name:'Use detected timezone'}).click();
  if(await timezone.getByLabel('Display timezone identifier').inputValue()!=='America/New_York')throw Error('Device suggestion not selected');
  const tzURL='http://127.0.0.1:8766/api/timezone';
  if((await (await page.request.get(tzURL)).json()).display_zone!=='Africa/Gaborone')throw Error('Detection overwrote GMT+2');
  await timezone.getByRole('button',{name:'Save timezone'}).click();
  await timezone.getByText('Saved: America/New_York',{exact:true}).waitFor();
  await page.getByRole('heading',{name:'Indicative FX session clock (America/New_York)'}).waitFor();
  await timezone.getByRole('button',{name:'Refresh timezone'}).click();
  await timezone.getByText(/Active timezone: America\/New_York/).waitFor();
  await timezone.getByRole('button',{name:'Reset to GMT+2'}).click();
  await timezone.getByText('Saved: Africa/Gaborone',{exact:true}).waitFor();
  await page.getByRole('heading',{name:'Indicative FX session clock (Africa/Gaborone)'}).waitFor();
  if((await (await page.request.get(tzURL)).json()).risk_policy_timezone!=='Africa/Gaborone')throw Error('Preference changed hard risk policy');
  console.log('Timezone: detection suggestion, explicit save, refresh persistence and GMT+2 reset passed');

  await page.getByLabel('Footprint instrument').selectOption('ETHUSDT');
  await page.getByText(/Delta 317.628/).waitFor();
  const auditReceipt=page.waitForResponse(r=>r.url().endsWith('/api/tasks')&&r.request().method()==='POST'&&r.status()===202);
  await page.getByRole('button',{name:'Validate local MT5 history'}).click();
  const auditJob=await (await auditReceipt).json();
  await page.getByText(new RegExp(auditJob.id.slice(0,8)+' · (failed|completed)')).waitFor({timeout:45000});
  console.log("Market data: footprint selection and real history audit passed");
  await page.getByRole('button',{name:'Close menu'}).click();
  await page.getByRole('button',{name:'Open central brain'}).click();
  await page.getByRole('dialog').getByRole('heading',{name:'HCIDM',exact:true}).waitFor();
  await page.getByRole('button',{name:'Close menu'}).click();
  const nav=page.getByRole('navigation',{name:'Workstation controls'});
  const dialog=page.getByRole('dialog');
  const open=async(name)=>{await nav.getByRole('button',{name:new RegExp('^'+name.replace('&','&'))}).click();await dialog.getByRole('heading',{name,exact:true}).waitFor();};
  const close=async()=>{await dialog.getByRole('button',{name:'Close menu'}).click();await dialog.waitFor({state:'hidden'});};
  await open('System health');
  const tzPanel=dialog.getByRole('region',{name:'Display timezone settings'});
  await tzPanel.getByText('Saved timezone loaded.',{exact:true}).waitFor();
  let unexpectedTimezoneLoads=0;
  const countTimezone=r=>{if(r.url().endsWith('/api/timezone')&&r.method()==='GET')unexpectedTimezoneLoads++;};
  page.on('request',countTimezone);
  const statusRefresh=page.waitForResponse(r=>r.url().endsWith('/api/status')&&r.ok());
  await dialog.getByRole('button',{name:'Refresh backend status'}).click();
  await (await statusRefresh).finished();
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('button')).some(b=>b.textContent==='Refresh backend status'&&!b.disabled));
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  page.off('request',countTimezone);
  if(unexpectedTimezoneLoads!==0)throw Error('Parent status refresh retriggered timezone initialization');
  await tzPanel.getByText('Saved timezone loaded.',{exact:true}).waitFor();
  await close();
  await open('Market charts');
  if(await nav.getByRole('button').count()!==19)throw Error('Grouped shell lost a control');
  const noMotion=await dialog.evaluate(el=>getComputedStyle(el).animationName);
  if(noMotion!=='none')throw Error('Reduced-motion cockpit still animates');
  await dialog.getByRole('button',{name:'Maximize window'}).click();
  if(await dialog.getAttribute('data-expanded')!=='true')throw Error('Cockpit maximize failed');
  await dialog.getByRole('img',{name:'Historical BTCUSDT candlesticks'}).waitFor();
  await dialog.getByRole('button',{name:'Restore window'}).click();
  if(await dialog.getAttribute('data-expanded')!=='false')throw Error('Cockpit restore failed');

  await dialog.getByRole('img',{name:'Historical BTCUSDT candlesticks'}).waitFor();await dialog.getByText(/Latest confirmed PD range: mapped/).waitFor();
  await dialog.getByLabel('Visible bars').selectOption('48');
  if(await dialog.getByLabel('Inspect candle').locator('option').count()!==48)throw Error('Chart range did not change');
  await dialog.getByLabel('Inspect candle').selectOption('0');
  await dialog.getByText(/O .* · H .* · L/).waitFor();
  await close();
  await open('Monte Carlo');
  const monteReceipt=page.waitForResponse(r=>r.url().endsWith('/api/tasks')&&r.request().method()==='POST'&&r.status()===202);
  await dialog.getByRole('button',{name:'Run synthetic Monte Carlo'}).click();
  const monteJob=await (await monteReceipt).json();
  await dialog.getByText(monteJob.id.slice(0,8)+' · completed').waitFor({timeout:45000});
  await dialog.getByRole('article').filter({hasText:monteJob.id.slice(0,8)}).getByText(/barrier_crossing_probability/).waitFor();
  await close();
  for(const [name,content] of [
    ['Broker manager','MT5 · not_connected'],['Portfolio','Observed accounts'],['Risk governor','Independent execution boundary'],
    ['Fundamentals','Fundamental / news readiness'],['Model voting','Sniper entry and exit challenger'],
    ['Quant analytics','Cost sensitivity and risk-adjusted performance'],['System health','Backend connection health'],
    ['Storage','Local persistence'],['Voice & language','Local accessibility and language'],
    ['Credentials','Demo credentials are stored'],['Updates','Check for updates / upgrades']
  ]){await open(name);await dialog.getByText(content,{exact:false}).first().waitFor();await close();console.log(name+': cockpit passed');}
  const actualInventory=await page.request.get('http://127.0.0.1:8766/api/terminals');
  if(!actualInventory.ok())throw Error('Terminal inventory proxy unavailable');
  const discovered=await actualInventory.json();
  if(!['observed','partial','unsupported_host','busy'].includes(discovered.status)||discovered.execution_authorized!==false)throw Error('Terminal inventory did not return a safe scan');
  const path='D:\\Fixture MT5\\terminal64.exe';
  await page.route('**/api/terminals',route=>route.fulfill({json:{status:'observed',execution_authorized:false,
    terminals:[{platform:'MT5',state:'running',pid:42,executable_path:path,platform_evidence:'file_version_metadata',execution_authorized:false},
      {platform:'MT4',state:'installed_not_running',pid:null,executable_path:'D:\\Fixture MT4\\terminal.exe',platform_evidence:'file_version_metadata',execution_authorized:false}],
    broker_observations:[{platform:'MT5',broker_name:'Fixture Broker',server_name:'Fixture-Demo',account_mode:'demo',heartbeat_age_seconds:1,execution_authorized:false}],native_server_hint:null}}));
  await open('Broker manager');
  await dialog.getByText(/Fixture Broker · Fixture-Demo/).waitFor();
  await dialog.getByText(/PID 42/).waitFor();
  await dialog.getByRole('button',{name:'Use this MT5 path'}).click();
  if(await dialog.getByLabel('Terminal path (optional)').inputValue()!==path)throw Error('MT5 path not linked to connection form');
  await dialog.getByRole('button',{name:'Use observed MT5 broker and server'}).click();
  if(await dialog.getByLabel('Broker',{exact:true}).inputValue()!=='Fixture Broker'||await dialog.getByLabel('Server',{exact:true}).inputValue()!=='Fixture-Demo')throw Error('Broker details not linked to connection form');
  await close();
  await page.unroute('**/api/terminals');
  await open('Risk governor');
  await dialog.getByRole('heading',{name:'Broker risk preview (read-only)'}).waitFor();
  if(!(await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).isDisabled()))throw Error('Broker valuation enabled without healthy exact demo identity');
  if(!(await dialog.getByRole('button',{name:'Reconcile broker-account risk'}).isDisabled()))throw Error('Account risk enabled without verified demo terminal');
  if(!(await dialog.getByRole('button',{name:'Evaluate combined account risk (read-only)'}).isDisabled()))throw Error('Combined risk enabled without verified demo terminal');
  if(!(await dialog.getByRole('button',{name:'Check hypothetical demo order (no send)'}).isDisabled()))throw Error('Broker order check enabled without verified demo terminal');
  await close();
  await open('Updates');
  await dialog.getByRole('button',{name:'Check for updates / upgrades'}).click();
  await dialog.getByText(/Signed release service is not configured/).waitFor();
  if(!(await dialog.getByRole('button',{name:'Install verified update'}).isDisabled()))throw Error('Unsigned updates enabled');
  await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('searchbox',{name:'Find a control'}).fill('Execution');
  if(await nav.getByRole('button').count()!==1)throw Error('Search did not filter');
  await nav.getByRole('button',{name:/^Execution/}).focus();await page.keyboard.press('Enter');
  await dialog.getByRole('heading',{name:'Execution',exact:true}).waitFor();
  await dialog.getByText(/Broker routing status: Blocked/).waitFor();
  await dialog.getByRole('button',{name:'Check demo readiness'}).click();
  await dialog.getByText(/BLOCKED · broker risk ledger reconciled/).waitFor();
  await dialog.getByRole('heading',{name:'Broker inventory receipt'}).waitFor();
  const reconcileButton=dialog.getByRole('button',{name:'Reconcile demo inventory (read-only)'});
  if(!(await reconcileButton.isDisabled())) throw Error('Reconciliation should be unavailable without a verified healthy paired terminal');
  await close();
  await page.route('**/api/tasks?*',r=>r.fulfill({status:503,contentType:'application/json',body:'{"error":"outage"}'}));
  await open('Execution');
  await dialog.getByText(/Task service unavailable; displayed receipts may be stale/).waitFor();
  if(!(await dialog.getByRole('button',{name:'Run synthetic paper execution test'}).isDisabled()))throw Error('Task control allowed during outage');
  await close();
  await page.unroute('**/api/tasks?*');
  if(errors.length) throw Error(errors.join('\n'));
  console.log('All 19 cockpits, keyboard/mobile navigation, chart selection, real receipts, outage and unsigned-update gates passed');
} finally {await browser.close()}
