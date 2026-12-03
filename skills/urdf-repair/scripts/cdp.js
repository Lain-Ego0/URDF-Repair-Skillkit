// Minimal Chrome DevTools Protocol driver (no external dependencies).
'use strict';
const { spawn } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

class Cdp {
  constructor(ws) { this.ws = ws; this.id = 0; this.pending = new Map(); this.events = []; }

  static async connect(wsUrl) {
    const ws = new WebSocket(wsUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = e => rej(new Error('ws error')); });
    const c = new Cdp(ws);
    ws.onmessage = ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && c.pending.has(msg.id)) {
        const { res, rej } = c.pending.get(msg.id);
        c.pending.delete(msg.id);
        msg.error ? rej(new Error(JSON.stringify(msg.error))) : res(msg.result);
      } else if (msg.method) {
        c.events.push(msg);
        if (c.onEvent) c.onEvent(msg);
      }
    };
    return c;
  }

  send(method, params) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params: params || {} }));
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      setTimeout(() => { if (this.pending.has(id)) { this.pending.delete(id); rej(new Error('timeout ' + method)); } }, 180000);
    });
  }

  async evaluate(expr, awaitPromise) {
    const r = await this.send('Runtime.evaluate', {
      expression: expr, returnByValue: true, awaitPromise: awaitPromise !== false,
      userGesture: true, allowUnsafeEvalBlockedByCSP: true,
    });
    if (r.exceptionDetails) throw new Error('JS exception: ' + JSON.stringify(r.exceptionDetails).slice(0, 800));
    return r.result ? r.result.value : undefined;
  }

  close() { try { this.ws.close(); } catch (e) {} }
}

async function launch({ port = 9333, width = 1100, height = 1100 } = {}) {
  const userDir = path.join(os.tmpdir(), 'dsh-chrome-' + Date.now());
  fs.mkdirSync(userDir, { recursive: true });
  const args = [
    '--headless=new',
    '--remote-debugging-port=' + port,
    '--user-data-dir=' + userDir,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--disable-background-networking', '--mute-audio',
    '--enable-unsafe-swiftshader',
    '--use-gl=angle', '--use-angle=swiftshader',
    '--hide-scrollbars',
    `--window-size=${width},${height}`,
    'about:blank',
  ];
  const proc = spawn(CHROME, args, { stdio: 'ignore', detached: false });
  let version = null;
  for (let i = 0; i < 120; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/version`);
      version = await r.json();
      break;
    } catch (e) { await sleep(250); }
  }
  if (!version) throw new Error('chrome did not start');
  let page = null;
  for (let i = 0; i < 60; i++) {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    page = list.find(t => t.type === 'page');
    if (page) break;
    await sleep(250);
  }
  if (!page) throw new Error('no page target');
  const cdp = await Cdp.connect(page.webSocketDebuggerUrl);
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Log.enable');
  await cdp.send('DOM.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width, height, deviceScaleFactor: 1, mobile: false,
  });
  return { cdp, proc, userDir, version, port };
}

async function goto(cdp, url, timeoutMs = 120000) {
  const done = new Promise(res => {
    const handler = msg => { if (msg.method === 'Page.loadEventFired') res('load'); };
    cdp.onEvent = handler;
    setTimeout(() => res('timeout'), timeoutMs);
  });
  await cdp.send('Page.navigate', { url });
  return done;
}

async function waitFor(cdp, expr, timeoutMs = 240000, label = expr) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const v = await cdp.evaluate(`(() => { try { return (${expr}); } catch (e) { return 'FALSE'; } })()`, false);
    if (v && v !== 'FALSE') return v;
    await sleep(400);
  }
  throw new Error('waitFor timeout: ' + label);
}

async function shot(cdp, file, clip) {
  const params = { format: 'png', captureBeyondViewport: false };
  if (clip) params.clip = Object.assign({ scale: 1 }, clip);
  const r = await cdp.send('Page.captureScreenshot', params);
  fs.writeFileSync(file, Buffer.from(r.data, 'base64'));
  return file;
}

function kill(session) {
  try { session.cdp.close(); } catch (e) {}
  try { session.proc.kill(); } catch (e) {}
}

module.exports = { Cdp, launch, goto, waitFor, shot, kill, sleep, CHROME };
