// Minimal Chrome DevTools Protocol driver: evaluates a list of JS steps in the page and prints results.
const [,, port, url, stepsFile] = process.argv;
import fs from 'node:fs';
const steps = JSON.parse(fs.readFileSync(stepsFile, 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
let targets;
for (let i = 0; i < 50; i++) { try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); break; } catch { await sleep(200); } }
const page = targets.find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = ev => { const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push('console: ' + m.params.args.map(a => a.value).join(' ')); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({id: i, method, params})); });
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', {width: 1400, height: 1000, deviceScaleFactor: 1, mobile: false});
await send('Page.navigate', {url}); await sleep(1500);
for (const s of steps) {
  const r = await send('Runtime.evaluate', {expression: s.js, awaitPromise: true, returnByValue: true});
  await sleep(s.wait ?? 800);
  console.log(JSON.stringify({step: s.name, value: r.result?.result?.value ?? r.result?.exceptionDetails?.text}));
  if (s.shot) {  // optional: save a PNG of the page after this step (used by scripts/capturas.sh)
    const c = await send('Page.captureScreenshot', {format: 'png', captureBeyondViewport: !!s.full});
    fs.writeFileSync(s.shot, Buffer.from(c.result.data, 'base64'));
  }
}
console.log(JSON.stringify({errors}));
ws.close(); process.exit(0);
