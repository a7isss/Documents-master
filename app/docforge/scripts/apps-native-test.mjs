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
const id = 'com.alkatib.appspilotverify';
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
execFileSync('python',['-X','utf8','-c',
  "from forge.apps import manage; import sys; root=sys.argv[1]\n"+
  "for item in manage(root,'list'): manage(root,'remove',item['manifest']['id'])\n"+
  "for path in sys.argv[2:]: manage(root,'install',manage(root,'inspect',path=path)['digest'],path)",
  local, ...['calculator','converter','ctas'].map(name=>resolve('../../apps/packages/'+name+'.dfapp'))
],{env:{...process.env,PYTHONPATH:core}});
let calls=0;
const server=createServer(async(req,res)=>{
  let body='';
  for await(const part of req)body+=part;
  if(!JSON.parse(body).messages[1].content.includes('SYNTHETIC ONLY')){res.writeHead(400);res.end();return}
  calls++;
  const content=JSON.stringify({score:3,chiefComplaint:'Fixture',reasoning:'Synthetic test only'});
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
const proc=spawn(exe,[],{env:{...process.env,DOCFORGE_APPS:'1',FORGE_CORE:core,FORGE_PY:'python',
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
    child.setDefaultTimeout(9000);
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
  for(const index of [0,1]){
    await ctas.click('#run');
    await main.waitForSelector('dialog.app-consent').catch(async e=>{console.log('Triage status',await ctas.innerText('#status'));throw e});
    assert.match(await main.innerText('dialog > pre'),/SYNTHETIC ONLY/);
    await main.locator('dialog button').nth(index).click();
    await ctas.waitForSelector('#run:enabled');
    assert.equal(calls,index);
  }
  assert.equal(await ctas.innerText('h2'),'CTAS 3 · Fixture');
  await ctas.click('#clear');
  assert.equal(await ctas.inputValue('#note'),'');
  await closeApp();
  console.log('Native CTAS passed denial, approval, loopback response and reset');
  const ctasRow=main.locator('#page-apps article').filter({hasText:'org.docforge.ctas'});
  await ctasRow.getByText('تعطيل',{exact:true}).click();
  await ctasRow.getByText('تفعيل',{exact:true}).click();
  await ctasRow.getByText('فتح',{exact:true}).waitFor();
  console.log('Native disable and enable passed');
} finally {
  await browser?.close();
  if(proc.exitCode===null)proc.kill();
  server.close();
}
