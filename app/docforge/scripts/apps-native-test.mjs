// Only for a dedicated verification build. Never connect to an existing browser profile.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { chromium } from 'playwright-core';

const exe = resolve(process.argv[2]);
const id = 'com.alkatib.minutestest';
assert.ok(readFileSync(exe).includes(Buffer.from(id)), 'Build with the dedicated minutes test identifier');
const profile = mkdtempSync(join(tmpdir(),'df-webview-'));
const local = join(process.env.LOCALAPPDATA,id,'apps-v1');
const config = join(process.env.APPDATA,id);
const settings = join(config,'settings-store.json');
const marker = join(config,'synthetic-test-only');
if (existsSync(settings) || existsSync(local)) assert.ok(existsSync(marker),'Refusing existing non-test profile');
mkdirSync(config,{recursive:true});
writeFileSync(marker,'Dedicated synthetic integration profile');
const requests=[];
const server=createServer(async(req,res)=>{
  let body='';
  for await(const part of req)body+=part;
  if(!JSON.parse(body).messages[1].content.includes('SYNTHETIC ONLY')){res.writeHead(400);res.end();return}
  const messages=JSON.parse(body).messages;
  requests.push(messages);
  const content=JSON.stringify({decisions:['Approved'],tasks:[['Review','Sam','Monday']]});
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
const environment={...process.env};
for(const key of ['FORGE_CORE','FORGE_PY','PYTHONPATH','PYTHONHOME'])delete environment[key];
{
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
  assert.equal(await main.locator('#page-apps article').count(), 1);
  const child=await launch('org.alkatib.minutes');
  await child.click('#example');
  assert.equal(await child.locator('tr').count(),3);
  assert.equal(requests.length,0);
  await child.fill('#notes','SYNTHETIC ONLY');
  await child.click('#extract');
  await child.waitForSelector('text=Approved');
  assert.equal(requests.length,1);
  assert.equal(requests[0][1].content,'SYNTHETIC ONLY');
  assert.equal(await child.locator('tr').count(),4);
  assert.ok(!readFileSync(settings,'utf8').includes('test-only'));
  console.log('PASS native app, bundled Python, provider migration and meeting suggestions');
} finally {
  await browser?.close();
  if(proc.exitCode===null)proc.kill();
  if(existsSync(marker)){
    await delay(600);
    writeFileSync(settings,JSON.stringify({'alkatib.settings.v1':JSON.stringify({onboarded:false})}));
  }
  server.close();
}
