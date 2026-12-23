// Run only against the dedicated QA identifier, with synthetic Arabic fixtures.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {existsSync,readFileSync,writeFileSync,mkdirSync,mkdtempSync,readdirSync} from "node:fs";
import {createServer} from "node:http";
import {join,resolve,dirname,basename} from "node:path";
import {setTimeout as delay} from "node:timers/promises";
import {chromium} from "playwright-core";
const [exe,root,mode] = process.argv.slice(2);
const id="com.alkatib.localvalidation21";
assert(readFileSync(exe).includes(Buffer.from(id)));
const cfg=join(process.env.APPDATA,id), store=join(cfg,"settings-store.json");
const marker=join(cfg,"synthetic-test-only");
if(existsSync(store)||existsSync(join(process.env.LOCALAPPDATA,id,"apps-v1"))) assert(existsSync(marker));
mkdirSync(cfg,{recursive:true});
writeFileSync(marker,"Local QA");
const temp=mkdtempSync(join(root,"tmp","run-")), src=join(root,"fixtures"), out=join(temp,"saved");
const input=join(src,"arabic_budget.xlsx");
const original=readFileSync(input);
let cancel=false, wrong=false, count=0, batch=false;
function call(name,args,i=1){return {type:"function",id:"op"+i,function:{name,arguments:JSON.stringify(args)}}}
const server=createServer(async(req,res)=>{
  let data="";
  for await(const chunk of req)data+=chunk;
  const msgs=JSON.parse(data).messages;
  count++;
  if(cancel){await delay(2000);res.end();return}
  let message={content:"تم"};
  if(msgs.at(-1).role!=="tool"){
    if(msgs[0].content.startsWith("أنت الكاتب")){
      const ops=[call("patch",{path:basename(input),edits:[{sheet:"الميزانية",cell:"B2",value:wrong?19:165000}]})];
      if(batch)ops.push(call("patch",{path:"arabic_report.docx",edits:[{old_string:"+8%",new_string:"+9%"}]},2),
        call("patch",{path:"arabic_deck.pptx",edits:[{slide:0,shape_id:3,para:0,new_text:"النقطة الأولى: نمو الإيرادات بنسبة 9%"}]},3));
      message={tool_calls:ops};
    } else if(msgs[0].content.startsWith("أنت المراجع")) message={tool_calls:[call("verdict",{approved:true})]};
  }
  res.end(JSON.stringify({choices:[{message}],usage:{total_tokens:100}}));
});
await new Promise(done=>server.listen(0,"127.0.0.1",done));
const baseUrl="http://127.0.0.1:"+server.address().port+"/v1";
if(mode==="upgrade")writeFileSync(store,JSON.stringify({"alkatib.settings.v1":JSON.stringify({onboarded:true,providers:[{id:"custom",name:"Synthetic",active:true,verified:true,apiKey:"test-only",baseUrl,model:"scripted"}]})}));
const socket=createServer();
await new Promise(done=>socket.listen(0,"127.0.0.1",done));
const port=socket.address().port;
await new Promise(done=>socket.close(done));
const env={...process.env,TEMP:temp,TMP:temp,WEBVIEW2_USER_DATA_FOLDER:join(temp,"webview"),
  WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:"--remote-debugging-port="+port+" --remote-debugging-address=127.0.0.1 --disable-background-networking"};
for(const k of ["PYTHONPATH","PYTHONHOME","FORGE_API_KEY","FORGE_CORE","FORGE_PY"])delete env[k];
env.PATH=[env.SystemRoot,join(env.SystemRoot,"System32"),join(env.SystemRoot,"System32","WindowsPowerShell","v1.0")].join(";");
const start=Date.now();
const proc=spawn(resolve(exe),[],{env,cwd:dirname(resolve(exe))});
async function until(fn){for(let n=0;n<240;n++){const v=await fn();if(v)return v;await delay(125)}throw Error("QA timeout")}
let browser;
try{
  await until(()=>fetch("http://127.0.0.1:"+port+"/json/version").then(r=>r.ok).catch(()=>false));
  browser=await chromium.connectOverCDP("http://127.0.0.1:"+port);
  const page=await until(()=>browser.contexts().flatMap(c=>c.pages()).find(p=>p.url().includes("tauri.localhost")));
  page.on("pageerror",e=>console.log("UI error",e.message));
  page.setDefaultTimeout(20000);
  await page.waitForSelector("#tab-apps:visible");
  const invoke=(command,args={})=>page.evaluate(([cmd,params])=>window.__TAURI_INTERNALS__.invoke(cmd,params),[command,args]);
  assert.equal((await invoke("portable_status")).portable,existsSync(join(dirname(exe),"portable.flag")));
  console.log(mode,"startup through app initialization ms",Date.now()-start);
  if(mode==="fresh"){await page.click("#onboard-skip");await page.waitForSelector("#onboard",{state:"hidden"})}
  if(mode==="upgrade"){
    const migrated=JSON.parse(await invoke("load_settings",{key:"alkatib.settings.v1"}));
    assert.equal(migrated.providers[0].apiKey,"test-only");
    assert(!readFileSync(store,"utf8").includes("test-only"));
  }
  const job=(taskText,inputFolder=input)=>invoke("run_job",{inputFolder,outputFolder:out,task:"edit",taskText,apiKey:"test-only",model:"scripted",baseUrl,disabledSkills:[],context:"",profile:null});
  const prompt="من فضلك عدّل B2 إلى 165000.";
  cancel=true;
  const before=count;
  const stopping=job(prompt).catch(e=>String(e));
  await until(()=>count>before);
  assert.equal(await invoke("stop_job"),true);
  assert.match(String(await stopping),/أوقفت/);
  cancel=false;
  assert.deepEqual(readdirSync(out),[]);
  wrong=true;
  const bad=await job(prompt);
  assert(!bad.ok,JSON.stringify(bad));
  assert.deepEqual(readdirSync(out),[]);
  wrong=false;
  const good=await job(prompt);
  assert(good.ok,JSON.stringify(good));
  assert.equal(good.files.length,1);
  batch=true;
  const pack=await job("عدّل الملفات الثلاثة arabic_report.docx و arabic_budget.xlsx و arabic_deck.pptx",src);
  assert(pack.ok,JSON.stringify(pack));
  assert.equal(pack.files.length,3);
  assert.deepEqual(original,readFileSync(input));
  assert(pack.files.every(f=>existsSync(f)));
  writeFileSync(join(root,mode+".json"),JSON.stringify(pack.files));
  console.log("PASS native cancellation, invalid value blocked, saved verified workbook and three-file batch",count);
}finally{
  await browser?.close();
  if(proc.exitCode===null)proc.kill();
  server.closeAllConnections();
  server.close();
}
