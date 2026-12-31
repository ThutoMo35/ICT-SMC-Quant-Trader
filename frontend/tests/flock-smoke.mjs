// Production, read-only browser: decorative flock never moves semantic controls.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try {
 const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'no-preference'});
 const errors=[];let writes=0;page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes++});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 const graph=page.getByRole('group',{name:'ICT-SMC intelligence network'});
 const particle=graph.locator('[data-flock-agent]');
 await graph.getByRole('button',{name:'Market charts',exact:true}).waitFor();
 await page.waitForFunction(()=>document.querySelector('svg[aria-label="ICT-SMC intelligence network"]')?.getAttribute('data-motion-running')==='true');
 assert.equal(await particle.count(),12,'bounded decorative flock is missing');
 const semantic=async()=>graph.getByRole('button').evaluateAll(es=>es.map(e=>[e.getAttribute('aria-label'),e.getAttribute('cx'),e.getAttribute('cy'),e.getAttribute('r'),e.getAttribute('tabindex')]));
 const positions=()=>particle.evaluateAll(es=>es.map(e=>e.getAttribute('transform')));
 const original=await semantic(),initial=await positions();
 assert.equal(original.length,19);
 await page.waitForTimeout(350);assert.deepEqual(await positions(),initial,'idle flock should stay anchored');
 const box=await particle.first().boundingBox();assert.ok(box);
 await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
 await page.waitForFunction(start=>Array.from(document.querySelectorAll('[data-flock-agent]')).some((e,i)=>e.getAttribute('transform')!==start[i]),initial);
 const moving=await positions();await page.waitForTimeout(250);assert.notDeepEqual(await positions(),moving,'flock must move continuously in response to pointer');
 assert.deepEqual(await semantic(),original,'semantic hit targets moved');
 await page.mouse.move(5,5);
 await page.waitForFunction(start=>Array.from(document.querySelectorAll('[data-flock-agent]')).every((e,i)=>e.getAttribute('transform')===start[i]),initial,{timeout:8000});
 const node=graph.getByRole('button',{name:'Market charts',exact:true});await node.focus();
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.waitForFunction(()=>document.querySelector('svg[aria-label="ICT-SMC intelligence network"]')?.getAttribute('data-motion-running')==='false');
 assert.equal(await graph.locator('[data-flock]').getAttribute('aria-hidden'),'true');
 assert.deepEqual(await positions(),initial);
 await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
 await page.waitForTimeout(350);assert.deepEqual(await positions(),initial,'reduced-motion pointer must not animate');
 assert.equal(await node.evaluate(e=>document.activeElement===e),true);
 await page.keyboard.press('Enter');await page.getByRole('dialog').getByRole('heading',{name:'Market charts',exact:true}).waitFor();await page.keyboard.press('Escape');
 await page.getByRole('dialog').waitFor({state:'hidden'});
 assert.equal(await node.evaluate(e=>document.activeElement===e),true);
 assert.deepEqual(errors,[]);assert.equal(writes,0);
 console.log('12 anchored flock particles: idle/interaction/settle/reduced motion, fixed 19 controls and focus verified');
} finally {await browser.close()}
