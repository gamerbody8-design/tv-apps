import assert from 'node:assert/strict';
import { spawn, execFileSync } from 'node:child_process';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import { createServer } from 'node:http';
import path from 'node:path';
import { chromium } from 'playwright-core';

const root = path.resolve('unpacked/NOVA');
const profile = path.resolve('smoke-profile');
await mkdir(profile, { recursive: true });
const fixture = path.join(profile, 'chapter-fixture.mkv');
const metadata = path.join(profile, 'chapters.txt');
await writeFile(metadata, ';FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=20000\ntitle=Previously on NOVA\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=20000\nEND=38000\ntitle=Opening Song\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=38000\nEND=54000\ntitle=Act One\n');
execFileSync(path.join(root, 'resources/bin/ffmpeg.exe'), [
  '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=yellow:s=320x180:r=24',
  '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000', '-i', metadata,
  '-map', '0:v', '-map', '1:a', '-map_chapters', '2', '-c:v', 'libx264',
  '-preset', 'ultrafast', '-c:a', 'ac3', '-t', '54', fixture,
]);
const bytes = (await readFile(fixture)).length;
const media = createServer((request, response) => {
  const range = request.headers.range?.match(/^bytes=(\d+)-(\d*)$/);
  const start = range ? Number(range[1]) : 0;
  const end = range?.[2] ? Math.min(Number(range[2]), bytes - 1) : bytes - 1;
  response.writeHead(range ? 206 : 200, {
    'Content-Type': 'video/x-matroska', 'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1,
    ...(range ? { 'Content-Range': `bytes ${start}-${end}/${bytes}` } : {}),
  });
  if (request.method === 'HEAD') response.end();
  else createReadStream(fixture, { start, end }).pipe(response);
});
await new Promise(resolve => media.listen(0, '127.0.0.1', resolve));
await writeFile(path.join(profile, 'autoplay.txt'), 'http://127.0.0.1:' + media.address().port + '/chapter-fixture.mkv');
const processApp = spawn(path.join(root, 'NOVA.exe'), ['--remote-debugging-port=19283'], {
  env: { ...process.env, NOVA_TEST_PROFILE: profile, NOVA_TEST_PORT: '17584' }, stdio: 'ignore',
});
let browser;
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
try {
  for (let retry = 0; retry < 50 && !browser; retry++) {
    try { browser = await chromium.connectOverCDP('http://127.0.0.1:19283', { timeout: 800 }); }
    catch { await wait(300); }
  }
  assert(browser, 'NOVA Electron startup');
  const context = browser.contexts()[0];
  let page;
  for (let retry = 0; retry < 75 && !page; retry++) {
    page = context.pages().find(candidate => candidate.url().startsWith('http://127.0.0.1:17584'));
    if (!page) await wait(200);
  }
  assert(page, 'NOVA renderer startup');
  await page.locator('[data-testid=player-ui][data-status=playing]').waitFor({ timeout: 33000 });
  assert.equal(await page.locator('video').count(), 0);
  assert.equal(await page.evaluate(() => window.novaDesktop.playerGet('__novaVideoSurface')), true);
  await page.waitForFunction(async () => {
    const tracks = await window.novaDesktop.playerGet('track-list');
    return Array.isArray(tracks) && tracks.some(track => track.type === 'audio' && track.codec === 'ac3');
  }, null, { timeout: 12000 });
  await page.getByTestId('skip-recap').click({ timeout: 8000 });
  await page.getByTestId('skip-intro').click({ timeout: 10000 });
  await page.waitForFunction(async () => (await window.novaDesktop.playerGet('time-pos')) >= 37.9);
  await page.getByTestId('play-toggle').click();
  await page.locator('.pausescreen.is-on').waitFor();
  console.log('PASS Windows native window, Dolby Digital, recap skip, opening skip and paused overlay');
} finally {
  console.log((await readFile(path.join(profile, 'nova-desktop.log'), 'utf8').catch(() => '')).slice(-12000));
  await browser?.close().catch(() => {});
  if (processApp.pid) {
    try { execFileSync('taskkill', ['/PID', String(processApp.pid), '/T', '/F'], { stdio: 'ignore' }); } catch {}
  }
  media.closeAllConnections();
  media.close();
}
