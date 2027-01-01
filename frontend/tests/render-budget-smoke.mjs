// Actual production WebGL framebuffer, not a CSS size or a mocked renderer.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try {
 const page=await browser.newPage({viewport:{width:1440,height:900},deviceScaleFactor:1,reducedMotion:'no-preference'});
 const errors=[];let writes=0;
 page.on('pageerror',e=>errors.push(String(e)));
 page.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes++});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 const nav=page.getByRole('navigation',{name:'Workstation controls'});
 const canvas=page.locator('[data-apex-stage] canvas');
 await canvas.waitFor({timeout:30000});
 const measure=()=>canvas.evaluate(el=>{
  const stage=el.closest('[data-apex-stage]');
  const scale=new DOMMatrixReadOnly(getComputedStyle(stage).transform).a;
  const rect=el.getBoundingClientRect();
  const gl=el.getContext('webgl2');
  const ext=gl?.getExtension('WEBGL_debug_renderer_info');
  return {dpr:devicePixelRatio,scale,css:[rect.width,rect.height],layout:[el.clientWidth,el.clientHeight],buffer:[el.width,el.height],drawing:gl?[gl.drawingBufferWidth,gl.drawingBufferHeight]:null,renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):null,lost:gl?.isContextLost()};
 });
 const cdp=await page.context().newCDPSession(page);
 const receipts=[];
 for(const [width,height,dpr] of [[1440,900,1],[1440,900,2],[1440,900,3],[1920,1080,2],[640,900,2],[640,900,3],[1440,900,1]]){
  await cdp.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:dpr,mobile:false});
  await page.waitForFunction(({width,dpr})=>innerWidth===width&&devicePixelRatio===dpr,{width,dpr});
  // Wait for ResizeObserver and the renderer to apply the new stage allocation.
  await page.waitForTimeout(400);
  await canvas.waitFor({timeout:30000});
  let m=await measure();
  const deadline=Date.now()+6000;
  const wanted=m=>Math.max(90,Math.min(840,Math.floor(900*m.scale*m.dpr)))/900;
  while(Date.now()<deadline&&Math.abs(m.buffer[0]-m.layout[0]*wanted(m))>2){await page.waitForTimeout(150);m=await measure()}
  console.log(JSON.stringify({width,height,...m,expected:wanted(m)}));
  receipts.push(m);
  assert.ok(m.drawing&&!m.lost,'live WebGL2 context required');
  assert.deepEqual(m.drawing,m.buffer);
  assert.ok(m.scale>0&&m.layout.every(n=>n===900));
  assert.ok(Math.abs(m.buffer[0]-m.layout[0]*wanted(m))<=2,'backing width must match scaled pixel budget');
  assert.ok(Math.abs(m.buffer[1]-m.layout[1]*wanted(m))<=2,'backing height must match scaled pixel budget');
  assert.ok(m.buffer[0]*m.buffer[1]<=840*840,'840px square workstation budget exceeded');
  assert.equal(await nav.getByRole('button').count(),19);
 }
 assert.ok(receipts[0].buffer[0]<900,'small stage should not allocate unscaled pixels');
 assert.ok(receipts[1].buffer[0]>receipts[0].buffer[0],'DPR-only increase must be detected');
 assert.ok(receipts[2].buffer[0]>=receipts[1].buffer[0]);
 assert.ok(receipts[4].buffer[0]<receipts[1].buffer[0],'smaller layout at the same DPR must reduce allocation');
 assert.deepEqual(receipts.at(-1).buffer,receipts[0].buffer,'resize back must restore allocation');
 await page.emulateMedia({reducedMotion:'reduce'});
 await canvas.waitFor({state:'detached'});
 await nav.getByRole('button',{name:/^Market charts/}).click();
 await page.getByRole('dialog').getByRole('heading',{name:'Market charts',exact:true}).waitFor();
 await page.getByRole('button',{name:'Close menu'}).click();
 assert.equal(writes,0);assert.deepEqual(errors,[]);
 console.log('Scaled framebuffer, live DPR-only/viewport changes, reduced motion and fixed controls passed');
} finally {await browser.close()}
