// Dedicated local fixture uses no actual API key, broker or provider.
import {chromium} from "playwright";
const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH,args:["--no-sandbox"]}:{})});
try{
 const page=await browser.newPage();
 const errors=[];page.on("pageerror",e=>errors.push(String(e)));
 await page.goto("http://127.0.0.1:8766/",{waitUntil:"domcontentloaded"});
 const nav=page.getByRole("navigation",{name:"Workstation controls"});
 await nav.getByRole("button",{name:/^Credentials/}).click();
 const region=page.getByRole("region",{name:"Provider API keys"});
 await region.getByText(/API key required/).waitFor();
 const key=region.getByLabel("Financial Datasets API key");
 if(await key.getAttribute("type")!=="password")throw Error("Key field is not masked");
 await key.fill("fixture-browser-only");
 await region.getByRole("button",{name:"Save API key",exact:true}).click();
 await region.getByText(/Saved to local OS keychain/).waitFor();
 if(await key.inputValue()!=="")throw Error("Key field not cleared");
 const status=await page.request.get("http://127.0.0.1:8766/api/provider-keys");
 if(!status.ok()||(await status.text()).includes("fixture-browser-only"))throw Error("Status leaked key or failed");
 page.once("dialog",d=>d.accept());
 await region.getByRole("button",{name:"Test read-only provider connection"}).click();
 await region.getByText(/Read-only discovery succeeded; 1 tools advertised/).waitFor();
 page.once("dialog",d=>d.accept());
 await region.getByRole("button",{name:"Forget saved API key"}).click();
 await region.getByText(/API key required/).waitFor();
 if(!(await region.getByRole("button",{name:"Test read-only provider connection"}).isDisabled()))throw Error("Missing key did not block connection");
 if(errors.length)throw Error(errors.join("\n"));
 console.log("Provider keys: masked prompt, save, redacted status, approved mock discovery, forget passed");
}finally{await browser.close();}
