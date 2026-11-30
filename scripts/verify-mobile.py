import hashlib
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = 'app.sadeem.mobile'
ACTIVITY = PACKAGE + '/.MainActivity'
LOGDIR = Path('nova-ui')
LOGDIR.mkdir(exist_ok=True)

def adb(*args):
    return subprocess.check_output(['adb', *args], timeout=18).decode(errors='replace')

def launch(url):
    adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', url, '-n', ACTIVITY)
    time.sleep(.7)

def ui():
    adb('shell', 'uiautomator', 'dump', '/sdcard/nova.xml')
    xml = adb('shell', 'cat', '/sdcard/nova.xml').strip()
    (LOGDIR / 'last.xml').write_text(xml)
    return ET.fromstring(xml).iter('node')

def find(text, *, exact=False):
    try:
        for node in ui():
            labels = [node.get('text', ''), node.get('content-desc', '')]
            if any(text == label if exact else text in label for label in labels):
                bounds = list(map(int,re.findall(r'-?\d+', node.get('bounds',''))))
                if len(bounds) == 4 and bounds[2] > bounds[0] and bounds[3] > bounds[1]:
                    return bounds
    except (ET.ParseError, subprocess.SubprocessError):
        pass

def wait_for(text, seconds=35, exact=True):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        bounds = find(text, exact=exact)
        if bounds:
            return bounds
        time.sleep(.4)
    raise AssertionError('Missing visible text: ' + text)

