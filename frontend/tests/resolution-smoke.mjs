// Real production viewport reflow. CSS pixels are not physical display pixels.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
try {
 const page=await browser.newPage({viewport:{width:320,height:640},reducedMotion:'reduce',deviceScaleFactor:2});
 const errors=[];let writes=0;page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().includes('/api/')&&r.method()!=='GET')writes++});
 await page.goto('http://127.0.0.1:8766/',{waitUntil:'domcontentloaded'});
 await page.getByRole('heading',{name:'ICT-SMC Command Center',exact:true}).waitFor();
 const nav=page.getByRole('navigation',{name:'Workstation controls'});
 assert.equal(await nav.getByRole('button').count(),19);
 const names=await nav.getByRole('button').locator('.node-label > span').allTextContents();
 // A scaled full-width SVG made 12px price labels unreadable at 320 CSS px.
 await nav.getByRole('button',{name:/^Market charts/}).click();
 const chart=page.getByRole('img',{name:'Historical BTCUSDT candlesticks'});
 await chart.waitFor();
 const axisSize=await chart.locator('text').first().evaluate(el=>parseFloat(getComputedStyle(el).fontSize)*Math.hypot(el.getScreenCTM().a,el.getScreenCTM().b));
 assert.ok(axisSize>=12-0.05,'chart price labels below 12 CSS pixels: '+axisSize);
 const scroll=page.getByRole('region',{name:'Scrollable historical candlestick chart'});
 await scroll.waitFor();
 await page.waitForFunction(()=>{const e=document.querySelector('.chart-scroll');return e&&e.scrollWidth>e.clientWidth&&e.scrollLeft>0});
 await scroll.focus();
 await page.keyboard.press('Home');
 await page.waitForFunction(()=>document.querySelector('.chart-scroll')?.scrollLeft===0);
 await page.keyboard.press('End');
 await page.waitForFunction(()=>{const e=document.querySelector('.chart-scroll');return e&&e.scrollLeft>=e.scrollWidth-e.clientWidth-1});
 await page.getByRole('button',{name:'Close menu'}).click();
 const failures=[];
 const dimensions=async(label,locator)=>{const info=await locator.evaluate(el=>({w:el.clientWidth,scroll:el.scrollWidth,children:[...el.querySelectorAll('*')].filter(e=>e.scrollWidth>e.clientWidth+1&&e.clientWidth>0&&['DIV','DL','SECTION','BUTTON','HEADER','LABEL'].includes(e.tagName)).slice(0,10).map(e=>[e.tagName,e.className,e.clientWidth,e.scrollWidth])}));if(info.scroll>info.w+1)failures.push({label,...info})};
 for(const [width,height] of [[320,640],[360,800],[768,1024],[1024,768],[1920,1080],[2560,1440],[3840,2160],[640,360],[320,640]]){
  await page.setViewportSize({width,height});
  await dimensions('shell '+width,page.locator('html'));
  const visible=await page.locator('.app-state').evaluate(el=>el.innerText.includes('Live execution not authorized')&&el.getBoundingClientRect().right<=innerWidth);
  assert.equal(visible,true,'Risk badge must remain in the viewport width');
  if(width===320||width===640)for(let i=0;i<names.length;i++){
   const button=nav.getByRole('button').nth(i);
   await button.click();
   const dialog=page.getByRole('dialog');
   await dialog.getByRole('heading',{name:names[i],exact:true}).waitFor();
   await page.waitForTimeout(180);
   await dimensions(names[i]+' '+width,dialog);
   const close=dialog.getByRole('button',{name:'Close menu'});
   const box=await close.boundingBox();if(!box||box.x<0||box.x+box.width>width+1)failures.push({label:names[i]+' close '+width,box});
   await close.click();
   await dialog.waitFor({state:'hidden'});
  }
 }
 assert.deepEqual(failures,[],'horizontal overflow in shell or cockpit');
 assert.deepEqual(errors,[]);assert.equal(writes,0);
 console.log('Viewport reflow, 19 cockpit access, anchored close controls, zero API writes passed');
} finally{await browser.close()}
