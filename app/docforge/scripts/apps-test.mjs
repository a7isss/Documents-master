import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {preview} from 'vite';
const packages=JSON.parse(execFileSync('python',['-X','utf8','-c',`
from pathlib import Path
from forge.apps import manage, pack
import tempfile,json
result={}
with tempfile.TemporaryDirectory() as folder:
    for name in ['ctas','calculator','converter']:
        path=Path('../../apps/packages')/(name+'.dfapp')
        assert path.read_bytes()==pack(Path('../../apps/examples')/name)
        info=manage(folder,'inspect',path=path)
        manage(folder,'install',info['digest'],path)
        result[name]=manage(folder,'open',info['manifest']['id'])
print(json.dumps(result))
`],{env:{...process.env,PYTHONPATH:'../../core'}}));
const sdk=readFileSync('../../apps/sdk.js','utf8');
import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';

const browser = await chromium.launch({channel:'msedge',args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(4000);
  let app;
  const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  await page.route('**/*', route=>{
    const url=new URL(route.request().url());
    assert.equal(url.hostname,'dfapp.localhost');
    const filename=url.pathname.slice(1);
    let body=filename==='sdk.js'?sdk:packages[app].assets[filename];
    if(filename==='index.html')body=body.replace('<head>','<head><script src="sdk.js"></script>');
    return route.fulfill({body,contentType:filename.endsWith('.js')?'text/javascript':filename.endsWith('.css')?'text/css':'text/html',
      headers:{'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; connect-src ipc: http://ipc.localhost; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}});
  });
  async function open(name){
    app=name;
    await page.goto('http://dfapp.localhost/index.html');
  }
  for(let i=0;i<20;i++){
    await open('calculator');
    await page.click('button');
    assert.equal(await page.innerText('output'),'391');
    await open('converter');
    await page.fill('#inch','1');
    assert.equal(await page.inputValue('#mm'),'25.4');
  }
  console.log('20 offline calculator and converter cycles passed');
  await page.addInitScript(()=>{
    window.calls=[];
    window.__TAURI_INTERNALS__={invoke:async (cmd,{method,payload})=>{
      if(cmd!=='app_request')throw Error('denied');
      if(method==='files.readSelected')return [{name:'one.pdf',text:'first'},{name:'two.pdf',text:'second'}];
      if(method==='camera'){
        if(!payload.image.startsWith('iVBOR'))throw Error('Missing photo');
        return 'image text';
      }
      if(method==='ai.provider')return {name:'Fixture',model:'test'};
      if(method!=='ai.generate')throw Error('denied');
      window.calls.push(payload);
      if(window.reply==='pending')return new Promise(resolve=>{window.finishReply=resolve});
      if(window.reply==='cancel')throw Error('Cancelled');
      return window.reply;
    }};
  });

  await open('ctas');
  assert.ok(await page.isDisabled('#run'));
  await page.fill('#note','Incomplete fixture');
  await page.evaluate(()=>window.reply=JSON.stringify({status:'needs_details',message:'Please clarify',clarificationQuestions:['First question?']}));
  await page.click('#run');
  await page.getByText(/First question/).waitFor();
  assert.ok(await page.isHidden('#result'));
  assert.ok(await page.isDisabled('#run'));
  await page.evaluate(()=>window.reply=JSON.stringify({score:null,clarificationQuestions:['Second question?']}));
  await page.fill('#question','First answer');
  await page.press('#question','Enter');
  await page.getByText('Second question?').waitFor();
  assert.ok(await page.isHidden('#result'));
  await page.evaluate(()=>window.reply=JSON.stringify({score:3,chiefComplaint:'Clarified',reasoning:'Test only'}));
  await page.fill('#question','Second answer');
  await page.click('#send');
  await page.getByText('CTAS 3 · Clarified',{exact:true}).waitFor();
  const clarified=await page.evaluate(()=>window.calls.at(-1).input);
  assert.match(clarified,/First answer[\s\S]*Second answer[\s\S]*Incomplete fixture/);
  await page.click('#clear');
  await page.evaluate(()=>window.calls=[]);
  console.log('Two rounds of unscored questions, answers, assessment, and reset passed');
  await page.fill('#note','Synthetic note');
  await page.click('#attach');
  await page.waitForSelector('#attachments textarea');
  assert.equal(await page.locator('#attachments textarea').count(),2);
  await page.click('#camera');
  await page.waitForFunction(()=>document.querySelector('video').videoWidth>0);
  await page.click('#snap');
  await page.waitForFunction(()=>document.querySelectorAll('#attachments textarea').length===3);
  for(let score=1;score<=5;score++){
    await page.evaluate(n=>window.reply=JSON.stringify({score:n,chiefComplaint:'fixture',reasoning:'test',clarificationQuestions:['Clarify?']}),score);
    await page.click('#run');
    await page.waitForSelector('#result:visible');
    assert.equal(await page.innerText('h2'),'CTAS '+score+' · fixture');
    await page.fill('#answer0','synthetic answer');
  }
  const calls=await page.evaluate(()=>window.calls);
  assert.equal(calls.length,5);
  assert.match(calls[0].input,/Synthetic note[\s\S]*first[\s\S]*second[\s\S]*image text/);
  assert.match(calls[1].input,/synthetic answer/);
  assert.match(await page.innerText('#destination'),/Fixture/);
  for(const [q,a] of [['Explain score','first response'],['What changed?','second response']]){
    await page.evaluate(text=>window.reply=text,a);
    await page.fill('#question',q);
    await page.press('#question','Enter');
    await page.getByText(a,{exact:true}).waitFor();
  }
  const thread=await page.evaluate(()=>window.calls.at(-1));
  assert.equal(thread.history.at(-2).content,'Explain score');
  assert.equal(thread.history.at(-1).content,'first response');
  assert.match(thread.history[0].content,/Synthetic note/);
  assert.equal(await page.locator('#messages .user').count(),2);
  await page.click('#reset');
  assert.equal(await page.innerText('#messages'),'');
  await page.fill('#note','Fresh case');
  await page.evaluate(()=>window.reply=JSON.stringify({score:3,chiefComplaint:'new',reasoning:'fixture'}));
  await page.click('#run');
  await page.waitForSelector('#discussion:visible');
  await page.evaluate(()=>window.reply='fresh reply');
  await page.fill('#question','Explain the new assessment');
  await page.click('#send');
  await page.getByText('fresh reply').waitFor();
  const fresh=await page.evaluate(()=>window.calls.at(-1));
  assert.equal(fresh.history.length,2);
  assert.doesNotMatch(JSON.stringify(fresh),/Synthetic note|first response|synthetic answer/);
  await page.evaluate(()=>window.reply='pending');
  await page.fill('#question','Delayed question');
  await page.click('#send');
  await page.waitForFunction(()=>!!window.finishReply);
  await page.click('#reset');
  await page.evaluate(()=>window.finishReply('Old answer'));
  await page.waitForSelector('#note:enabled');
  assert.equal(await page.innerText('#messages'),'');
  assert.ok(await page.isHidden('#discussion'));
  await page.fill('#note','Another synthetic case');
  console.log('CTAS in-window discussion, late reply discard and case isolation passed');
  for(const reply of ['cancel','invalid','{"score":9}','{"score":2}']){
    await page.evaluate(v=>window.reply=v,reply);
    await page.click('#run');
    assert.ok(await page.isHidden('#result'));
    assert.match(await page.innerText('#status'),/Cancelled|Incomplete/);
  }
  await page.click('#clear');
  assert.equal(await page.inputValue('#note'),'');
  assert.equal(await page.locator('#attachments textarea').count(),0);
  assert.ok(await page.isDisabled('#run'));
  console.log('CTAS synthetic multi-PDF, fake camera, levels 1-5, clarification, cancellation, invalid replies and reset passed');
  const server=await preview({preview:{host:'127.0.0.1',port:0}});
  try {
    const shell=await browser.newPage();
    shell.setDefaultTimeout(5000);
    shell.on('pageerror',e=>errors.push(String(e)));
    await shell.addInitScript(manifest=>{
      let rows=[];
      const callbacks=[];
      window.events={};
      window.answers=[];
      window.__TAURI_INTERNALS__={
        transformCallback:fn=>callbacks.push(fn)-1,
        invoke:async(cmd,args)=>{
          if(cmd==='plugin:event|listen'){window.events[args.event]=callbacks[args.handler];return args.handler}
          if(cmd==='apps_reply'){window.answers.push(args);return}
          if(cmd==='load_settings')return JSON.stringify({onboarded:true});
          if(cmd==='portable_status')return {portable:false};
          if(cmd==='default_output_folder')return 'output';
          if(cmd==='apps_manage'){
            if(args.action==='install')rows=[{manifest,enabled:true}];
            if(args.action==='disable')rows[0].enabled=false;
            if(args.action==='enable')rows[0].enabled=true;
            if(args.action==='remove')rows=[];
            return rows;
          }
        }
      };
    },packages.ctas.manifest);
    await shell.goto(server.resolvedUrls.local[0]);
    await shell.click('#tab-apps');
    for(const id of [1,2]){
      await shell.evaluate(id=>window.events['apps-review']({payload:{id,name:'CTAS',destination:'loopback',model:'fixture',input:'synthetic note',system:'rules'}}),id);
      assert.equal(await shell.locator('dialog > pre').innerText(),'synthetic note');
      await shell.locator('dialog button').nth(id-1).click();
      await shell.waitForFunction(n=>window.answers.length===n,id);
    }
    assert.deepEqual(await shell.evaluate(()=>window.answers),[{id:1,approved:false},{id:2,approved:true}]);
    await shell.click('#page-apps > button');
    await shell.waitForSelector('#page-apps article');
    assert.equal(await shell.innerText('#page-apps h2'),'CTAS Triage');
    await shell.getByText('تعطيل',{exact:true}).click();
    assert.equal(await shell.locator('#page-apps article button').count(),2);
    await shell.getByText('تفعيل',{exact:true}).click();
    shell.once('dialog',d=>d.accept());
    await shell.getByText('إزالة',{exact:true}).click();
    await shell.waitForSelector('#page-apps article',{state:'detached'});
    await shell.click('#tab-work');
    assert.ok(await shell.isVisible('#page-work'));
    await shell.close();
    console.log('Desktop shell with simulated IPC passed consent, install, disable, enable and removal');
  } finally {await server.close()}
  assert.deepEqual(errors,[]);
} finally { await browser.close() }