def tap(text, seconds=35, exact=True):
    l,t,r,b = wait_for(text, seconds, exact)
    adb('shell','input','tap', str((l+r)//2), str((t+b)//2))
    time.sleep(.4)

def shot(name):
    with (LOGDIR / (name+'.png')).open('wb') as handle:
        subprocess.run(['adb', 'exec-out', 'screencap', '-p'], stdout=handle, check=True, timeout=10)

def open_subtitle_drawer():
    # Keep controls visible while the Android accessibility service builds its tree.
    adb('shell', 'input', 'keyevent', '127')
    time.sleep(1)
    print('Before subtitle tap:', [n.get('text') for n in ui() if n.get('text')], flush=True)
    res = adb('shell','wm','size').splitlines()[-1]
    width,height = map(int,re.findall(r'\d+', res))
    for _ in range(9):
        coords = find('الترجمة', exact=True)
        if coords:
            l,t,r,b = coords
            adb('shell','input','tap', str((l+r)//2), str((t+b)//2))
            time.sleep(1)
            print('After subtitle tap:', [n.get('text') for n in ui() if n.get('text')], flush=True)
            break
        adb('shell','input','tap', str(width // 2), str(height // 2))
        time.sleep(.7)
    else:
        raise AssertionError('The player did not show its subtitle control.')
    wait_for('Auto Sync', seconds=26)
    wait_for('تحديث', seconds=12)

try:
    adb('install','-r','candidate.apk')
    adb('shell', 'wm', 'size', '1080x1920')
    adb('shell', 'wm', 'density', '420')
    launch('sadeem://settings')
    wait_for('شكل الترجمة')
    tap('ضبط الترجمة')
    wait_for('خط عريض')
    assert not find('مزامنة تلقائية عند اختيار الترجمة', exact=True)
    shot('phone-settings-tuning')
    tap('مزامنة الترجمة')
    wait_for('توسيع البحث في Auto Sync')
    shot('phone-settings-sync')
    adb('shell','wm','size','1800x1200')
    adb('shell','wm','density','200')
    wait_for('مزامنة الترجمة')
    tap('شكل الترجمة')
    shot('tablet-settings')
    adb('shell', 'wm', 'size', '1080x1920')
    adb('shell', 'wm', 'density', '420')
    # Seed only this disposable emulator's fixture source. Installation through
    # the add-on UI was exercised in an earlier run and is unrelated to playback.
    adb('shell', 'am', 'force-stop', PACKAGE)
    adb('root')
    adb('wait-for-device')
    appdata = f'/data/user/0/{PACKAGE}'
    uid = adb('shell', 'stat', '-c', '%u', appdata).strip()
    manifest = json.loads(Path('fixtures/nova-mobile/manifest.json').read_text())
    base = 'https://raw.githubusercontent.com/gamerbody8-design/tv-apps/verify/nova-mobile-1.17.0/fixtures/nova-mobile'
    Path('/tmp/nova-test-addons.json').write_text(json.dumps({'addons': [{'transportUrl': base, 'manifest': manifest, 'enabled': True}]}))
    adb('push','/tmp/nova-test-addons.json','/data/local/tmp/nova-test-addons.json')
    adb('shell', 'cp', '/data/local/tmp/nova-test-addons.json', appdata + '/files/addons.json')
    adb('shell', 'chown', f'{uid}:{uid}', appdata + '/files/addons.json')
    adb('shell', 'chmod', '600', appdata + '/files/addons.json')
    adb('shell', 'restorecon', appdata + '/files/addons.json')
    launch('sadeem://sources/movie/tt300000001')
    tap('NOVA QA External', exact=False)
    time.sleep(3)
    open_subtitle_drawer()
    shot('phone-subtitles')
    tap('مزامنة على ترجمة أخرى')
    if not find('الإنجليزية · NOVA Mobile QA', exact=False):
        if find('١. اختر الترجمة المطلوب ضبطها.', exact=True):
            tap('العربية · NOVA Mobile QA', exact=False)
    tap('الإنجليزية · NOVA Mobile QA', exact=False)
    wait_for('تمت المزامنة على امتداد الحلقة.', seconds=55)
    shot('phone-reference-success')
    adb('shell','input','keyevent','4')
    wait_for('Auto Sync')
    adb('shell','input','keyevent','4')
    tap('تنزيل هذا العمل')
    launch('sadeem://library')
    tap('التنزيلات', exact=False)
    wait_for('NOVA QA External', exact=False)
    wait_for('اكتمل', seconds=92, exact=False)
    shot('synced-download')
    disk_json = json.loads(adb('shell','cat', appdata + '/files/downloads.json'))
    rows = disk_json if isinstance(disk_json, list) else disk_json.get('items', disk_json.get('entries', []))
    if not rows:
        raise AssertionError('Local download record missing: ' + str(disk_json)[:1200])
    entry = next(row for row in rows if row['id'] == 'tt300000001')
    assert entry.get('via','local') == 'local' and entry['state'] == 'done'
    assert entry['subsState'] == 'done' and entry['subFile']
    path = entry['filePath']
    sidecar = path.rsplit('/', 1)[0] + '/' + entry['subFile']
    quoted = lambda value: "'" + value.replace("'", "'\\''") + "'"
    assert int(adb('shell', 'wc', '-c', '<' + quoted(path)).strip()) > 1_000_000
    lines = adb('shell', 'cat', quoted(sidecar))
    reference = Path('fixtures/nova-mobile/reference.srt').read_text()
    timestamp = re.compile(r'(\d\d:\d\d:\d\d,\d{3}) -->')
    def millis(t):
        h,m,s,ms = map(int,re.split('[:,]',t))
        return ((h*60+m)*60+s)*1000+ms
    measured = [millis(t) for t in timestamp.findall(lines)]
    expected = [millis(t) for t in timestamp.findall(reference)]
    assert len(measured) == len(expected) and max(abs(measured[i]-expected[i]) for i in (8, 118)) < 150
    adb('shell','svc','wifi','disable')
    adb('shell','svc','data','disable')
    tap('تشغيل', exact=False)
    open_subtitle_drawer()
    wait_for('العربية · 1')
    adb('shell','input','keyevent','4')
    adb('shell','input','keyevent','126')
    wait_for('هذا نص الاختبار', seconds=34, exact=False)
    adb('shell','input','keyevent','4')
    wait_for('NOVA QA External', exact=False)
    print('PASS actual offline video, retimed sidecar on disk, subtitle list and return to downloads', flush=True)
    adb('shell','svc','wifi','enable')
    adb('shell','svc','data','enable')
    adb('shell','wm','size','1800x1200')
    adb('shell','wm','density','200')
    assert wait_for('الرئيسية')[2] < 230, 'Sidebar is not on the physical left'
    launch('sadeem://sources/movie/tt300000002')
    tap('NOVA QA Embedded', exact=False)
    time.sleep(3)
    adb('shell','input','keyevent','127')
    assert wait_for('توقيت الترجمة')[0] < wait_for('الترجمة')[0] < wait_for('الصوت')[0]
    shot('tablet-playback-controls')
    open_subtitle_drawer()
    wait_for('الإنجليزية · 2')
    shot('tablet-subtitle-layout')
    adb('shell','input','keyevent','4')
    tap('الصوت')
    wait_for('AAC', exact=False)
    adb('shell','input','keyevent','4')
    tap('تنزيل هذا العمل')
    launch('sadeem://library')
    wait_for('التنزيلات (2)')
    stop = time.monotonic() + 90
    embedded = None
    while time.monotonic() < stop:
        rows = json.loads(adb('shell','cat',appdata+'/files/downloads.json'))['items']
        embedded = next((row for row in rows if row['id'] == 'tt300000002' and row['state'] == 'done'), None)
        if embedded:
            break
        time.sleep(2)
    assert embedded, 'The Matroska movie did not finish downloading'
    actual = adb('shell','sha256sum',quoted(embedded['filePath'])).split()[0]
    assert actual == hashlib.sha256(Path('fixtures/nova-mobile/embedded.mkv').read_bytes()).hexdigest()
    print('PASS the original MKV including embedded subtitles was saved byte for byte')
except Exception:
    shot('failure')
    print('App process:', adb('shell','pidof',PACKAGE).strip() if subprocess.call(['adb','shell','pidof',PACKAGE], stdout=subprocess.DEVNULL) == 0 else 'missing', flush=True)
    print('Crash log:', adb('logcat','-b','crash','-d','-t','160'), flush=True)
    print('Visible app:', [m for m in adb('shell','dumpsys','activity','activities').splitlines() if 'ResumedActivity' in m], flush=True)
    try:
        print('Last visible labels:', [n.get('text') or n.get('content-desc') for n in ui() if n.get('text') or n.get('content-desc')], flush=True)
    except Exception:
        pass
    raise
finally:
    (LOGDIR/'logcat.txt').write_text(adb('logcat', '-d', '-t', '2000'))
