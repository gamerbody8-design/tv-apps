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
    launch('stremio://raw.githubusercontent.com/gamerbody8-design/tv-apps/verify/nova-mobile-1.17.0/fixtures/nova-mobile/manifest.json')
    time.sleep(14)
    adb('shell', 'input','swipe','540','1580','540','530','400')
    if not find('NOVA Mobile QA'):
        tap('manifest.json', seconds=12, exact=False)
        adb('shell', 'input','text','https://raw.githubusercontent.com/gamerbody8-design/tv-apps/verify/nova-mobile-1.17.0/fixtures/nova-mobile/manifest.json')
        adb('shell', 'input','keyevent','4')
        tap('تثبيت', seconds=16)
        time.sleep(14)
        adb('shell', 'input','swipe','540','1550','540','800','360')
    shot('phone-addons')
    print('Add-on screen:', [n.get('text') for n in ui() if n.get('text')], flush=True)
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
    tap('توقيت الترجمة')
    wait_for('تراجع عن المزامنة')
    shot('phone-timing')
    launch('sadeem://settings')
    adb('shell','wm','size','1800x1200')
    adb('shell','wm','density','200')
    wait_for('مزامنة الترجمة')
    tap('شكل الترجمة')
    wait_for('شكل الترجمة')
    shot('tablet-settings')
    launch('sadeem://sources/movie/tt300000002')
    wait_for('تصفية المصادر')
    shot('tablet-sources')
    tap('NOVA QA Embedded', exact=False)
    time.sleep(3)
    open_subtitle_drawer()
    shot('tablet-subtitles')
    tap('Auto Sync')
    wait_for('تمت المزامنة على امتداد الحلقة.', seconds=55)
    shot('tablet-autosync')
    print('PASS phone and tablet navigation, timing drawer, external reference and embedded Auto Sync')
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
