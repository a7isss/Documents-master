import assert from "node:assert/strict";
import { chromium } from "playwright-core";
import { preview } from "vite";

const server = await preview({preview:{host:"127.0.0.1", port:0}});
let browser;
try {
  browser = await chromium.launch({channel:"msedge"});
  const page = await browser.newPage({viewport:{width:1080,height:720}});
  const errors = [];
  page.on("pageerror", e=>{console.log(e);errors.push(String(e));});
  page.setDefaultTimeout(8000);
  await page.addInitScript(()=>{
    let saved=JSON.stringify({onboarded:true, providers:[{id:"groq",baseUrl:"http://localhost",name:"Test",apiKey:"sample",model:"mock",active:true,verified:true}]});
    window.jobs=[];
    let stop;
    window.__TAURI_INTERNALS__={
      transformCallback(){return 1;},
      async invoke(command,args){
        switch(command){
          case "load_settings":return saved;
          case "save_settings":saved=args.value;return;
          case "portable_status":return {portable:false};
          case "default_output_folder":return "D:/Results";
          case "pick_document":return "D:/Q4-تقرير.docx";
          case "plugin:event|listen":return 1;
          case "plugin:event|unlisten":return;
          case "open_result":window.opened=args.path;return;
          case "stop_job":stop("stopped");return true;
          case "run_job":
            window.jobs.push(args);
            if(args.taskText==="stop")return new Promise((_,reject)=>{stop=reject;});
            return {ok:true,message:"اكتمل التعديل",files:["D:/Results/new.docx"],folder:"D:/Results",
                    raw:{outcome:"edited",changes:[{file:"تقرير.docx",location:"B2",before:"91%",after:"93%"}]}};
          default: throw Error(command);
        }
      }
    };
    window.__TAURI_EVENT_PLUGIN_INTERNALS__={unregisterListener(){}};
  });
  await page.goto(server.resolvedUrls.local[0]);
  await page.getByText("D:/Results",{exact:true}).waitFor();
  assert.equal(await page.inputValue("#task"),"local");
  assert.equal(await page.locator("#onboard:visible").count(),0);
  await page.screenshot({path:"dist/offline-home.png"});
  await page.selectOption("#local-action","number");
  await page.setViewportSize({width:820,height:560});
  await page.screenshot({path:"dist/offline-cell.png"});
  assert.ok(await page.evaluate(()=>document.querySelector(".composer").scrollWidth <= document.querySelector(".composer").clientWidth + 1));
  await page.selectOption("#task","edit");
  const input = page.locator("#task-text");
  await input.fill("عدّل نسبة الإنجاز");
  await input.press("Enter");
  await page.locator("#input-folder").waitFor();
  assert.equal(await page.evaluate(()=>window.jobs.length),0);
  await page.click("#run");
  await page.locator("button.session-item, .err").first().waitFor();
  if (await page.locator(".err").count()) throw Error(await page.locator(".err").first().textContent());
  assert.equal(await page.locator("#input-folder").inputValue(),"D:/Results/new.docx");
  await page.getByText("فتح النسخة",{exact:false}).click();
  assert.equal(await page.evaluate(()=>window.opened),"D:/Results/new.docx");
  await page.click("#new-session");
  assert.equal(await page.locator("#input-folder").inputValue(),"");
  await page.click(".session-item");
  await input.fill("واجعلها ٩٣٪");
  await input.press("Enter");
  await page.waitForFunction(()=>window.jobs.length===2);
  const job=await page.evaluate(()=>window.jobs.at(-1));
  assert.equal(job.inputFolder,"D:/Results/new.docx");
  assert.match(job.context,/نسبة الإنجاز/);
  await input.fill("stop");
  await page.click("#run");
  await page.click("#stop");
  await page.getByText("stopped",{exact:true}).waitFor();
  await page.click("#new-session");
  await page.selectOption("#task","edit");
  await page.click("#pick-file");
  await input.fill("غيّر نسبة الإنجاز إلى 91% في Q4 2026");
  for(const [width,height] of [[1080,720],[820,560]]){
    await page.setViewportSize({width,height});
    assert.ok(await page.evaluate(()=>document.documentElement.dir==="rtl" &&
      [...document.querySelectorAll("main:not([hidden]),.composer")].every(n=>n.scrollWidth<=n.clientWidth+1)));
    await page.screenshot({path:"dist/check-"+width+".png"});
  }
  page.once("dialog",d=>d.accept());
  await page.click("#clear-history");
  await page.locator(".session-item button,button.session-item").first().waitFor({state:"detached"});
  assert.deepEqual(errors,[]);
  console.log("PASS Edge UI, mock IPC, edit, restore, follow-up, stop, delete, RTL at 2 sizes");
} finally {
  await browser?.close();
  server.httpServer.close();
}
