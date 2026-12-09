import {chromium,expect,test} from "@playwright/test";
import {resolve} from "node:path";
import {catalogue} from "./catalogue";
for(const width of [390,768,1440]) test("release layouts at "+width,async({baseURL},info)=>{
 const ext=resolve("tests/zoom-extension");
 const context=await chromium.launchPersistentContext("",{channel:"chromium",executablePath:process.env.CHROMIUM_PATH,viewport:{width,height:900},baseURL,args:["--disable-extensions-except="+ext,"--load-extension="+ext]});
 try{
 const page=await context.newPage();
 await catalogue(page,25,"wide","admin",true);
 const worker=context.serviceWorkers()[0]??await context.waitForEvent("serviceworker");
 for(const zoom of [1,2]){
 await page.goto("/w/supplier/datasets/catalogue");
 const originalRatio=await page.evaluate(()=>devicePixelRatio);
 await worker.evaluate(async factor=>{const api=(globalThis as any).chrome.tabs;const tabs=await api.query({});const tab=tabs.find((t:any)=>t.url?.includes("/w/supplier/"));await api.setZoom(tab.id,factor)},zoom);
 if(zoom===2)await expect.poll(()=>page.evaluate(()=>devicePixelRatio)).toBe(originalRatio*2);
 const capture=async(name:string)=>{
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth)).toBe(0);
 await page.screenshot({path:info.outputPath(name+"-"+width+"-"+zoom+"x.png")});
 };
 await expect(page.locator("html")).toHaveAttribute("data-theme","dark");
 await expect(page.locator(".record-grid tbody tr")).toHaveCount(25);
 await capture("grid");
 if(await page.evaluate(()=>matchMedia("(max-width:600px)").matches)){
 const toggle=page.getByRole("button",{name:"Toggle navigation"});await toggle.focus();await page.keyboard.press("Enter");await expect(page.getByRole("navigation").getByRole("link").first()).toBeFocused();await page.keyboard.press("Escape");await expect(toggle).toBeFocused();
 }
 const opener=page.getByRole("button",{name:"Edit",exact:true}).first();await opener.focus();await page.keyboard.press("Enter");await expect(page.getByLabel("product_id",{exact:true})).toBeFocused();await capture("editor");await page.getByRole("button",{name:"Cancel",exact:true}).focus();await page.keyboard.press("Enter");await expect(opener).toBeFocused();
 await page.getByRole("button",{name:"Review submission"}).click();await expect(page.getByRole("heading",{name:"Proposed field changes"})).toBeVisible();await capture("review");
 await page.goto("/w/supplier/jobs?run=run1");await expect(page.getByText("Price validation failed")).toBeVisible();await capture("run");
 }
 }finally{await context.close()}
});
