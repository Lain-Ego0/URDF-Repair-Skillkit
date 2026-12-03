// Load the corrected package into the third-party viewer viewer.robotsfan.com and screenshot it.
// usage: node check_web_viewer.js -c config.json
//
// The package is flattened into a temporary directory (mesh paths rewritten to bare file names)
// because a drag-and-drop upload cannot carry directory structure. The files are then dropped on
// the page with a *trusted* CDP drag event (Input.dispatchDragEvent) - a synthetic DragEvent from
// page JS is ignored by the viewer. Evidence: evidence/viewer_robotsfan.png / .json
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { launch, goto, shot, kill, sleep } = require('./cdp');

const args = process.argv.slice(2);
const cfg = JSON.parse(fs.readFileSync(args[args.indexOf('-c') + 1], 'utf8'));
const OUT = cfg.output_dir;
const EV = path.join(OUT, 'evidence');
const URDF = path.join(OUT, 'urdf', `${cfg.robot}.urdf`);
const flat = fs.mkdtempSync(path.join(os.tmpdir(), 'urdf-flat-'));

// flatten: urdf next to the meshes, mesh references reduced to bare names
fs.mkdirSync(flat, { recursive: true });
fs.writeFileSync(path.join(flat, `${cfg.robot}.urdf`),
  fs.readFileSync(URDF, 'utf8').replace(/\.\.\/meshes\//g, ''));
const meshDir = path.join(OUT, 'meshes');
for (const f of fs.readdirSync(meshDir)) {
  if (f.toLowerCase().endsWith('.stl')) fs.copyFileSync(path.join(meshDir, f), path.join(flat, f));
}
const files = fs.readdirSync(flat).map(f => path.join(flat, f));

(async () => {
  fs.mkdirSync(EV, { recursive: true });
  const report = { url: 'https://viewer.robotsfan.com/', files: files.length, notes: [], console: [], ok: false };
  const session = await launch({ width: 1400, height: 1000 });
  const { cdp } = session;
  cdp.onEvent = msg => {
    if (msg.method === 'Runtime.consoleAPICalled') {
      const s = (msg.params.args || []).map(a => a.value || a.description || '').join(' ');
      if (s) report.console.push(s.slice(0, 300));
    } else if (msg.method === 'Log.entryAdded' && msg.params.entry.level !== 'verbose') {
      report.console.push(String(msg.params.entry.text).slice(0, 300));
    }
  };
  await goto(cdp, 'https://viewer.robotsfan.com/');
  await sleep(2500);
  const geom = await cdp.evaluate('({x: Math.round(innerWidth/2), y: Math.round(innerHeight/2)})');
  const data = { items: [], files, dragOperationsMask: 1 };
  for (const type of ['dragEnter', 'dragOver', 'drop']) {
    await cdp.send('Input.dispatchDragEvent', { type, x: geom.x, y: geom.y, data });
    await sleep(500);
  }
  let loaded = false;
  for (let i = 0; i < 40 && !loaded; i++) {
    await sleep(3000);
    const txt = await cdp.evaluate('document.body.innerText || ""');
    loaded = !/未加载模型|no model|未加载/.test(txt);
    if (i % 5 === 0) console.log('tick', i, 'loaded=' + loaded);
  }
  await sleep(5000);
  await shot(cdp, path.join(EV, 'viewer_robotsfan.png'));
  report.text = (await cdp.evaluate('document.body.innerText || ""')).replace(/\s+/g, ' ').slice(0, 1500);
  report.ok = loaded;
  fs.writeFileSync(path.join(EV, 'viewer_robotsfan.json'), JSON.stringify(report, null, 2));
  kill(session);
  fs.rmSync(flat, { recursive: true, force: true });
  console.log('loaded =', loaded);
  console.log(report.text.slice(0, 500));
  process.exit(loaded ? 0 : 1);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
