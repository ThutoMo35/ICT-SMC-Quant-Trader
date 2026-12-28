// Executed only in CI against a freshly started loopback app; no broker accounts.
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true});
try {
  const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'reduce'});
  const errors=[];page.on('pageerror',err=>errors.push(String(err)));
  await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
  await page.getByRole('heading',{name:'ICT-SMC Quant Trader'}).waitFor();
  const checks=[
    ['Backtesting','Run historical scanner and risk metrics','Cost sensitivity and risk-adjusted performance'],
    ['Optimisation','Run sniper challenger comparison','Full diagnostic result'],
    ['Trading strategy','Run top-down analysis','Top-down alignment: abstain'],
    ['HCIDM','Generate today’s trading plan','Daily plan ·'],
    ['Execution','Run synthetic paper execution test','Trade validation — hypothetical fills only']
  ];
  for(const [node,button,expected] of checks){
    await page.locator(`svg [aria-label="${node}"]`).first().click();
    await page.getByRole('button',{name:button,exact:true}).click();
    await page.getByText(expected,{exact:false}).first().waitFor({timeout:45000});
    if(node==='Optimisation')await page.getByRole('heading',{name:'HCIDM optimization and fine-tuning needs'}).waitFor();
    if(node==='Trading strategy'){await page.getByRole('heading',{name:'Validated FVGs and order blocks'}).waitFor();await page.getByRole('heading',{name:'ICT/SMC market structure labels'}).waitFor();}
    await page.getByText(/ · completed/).last().waitFor({timeout:45000});
    await page.getByRole('button',{name:'Close menu'}).click();
    console.log(`${node}: click -> actual backend task -> result passed`);
  }
  await page.locator('svg [aria-label="Market data"]').first().click();
  await page.getByText(/Indicative FX session clock/).waitFor();
  await page.getByRole('button',{name:'Close menu'}).click();
  if(errors.length) throw Error(errors.join('\n'));
  console.log('Command center click-through and session display passed');
} finally {await browser.close()}
