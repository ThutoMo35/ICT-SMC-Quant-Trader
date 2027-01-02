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
 await page.close();
 // Controlled cadence test: retain the very same eight-second return gate.
 // Delay actual native rAF callbacks in this test page only; do not mock position,
 // pointer events, task state, or the production animation clock.
 const slow=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'no-preference'});
 const slowErrors=[];let slowWrites=0;slow.on('pageerror',e=>slowErrors.push(String(e)));slow.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')slowWrites++});
 try {
  await slow.addInitScript(()=>{
   const raf=window.requestAnimationFrame.bind(window),cancel=window.cancelAnimationFrame.bind(window);
   let sequence=0;const pending=new Map(),last=new WeakMap();
   const diag=window.__flockCadence={slow:false,intervals:[],leaves:0};
   window.requestAnimationFrame=cb=>{
    const id=++sequence,entry={timer:0,frame:0};pending.set(id,entry);
    const schedule=()=>{entry.frame=raf(t=>{
     pending.delete(id);
     const prev=last.get(cb);last.set(cb,t);
     if(diag.slow&&prev!==undefined&&diag.intervals.length<1000)diag.intervals.push(t-prev);
     cb(t);
    })};
    if(diag.slow)entry.timer=setTimeout(schedule,400);else schedule();
    return id;
   };
   window.cancelAnimationFrame=id=>{
    const e=pending.get(id);if(!e)return;
    clearTimeout(e.timer);if(e.frame)cancel(e.frame);pending.delete(id);
   };
  });
  await slow.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
  const g=slow.getByRole('group',{name:'ICT-SMC intelligence network'});
  await g.getByRole('button',{name:'Market charts',exact:true}).waitFor();
  await slow.waitForFunction(()=>document.querySelector('svg[aria-label="ICT-SMC intelligence network"]')?.getAttribute('data-motion-running')==='true');
  const particles=g.locator('[data-flock-agent]');
  const home=await particles.evaluateAll(es=>es.map(e=>e.getAttribute('transform')));
  const controls=await g.getByRole('button').evaluateAll(es=>es.map(e=>[e.getAttribute('aria-label'),e.getAttribute('cx'),e.getAttribute('cy')]));
  await g.evaluate(el=>el.closest('.network').addEventListener('pointerleave',()=>window.__flockCadence.leaves++));
  const target=await particles.first().evaluate(el=>{
   const svg=el.ownerSVGElement,transform=el.transform.baseVal.getItem(0).matrix,p=svg.createSVGPoint();
   p.x=transform.e+35;p.y=transform.f;
   const q=p.matrixTransform(svg.getScreenCTM());return {x:q.x,y:q.y};
  });
  await slow.mouse.move(target.x,target.y);
  await slow.waitForFunction(start=>Array.from(document.querySelectorAll('[data-flock-agent]')).some((e,i)=>e.getAttribute('transform')!==start[i]),home);
  await slow.waitForTimeout(3000);
  assert.equal(await g.locator('[data-flock]').getAttribute('data-flock-state'),'pointer_active');
  await slow.mouse.move(5,5);
  await slow.evaluate(()=>{window.__flockCadence.slow=true;window.__flockCadence.intervals=[]});
  const since=Date.now();
  try {
   await slow.waitForFunction(start=>Array.from(document.querySelectorAll('[data-flock-agent]')).every((e,i)=>e.getAttribute('transform')===start[i]),home,{timeout:8000,polling:100});
  } finally {
   const data=await slow.evaluate(()=>{
    const d=window.__flockCadence,intervals=d.intervals.slice().sort((a,b)=>a-b);
    return {frames:intervals.length,medianIntervalMs:intervals[Math.floor(intervals.length/2)]??null,maxIntervalMs:intervals.at(-1)??null,
      pointerLeaves:d.leaves,motionRunning:document.querySelector('svg[aria-label="ICT-SMC intelligence network"]')?.getAttribute('data-motion-running'),
      flockState:document.querySelector('[data-flock]')?.getAttribute('data-flock-state')};
   });
   console.log('Constrained flock cadence:',JSON.stringify({...data,returnElapsedMs:Date.now()-since}));
   assert.ok(data.pointerLeaves>=1,'actual pointer leave not observed');
   assert.ok(data.frames>=2&&data.maxIntervalMs>=350,'constrained native frame cadence not exercised');
  }
  assert.equal(await g.locator('[data-flock]').getAttribute('data-flock-state'),'anchored');
  assert.deepEqual(await g.getByRole('button').evaluateAll(es=>es.map(e=>[e.getAttribute('aria-label'),e.getAttribute('cx'),e.getAttribute('cy')])),controls);
  assert.deepEqual(slowErrors,[]);assert.equal(slowWrites,0);
 } finally {await slow.close()}

} finally {await browser.close()}
