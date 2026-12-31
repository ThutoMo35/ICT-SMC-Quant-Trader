// Verify our product identity in the production UI; upstream notices are not product labels.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try {
 const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'reduce'});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 await page.getByRole('heading',{name:'ICT-SMC Quant Trader',exact:true}).waitFor();
 assert.equal(await page.title(),'ICT-SMC Command Center | ICT-SMC Quant Trader');
 await page.getByRole('heading',{name:'ICT-SMC Command Center',exact:true}).waitFor();
 const graph=page.getByRole('group',{name:'ICT-SMC intelligence network',exact:true});
 await graph.getByRole('button',{name:'Market charts',exact:true}).waitFor();
 const inspect=async()=>{
  const names=await page.locator('body').evaluate(root=>[root.innerText,...Array.from(root.querySelectorAll('[aria-label],[title],[alt]')).flatMap(el=>['aria-label','title','alt'].map(a=>el.getAttribute(a)||''))]);
  assert.ok(names.every(text=>!(/\bAPEX\b/i.test(text))),'former product brand remains in visible text or accessibility labels');
 };
 await inspect();
 const nav=page.getByRole('navigation',{name:'Workstation controls'});
 assert.equal(await nav.getByRole('button').count(),19);
 for(const name of ['Market charts','Risk governor','System health','Updates']){
  await nav.getByRole('button',{name:new RegExp('^'+name)}).click();
  await page.getByRole('dialog').getByRole('heading',{name,exact:true}).waitFor();
  await inspect();await page.getByRole('button',{name:'Close menu'}).click();
 }
 await page.setViewportSize({width:360,height:800});await inspect();
 console.log('ICT-SMC Command Center title, graph, visible/accessibility labels and 19 controls verified');
} finally{await browser.close()}
