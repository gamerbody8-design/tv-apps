from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from zipfile import ZipFile
import os
from threading import Thread
import json
import re
import subprocess
import time

fixture = Path('fixtures/nova-mobile/external.mp4').read_bytes()
requests = []
package = 'app.sadeem.tv'

def adb(*args):
    return subprocess.check_output(['adb', *args], timeout=20).decode(errors='replace')

class Source(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/stream.mp4':
            self.send_error(404)
            return
        requests.append(self.headers.get('Range'))
        if len(requests) <= 5:
            self.send_error(425)
            return
        match = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
        start = int(match[1]) if match else 0
        end = min(int(match[2]), len(fixture) - 1) if match and match[2] else len(fixture) - 1
        if start > end:
            self.send_error(416)
            return
        self.send_response(206 if match else 200)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(end - start + 1))
        if match:
            self.send_header('Content-Range', f'bytes {start}-{end}/{len(fixture)}')
        self.end_headers()
        try:
            self.wfile.write(fixture[start:end + 1])
        except (BrokenPipeError, ConnectionResetError):
            pass

server = ThreadingHTTPServer(('0.0.0.0', 8712), Source)
Thread(target=server.serve_forever, daemon=True).start()
try:
    abis = adb('shell', 'getprop', 'ro.product.cpu.abilist').strip().split(',')
    candidate = 'candidate.apk'
    if not any(abi in abis for abi in ('arm64-v8a', 'armeabi-v7a')):
        # The test emulates an x86 TV. Keep the application code and resources
        # intact and let Android use its AVC decoder instead of the ARM add-ons.
        with ZipFile(candidate) as original, ZipFile('emulator-unsigned.apk', 'w') as stripped:
            for entry in original.infolist():
                if not entry.filename.startswith(('lib/', 'META-INF/')):
                    stripped.writestr(entry, original.read(entry))
        build_tools = sorted(Path(os.environ['ANDROID_HOME'], 'build-tools').glob('*/apksigner'))[-1]
        subprocess.run(['keytool', '-genkeypair', '-keystore', 'qa.jks', '-storepass', 'android',
                        '-alias', 'qa', '-keypass', 'android', '-dname', 'CN=QA', '-keyalg', 'RSA'], check=True)
        subprocess.run([str(build_tools), 'sign', '--ks', 'qa.jks', '--ks-pass', 'pass:android',
                        '--out', 'emulator.apk', 'emulator-unsigned.apk'], check=True)
        candidate = 'emulator.apk'
    adb('install', '-r', candidate)
    adb('root')
    adb('wait-for-device')
    uid = adb('shell', 'stat', '-c', '%u', f'/data/user/0/{package}').strip()
    root = f'/data/user/0/{package}/files'
    target = f'{root}/play-session-qa.json'
    Path('/tmp/tv-reconnect.json').write_text(json.dumps({
        'url': 'http://10.0.2.2:8712/stream.mp4',
        'title': 'NOVA Reconnect QA', 'start': 37, 'mime': 'video/mp4',
        'ctx': {'videoId': 'tv-reconnect-qa'},
    }))
    adb('push', '/tmp/tv-reconnect.json', '/data/local/tmp/tv-reconnect.json')
    adb('shell', 'mkdir', '-p', root)
    adb('shell', 'cp', '/data/local/tmp/tv-reconnect.json', target)
    adb('shell', 'chown', f'{uid}:{uid}', root, target)
    adb('shell', 'restorecon', '-R', root)
    print(adb('shell', 'am', 'start', '-n', f'{package}/.PlayerActivity', '--es', 'file', target), flush=True)
    limit = time.monotonic() + 100
    while len(requests) < 6 and time.monotonic() < limit:
        time.sleep(1)
    assert len(requests) >= 6, f'No recovery beyond the first five transient responses: {len(requests)}'
    time.sleep(8)
    adb('shell', 'input', 'keyevent', '4')
    time.sleep(2)
    stats = json.loads(adb('shell', 'cat', f'/sdcard/Android/data/{package}/files/last-session.json'))
    assert stats['endedPositionSec'] > 38 and stats['renderedTotal'] > 0, stats
    assert stats['endedReason'] == 'user', stats
    print(f"PASS playback at 37s resumed after five HTTP 425 failures, reached {stats['endedPositionSec']:.2f}s", flush=True)
finally:
    print('HTTP media requests:', requests, flush=True)
    server.shutdown()
