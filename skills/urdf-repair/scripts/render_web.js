// Render the corrected package in headless Chrome (WebGL) and save screenshots.
// usage: node render_web.js -c config.json
//
// Serves <output_dir> over a local HTTP server, loads assets/preview.html for a set of poses and
// views, waits for window.__ready (the page signals after building the scene) and captures PNGs
// into <output_dir>/evidence/.
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');
const { launch, goto, waitFor, shot, kill, sleep } = require('./cdp');

const args = process.argv.slice(2);
const cfgPath = args[args.indexOf('-c') + 1];
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const OUT = cfg.output_dir;
const EV = path.join(OUT, 'evidence');
const URDF = `./urdf/${cfg.robot}.urdf`;
const PREVIEW = path.join(__dirname, '..', 'assets', 'preview.html');

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.stl': 'application/octet-stream',
               '.urdf': 'application/xml', '.xml': 'application/xml', '.png': 'image/png' };

function serve(root, port) {
  return new Promise(resolve => {
    const server = http.createServer((req, res) => {
      const rel = decodeURIComponent(req.url.split('?')[0]);
      let file = rel === '/preview.html' ? PREVIEW : path.join(root, rel);
      if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) {
        res.writeHead(404); res.end('not found'); return;
      }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream' });
      fs.createReadStream(file).pipe(res);
    });
    server.listen(port, '127.0.0.1', () => resolve(server));
  });
}

(async () => {
  fs.mkdirSync(EV, { recursive: true });
  const port = 8100 + Math.floor(Math.random() * 300);
  const server = await serve(OUT, port);
  const session = await launch({ width: 1000, height: 1000 });
  const { cdp } = session;
  const report = { urdf: URDF, shots: [], errors: [] };
  const jobs = [['zero', 'iso'], ['zero', 'front'], ['zero', 'side'], ['flex', 'iso']];
  for (const [pose, view] of jobs) {
    const url = `http://127.0.0.1:${port}/preview.html?urdf=${encodeURIComponent(URDF)}&pose=${pose}&view=${view}`;
    await goto(cdp, url);
    try {
      await waitFor(cdp, 'window.__ready === true', 300000, `${pose}/${view}`);
    } catch (e) {
      const err = await cdp.evaluate('window.__error || "timeout"');
      report.errors.push(`${pose}/${view}: ${err}`);
      console.log('FAIL', pose, view, err);
      continue;
    }
    const info = await cdp.evaluate('window.__model');
    await sleep(400);
    const file = path.join(EV, `render_${pose}_${view}.png`);
    await shot(cdp, file);
    report.shots.push({ pose, view, file, info });
    console.log('OK', pose, view, JSON.stringify(info));
  }
  fs.writeFileSync(path.join(EV, 'render_report.json'), JSON.stringify(report, null, 2));
  kill(session);
  server.close();
  console.log('done, errors:', report.errors.length);
  if (report.errors.length) process.exit(1);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
