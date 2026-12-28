// Browser -> actual loopback HTTP backend -> fake MT5 valuation only.
// No real terminal is connected and no order API is invoked.
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try{
 const page=await browser.newPage({viewport:{width:1280,height:900},reducedMotion:'reduce'});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 const nav=page.getByRole('navigation',{name:'Workstation controls'});
 const dialog=page.getByRole('dialog');
 await nav.getByRole('button',{name:/^Execution/}).click();
 const response=page.waitForResponse(r=>r.url().endsWith('/api/brokers')&&r.request().method()==='POST'&&r.status()===200);
 await dialog.getByRole('button',{name:'Reconcile demo inventory (read-only)'}).click();
 const inventory=await (await response).json();
 if(!inventory.reconciliation.receipt_id||inventory.reconciliation.broker_risk_ledger_reconciled)throw Error('unexpected fixture inventory gate');
 await dialog.getByText(/Read-only broker inventory recorded/).waitFor();
 await dialog.getByRole('button',{name:'Close menu'}).click();
 await nav.getByRole('button',{name:/^Risk governor/}).click();
 await dialog.getByRole('heading',{name:'Broker risk preview (read-only)'}).waitFor();
 await dialog.getByLabel('Exact symbol').fill('EURUSD.a');
 await dialog.getByLabel('Lots').fill('0.01');
 await dialog.getByLabel('Stop price').fill('1.199');
 await dialog.getByLabel('Target price').fill('1.203');
 const risk=page.waitForResponse(r=>r.url().endsWith('/api/brokers')&&r.request().method()==='POST'&&r.status()===200);
 await dialog.getByRole('button',{name:'Calculate hypothetical broker risk'}).click();
 const valuation=(await (await risk).json()).valuation;
 if(!valuation.valuation_receipt_id||valuation.inventory_receipt_id!==inventory.reconciliation.receipt_id||valuation.execution_authorized!==false||Math.abs(valuation.gross_stop_loss-1.1)>1e-8)throw Error('incorrect linked fixture risk valuation');
 await dialog.getByText(/Archived valuation/).waitFor();
 await dialog.getByText(/No order authority/).waitFor();
 console.log('Fixture MT5 browser inventory and exact broker valuation receipt passed; no order authorization');
} finally {await browser.close()}
