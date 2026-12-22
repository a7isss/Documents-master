import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = file => readFileSync('../../apps/examples/minutes/' + file, 'utf8');
const browser = await chromium.launch({channel:'msedge'});
try {
  const page = await browser.newPage({viewport:{width:1100,height:800}});
  page.on('dialog', dialog => dialog.accept());
  await page.addInitScript(() => {
    window.calls = [];
    window.__TAURI_INTERNALS__ = {invoke: async (_, {method,payload}) => {
      window.calls.push({method,payload});
      if (method === 'ai.provider') return {name:'المزوّد المحلي',model:'Qwen'};
      if (method === 'files.readSelected') return [{text:'PDF sample'}];
      if (method === 'ai.generate') return window.answer;
      return true;
    }};
  });
  await page.route('http://dfapp.localhost/**', route => {
    const file = new URL(route.request().url()).pathname.slice(1);
    if (!['index.html','style.css','app.js','sdk.js'].includes(file)) return route.abort();
    const body = file === 'sdk.js' ? readFileSync('../../apps/sdk.js','utf8') :
      source(file).replace('<head>','<head><script src="sdk.js"></script>');
    return route.fulfill({body,contentType:(file.endsWith('js')?'text/javascript':file.endsWith('html')?'text/html':'text/css')+';charset=utf-8'});
  });
  await page.goto('http://dfapp.localhost/index.html');
  await page.click('#example');
  assert.equal(await page.locator('tr').count(),3);
  if (process.argv[2]) await page.screenshot({path:process.argv[2],fullPage:true});
  await page.fill('#tasks input:first-child >> nth=0','مراجعة أولية');
  await page.click('#save');
  const calls = await page.evaluate(()=>window.calls);
  assert.deepEqual(calls.map(x=>x.method),['ai.provider','files.saveAs']);
  assert.equal(calls[1].payload.blocks.at(-1).rows[1][0],'مراجعة أولية');
  assert.ok(!JSON.stringify(calls).includes('اتفقنا'));
  await page.click('#pdf');
  await page.evaluate(()=>window.answer='invalid');
  await page.click('#extract');
  assert.equal(await page.locator('tr').count(),3);
  await page.evaluate(()=>window.answer=JSON.stringify({decisions:['<b>اتفاق</b>'],tasks:[['تجربة','ليلى','غدًا']]}));
  await page.click('#extract');
  await page.click('#extract');
  assert.equal(await page.locator('tr').count(),4);
  assert.equal(await page.locator('b').count(),0);
  assert.ok((await page.evaluate(()=>window.calls.at(-1).payload.input)).includes('PDF sample'));
  await page.setViewportSize({width:640,height:540});
  assert.ok(await page.evaluate(()=>document.body.scrollWidth <= innerWidth));
  await page.click('#reset');
  assert.equal(await page.inputValue('#notes'),'');
  assert.equal(await page.locator('tr').count(),0);
  console.log('Minutes editor, Word payload, PDF import, AI, reset and narrow layout passed');
} finally { await browser.close(); }
