import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try{
 const page=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 const network=page.getByRole('navigation',{name:'Workstation controls'});
 await network.getByRole('button',{name:/^Execution/}).click();
 const panel=page.getByRole('region',{name:'Native check evidence'});
 await panel.getByRole('heading',{name:'Native MT5 check evidence (read-only)'}).waitFor();
 await panel.getByText('Local archived checks reviewed.',{exact:true}).waitFor();
 await panel.getByText('Historical check receipts',{exact:true}).waitFor();
 await panel.locator('dl').getByText('1',{exact:true}).first().waitFor();
 await panel.getByText(/Service at review: Not ready/).waitFor();
 await panel.getByText(/XAUUSD · H1 · Closed bars 3 \/ 160/).waitFor();
 await panel.getByText(/This panel cannot submit or authorize orders/).waitFor();
 const r=await page.request.get('http://127.0.0.1:8766/api/native-evidence');
 const j=await r.json();
 if(j.market_validated_receipts!==1||j.market_series?.[0]?.closed_bars!==3||'bid' in j.market_series[0]||j.historical_checks!==1||j.historical_check_passed!==1||j.execution_authorized!==false||'history' in j||'login' in j||'equity' in j)throw Error('Unexpected or exposed archive fields');
 await page.route('**/api/native-evidence',r=>r.fulfill({status:503,contentType:'application/json',body:'{"error":"outage"}'}));
 await panel.getByRole('button',{name:'Refresh native check evidence'}).click();
 await panel.getByRole('alert').getByText(/Native evidence backend unavailable/).waitFor();
 if(await panel.getByText('Historical check receipts',{exact:true}).count())throw Error('Stale receipt remained visible');
 await page.unroute('**/api/native-evidence');
 await panel.getByRole('button',{name:'Refresh native check evidence'}).click();
 await panel.getByText('Local archived checks reviewed.',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Close menu'}).click();
 await network.getByRole('button',{name:/^Optimisation/}).click();
 const validation=page.getByRole('region',{name:'Historical validation evidence'});
 await validation.getByText('Qualified strategy combinations',{exact:true}).waitFor();
 await validation.getByText('0 / 22',{exact:true}).waitFor();
 await validation.getByText(/No model promotion; no execution authority/).waitFor();
 await page.getByRole('button',{name:'Close menu'}).click();
 await network.getByRole('button',{name:/^Market charts/}).click();
 const dialog=page.getByRole('dialog');
 await dialog.getByRole('img',{name:'Historical BTCUSDT candlesticks'}).waitFor();
 await dialog.getByLabel('Chart source').selectOption('native');
 await dialog.getByLabel('Native series').getByRole('option',{name:'XAUUSD · H1'}).waitFor({state:'attached'});
 await dialog.getByLabel('Native series').selectOption({label:'XAUUSD · H1'});
 await dialog.getByRole('img',{name:'Historical XAUUSD candlesticks'}).waitFor();
 await dialog.getByText(/Closed bars 3 \/ 160 · partial/).waitFor();
 await dialog.getByText(/raw broker server timestamps; not UTC/).waitFor();
 await dialog.getByText(/MT5 tick volume 5/).waitFor();
 if(await dialog.getByLabel('Inspect candle').locator('option').count()!==3)throw Error('Partial native chart not respected');
 if(await dialog.getByRole('img',{name:'Historical BTCUSDT candlesticks'}).count())throw Error('Bundled chart survived native selection');
 const path='http://127.0.0.1:8766/api/chart?source=native&symbol=XAUUSD&timeframe=H1';
 const chart=await (await page.request.get(path)).json();
 if(chart.symbol!=='XAUUSD'||chart.time_basis!=='BROKER_SERVER_RAW_UNVERIFIED'||chart.current_quote_verified!==false||chart.strategy_data_eligible!==false||chart.bars?.length!==3||'login' in chart||'bid' in chart)throw Error('Native chart scope/evidence mismatch');
 const unmatched=await page.request.get(path.replace('XAUUSD','EURUSD'));
 if(unmatched.status()!==404||'bars' in await unmatched.json())throw Error('Unknown native series returned a chart');
 await page.route('**/api/chart?*',r=>r.fulfill({status:503,contentType:'application/json',body:'{"error":"outage"}'}));
 await dialog.getByRole('button',{name:'Reload chart'}).click();
 await dialog.getByText(/Selected native chart unavailable or invalid/).waitFor();
 if(await dialog.getByRole('img',{name:/candlesticks/}).count())throw Error('Old chart survived outage');
 await page.unroute('**/api/chart?*');
 await dialog.getByRole('button',{name:'Reload chart'}).click();
 await dialog.getByRole('img',{name:'Historical XAUUSD candlesticks'}).waitFor();
 // Deliberately resolve an older native request after a newer bundled
 // chart is visible. The cleanup must invalidate the latest generation,
 // not restore the generation captured on mount.
 let releaseNative;
 const nativeGate=new Promise(resolve=>{releaseNative=resolve});
 let startedNative;
 const nativeStarted=new Promise(resolve=>{startedNative=resolve});
 await page.route('**/api/chart?source=native&*',async route=>{
   startedNative();
   await nativeGate;
   await route.fulfill({json:chart});
 });
 await dialog.getByRole('button',{name:'Reload chart'}).click();
 let startTimer;
 try{await Promise.race([nativeStarted,new Promise((_,reject)=>{startTimer=setTimeout(()=>reject(Error('Native chart route did not start')),8000)})]);}
 finally{clearTimeout(startTimer);}
 await dialog.getByLabel('Chart source').selectOption('bundled');
 await dialog.getByRole('img',{name:'Historical BTCUSDT candlesticks'}).waitFor();
 const olderResponse=page.waitForResponse(r=>r.url()===path);
 releaseNative();
 await (await olderResponse).finished();
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
 if(await dialog.getByRole('img',{name:'Historical XAUUSD candlesticks'}).count())throw Error('Late native response replaced the selected bundled chart');
 await dialog.getByRole('img',{name:'Historical BTCUSDT candlesticks'}).waitFor();
 await page.unroute('**/api/chart?source=native&*');
 console.log('native archive and chart actual loopback -> ICT-SMC Command Center, exact selection, redaction, mobile, outage, recovery and late-response isolation passed');
}finally{await browser.close();}
