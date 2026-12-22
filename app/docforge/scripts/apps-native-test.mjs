// Only for a dedicated verification build. Never connect to an existing browser profile.
import assert from 'node:assert/strict';
import { spawn, execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { chromium } from 'playwright-core';

const exe = resolve(process.argv[2]);
const portable = process.argv.includes('--portable');
const id = portable ? 'com.alkatib.ctasportable' : 'com.alkatib.ctaspilot';
assert.ok(readFileSync(exe).includes(Buffer.from(id)), 'Build with the dedicated pilot test identifier');
const profile = mkdtempSync(join(tmpdir(),'df-webview-'));
const local = join(process.env.LOCALAPPDATA,id,'apps-v1');
const config = join(process.env.APPDATA,id);
const settings = join(config,'settings-store.json');
const marker = join(config,'synthetic-test-only');
if (existsSync(settings) || existsSync(local)) assert.ok(existsSync(marker),'Refusing existing non-test profile');
mkdirSync(config,{recursive:true});
writeFileSync(marker,'Dedicated synthetic integration profile');
const core=resolve('../../core');
if (!portable) execFileSync('python',['-X','utf8','-c',
  "from forge.apps import manage; import sys; root=sys.argv[1]\n"+
  "for item in manage(root,'list'): manage(root,'remove',item['manifest']['id'])\n"+
  "for path in sys.argv[2:]: manage(root,'install',manage(root,'inspect',path=path)['digest'],path)",
  local, ...['calculator','converter','ctas'].map(name=>resolve('../../apps/packages/'+name+'.dfapp'))
],{env:{...process.env,PYTHONPATH:core}});
const requests=[];
const server=createServer(async(req,res)=>{
  let body='';
  for await(const part of req)body+=part;
  if(!JSON.parse(body).messages[1].content.includes('SYNTHETIC ONLY')){res.writeHead(400);res.end();return}
  const messages=JSON.parse(body).messages;
  requests.push(messages);
  const content=messages.length>2?'Fixture answer '+requests.length:
    portable && requests.length===1 ? JSON.stringify({status:'needs_details',message:'Please clarify',clarificationQuestions:['What is missing?']}) :
    JSON.stringify({score:3,chiefComplaint:'Fixture',reasoning:'Synthetic test only'});
  res.end(JSON.stringify({choices:[{message:{content}}]}));
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const provider={id:'custom',name:'Fixture',verified:true,active:true,apiKey:'test-only',model:'fixture',
  baseUrl:'http://127.0.0.1:'+server.address().port};
writeFileSync(settings,JSON.stringify({'alkatib.settings.v1':JSON.stringify({onboarded:true,providers:[provider]})}));
const socket=createServer();
await new Promise(done=>socket.listen(0,"127.0.0.1",done));
const port=socket.address().port;
await new Promise(done=>socket.close(done));
const environment={...process.env,DOCFORGE_APPS:'1',DOCFORGE_APPS_FIXTURE:'1',FORGE_CORE:core,FORGE_PY:'python'};
if(portable){
  for(const key of ['DOCFORGE_APPS','DOCFORGE_APPS_FIXTURE','FORGE_CORE','FORGE_PY','PYTHONPATH','PYTHONHOME'])delete environment[key];
  environment.PATH=[process.env.SystemRoot,join(process.env.SystemRoot,'System32'),join(process.env.SystemRoot,'System32','WindowsPowerShell','v1.0')].join(';');
}
const proc=spawn(exe,[],{cwd:resolve(exe,'..'),env:{...environment,
  WEBVIEW2_USER_DATA_FOLDER:profile,WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:'--remote-debugging-port='+port+' --remote-debugging-address=127.0.0.1'}});
let browser;
async function waitFor(find,label){
  for(let n=0;n<120;n++){
    if(proc.exitCode!==null)throw Error('Host exited '+proc.exitCode);
    const r=await find();
    if(r)return r;
    await delay(150);
  }
  throw Error('Timeout waiting for '+label);
}
try{
  await waitFor(async()=>fetch("http://127.0.0.1:"+port+"/json/version").then(r=>r.ok).catch(()=>false),"test WebView2");
  browser=await chromium.connectOverCDP('http://127.0.0.1:'+port);
  const pages=()=>browser.contexts().flatMap(c=>c.pages());
  const main=await waitFor(()=>pages().find(p=>p.url().includes('tauri.localhost')),'host');
  main.setDefaultTimeout(12000);
  main.on('pageerror',e=>console.log('Shell error',e.message));
  await main.click('#tab-apps');
  await main.waitForSelector('#page-apps article');
  console.log('Native registry loaded');
  async function launch(name){
    await main.waitForFunction(()=>!document.querySelector('#page-apps [role=status]').textContent);
    const row=main.locator('#page-apps article').filter({hasText:name});
    await row.getByText('فتح',{exact:true}).click();
    const child=await waitFor(async()=>{
      const msg=await main.innerText('#page-apps [role=status]');
      if(msg && !msg.startsWith('جار'))throw Error(msg);
      return pages().find(p=>p.url().includes('dfapp.localhost'));
    },name).catch(e=>{console.log('Test views',pages().map(p=>p.url()));throw e});
    child.setDefaultTimeout(18000);
    await child.waitForSelector('main');
    return child;
  }
  async function closeApp(){
    execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',`
      Add-Type -AssemblyName UIAutomationClient
      $root = [Windows.Automation.AutomationElement]::RootElement
      $windows = $root.FindAll([Windows.Automation.TreeScope]::Children,[Windows.Automation.Condition]::TrueCondition)
      $app = @($windows | Where-Object { $_.Current.ProcessId -eq ${proc.pid} -and $_.Current.Name -like '*·*' })
      if($app.Count -ne 1) {throw 'Expected one add-in window'}
      $app[0].GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern).Close()
    `],{windowsHide:true});
    await waitFor(()=>main.evaluate(async()=> (await window.__TAURI__.window.getAllWindows()).length===1),"native close");
  }
  if(!portable){
  const calc=await launch('org.example.calculator');
  await calc.click('button');
  assert.equal(await calc.innerText('output'),'391');
  const denied=await calc.evaluate(async()=>{
    try {await docforge.files.readSelected();return false} catch(e){return String(e).includes('Denied')}
  });
  assert.ok(denied);
  console.log('Native calculator passed, ungranted SDK call denied');
  await closeApp();
  const converter=await launch('org.example.converter');
  await converter.fill('#inch','1');
  assert.equal(await converter.inputValue('#mm'),'25.4');
  await closeApp();
  console.log('Native converter passed');
  }
  const ctas=await launch('org.docforge.ctas');
  const scanned=await ctas.evaluate(async()=>{
    const canvas=document.createElement('canvas');
    canvas.width=850;canvas.height=240;
    const ctx=canvas.getContext('2d');
    ctx.fillStyle='white';ctx.fillRect(0,0,850,240);
    ctx.fillStyle='black';ctx.font='54px Arial';ctx.fillText('SYNTHETIC NOTE 123',40,120);
    return docforge.camera.recognize(canvas.toDataURL().split(',')[1]);
  });
  assert.match(scanned,/123/);
  console.log('Native SDK image OCR passed');
  await ctas.fill('#note','SYNTHETIC ONLY');
  assert.match(await ctas.innerText('#destination'),/Fixture/);
  await ctas.click('#run');
  if(portable){
    await ctas.getByText(/What is missing/).waitFor();
    assert.ok(await ctas.isHidden('#result'));
    await ctas.fill('#question','Additional synthetic detail');
    await ctas.press('#question','Enter');
  }
  await ctas.waitForSelector('#result:visible');
  if(portable){
    assert.match(requests[1][1].content,/Additional synthetic detail/);
    requests.shift();
    console.log('Portable clarification request and reassessment passed');
  }
  assert.equal(await main.locator('dialog.app-consent').count(),0);
  assert.equal(await ctas.innerText('#result h2'),'CTAS 3 · Fixture');
  for (const n of [2,3]) {
    await ctas.fill('#question','Follow up '+n);
    await ctas.press('#question','Enter');
    await ctas.getByText('Fixture answer '+n,{exact:true}).waitFor();
  }
  assert.equal(requests.length,3);
  assert.equal(requests[2].at(-3).content,'Follow up 2');
  assert.equal(requests[2].at(-2).content,'Fixture answer 2');
  assert.equal(requests[2].at(-1).content,'Follow up 3');
  await ctas.click('#reset');
  assert.equal(await ctas.inputValue('#note'),'');
  assert.equal(await ctas.locator('#messages div').count(),0);
  await ctas.fill('#note','SYNTHETIC ONLY new case');
  await ctas.click('#run');
  await ctas.waitForSelector('#result:visible');
  assert.equal(requests[3].length,2);
  assert.ok(!JSON.stringify(requests[3]).includes('Follow up'));
  await closeApp();
  const clean=await launch('org.docforge.ctas');
  assert.equal(await clean.inputValue('#note'),'');
  assert.equal(await clean.locator('#messages div').count(),0);
  await closeApp();
  console.log('Native CTAS passed direct scoring, two contextual replies, reset and reopen');
  const ctasRow=main.locator('#page-apps article').filter({hasText:'org.docforge.ctas'});
  await ctasRow.getByText('تعطيل',{exact:true}).click();
  await ctasRow.getByText('تفعيل',{exact:true}).click();
  await ctasRow.getByText('فتح',{exact:true}).waitFor();
  console.log('Native disable and enable passed');
} finally {
  await browser?.close();
  if(proc.exitCode===null)proc.kill();
  if(portable && existsSync(marker)){
    await delay(600);
    writeFileSync(settings,JSON.stringify({'alkatib.settings.v1':JSON.stringify({onboarded:false})}));
  }
  server.close();
}
