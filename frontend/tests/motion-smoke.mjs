// Production shell, no broker actions. Motion is presentation-only.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try {
  const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'no-preference'});
  const errors=[];let writes=0;page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes++});
  await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
  const shell=page.locator('.workstation');
  const calm=page.getByRole('button',{name:'Calm motion',exact:true});
  const graph=page.getByRole('group',{name:'ICT-SMC intelligence network'});
  const node=graph.getByRole('button',{name:'Market charts',exact:true});
  const loop=async state=>page.waitForFunction(expected=>document.querySelector('svg[aria-label="ICT-SMC intelligence network"]')?.getAttribute('data-motion-running')===expected,state);
  await calm.waitFor({timeout:5000});
  await loop('true');
  assert.ok(await graph.evaluate(async el=>{let count=0;const o=new MutationObserver(rs=>{count+=rs.length});o.observe(el,{attributes:true,subtree:true});await new Promise(r=>setTimeout(r,350));o.disconnect();return count})>0,'fluid graph did not animate');
  await node.focus();
  await page.emulateMedia({reducedMotion:'reduce'});
  await loop('false');
  assert.equal(await shell.getAttribute('data-motion'),'calm');
  assert.equal(await node.evaluate(el=>el===document.activeElement),true,'OS change must not rebuild focused graph nodes');
  assert.equal(await page.locator('[data-apex-stage] canvas').count(),0);
  assert.equal(await page.locator('.ict-pulse').first().evaluate(el=>getComputedStyle(el).animationName),'none');
  await page.emulateMedia({reducedMotion:'no-preference'});await loop('true');
  await calm.click();await loop('false');
  assert.equal(await calm.getAttribute('aria-pressed'),'true');
  // Verify the graph DOM actually stays still, not just a label.
  const mutated=await graph.evaluate(async el=>{let count=0;const o=new MutationObserver(rs=>{count+=rs.length});o.observe(el,{attributes:true,childList:true,subtree:true});await new Promise(r=>setTimeout(r,750));o.disconnect();return count});
  assert.equal(mutated,0,'calm graph still mutates');
  await page.waitForResponse(r=>r.url().includes('/api/tasks?summary=1')&&r.request().method()==='GET');
  await page.reload({waitUntil:'domcontentloaded'});await calm.waitFor();await loop('false');
  assert.equal(await calm.getAttribute('aria-pressed'),'true','calm preference not retained');
  await calm.click();await loop('true');
  await page.emulateMedia({reducedMotion:'reduce'});await loop('false');
  assert.equal(await shell.getAttribute('data-motion'),'calm');
  await page.emulateMedia({reducedMotion:'no-preference'});await loop('true');
  // Simulated browser visibility event; do not imply actual OS background scheduling.
  await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))});await loop('false');
  assert.equal(await page.locator('[data-apex-stage] canvas').count(),0);
  await page.evaluate(()=>{delete document.hidden;document.dispatchEvent(new Event('visibilitychange'))});await loop('true');
  await page.setViewportSize({width:390,height:844});
  const nav=page.getByRole('navigation',{name:'Workstation controls'});
  await nav.getByRole('button',{name:/^Updates/}).scrollIntoViewIfNeeded();await loop('false');
  await page.evaluate(()=>window.scrollTo(0,0));await loop('true');
  await node.focus();await page.keyboard.press('Enter');
  const dialog=page.getByRole('dialog');await dialog.getByRole('heading',{name:'Market charts',exact:true}).waitFor();
  await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
  assert.equal(await node.evaluate(el=>el===document.activeElement),true,'focus not restored');
  assert.equal(await nav.getByRole('button').count(),19);
  assert.equal(writes,0,'motion preferences must not write any backend state');
  const touch=await browser.newPage({viewport:{width:360,height:800},hasTouch:true,isMobile:true,reducedMotion:'reduce'});
  await touch.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
  await touch.getByRole('button',{name:'Calm motion',exact:true}).tap();
  await touch.getByRole('navigation',{name:'Workstation controls'}).getByRole('button',{name:/^Market charts/}).tap();
  await touch.getByRole('dialog').getByRole('heading',{name:'Market charts',exact:true}).waitFor();
  await touch.getByRole('button',{name:'Close menu'}).tap();await touch.close();
  assert.deepEqual(errors,[]);
  console.log('Motion: OS changes, persisted Calm, stationary SVG, visibility, offscreen, 19 controls and focus passed');
} finally {await browser.close()}
