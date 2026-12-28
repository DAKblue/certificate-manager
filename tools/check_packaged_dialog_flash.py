"""Record first visible frames of an isolated copy of the actual built EXE."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from check_dialog_flash import ScreenFrames, ROOT
from check_packaged_startup import descendants, windows, user
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from app.runtime import configure_runtime
from app.db import initialize_database
from app.services.account_service import create_account


def main():
    output=ROOT/'build'/('packaged-dialog-flash-'+time.strftime('%Y%m%d-%H%M%S'))
    output.mkdir(parents=True)
    source=ROOT/'dist'/'证件管家.exe'
    app=QApplication([]); app.setQuitOnLastWindowClosed(False)
    backdrop=QWidget(); backdrop.setStyleSheet('background:#171c24;')
    backdrop.setWindowTitle('证件管家 · 隔离首帧检查')
    backdrop.showMaximized(); backdrop.raise_(); backdrop.activateWindow(); QTest.qWait(500)
    geo=app.primaryScreen().geometry(); dpr=app.primaryScreen().devicePixelRatio()
    sw,sh=round(geo.width()*dpr),round(geo.height()*dpr)
    cw,ch=min(1400,sw),min(1500,sh)
    region=(round(geo.x()*dpr)+(sw-cw)//2,round(geo.y()*dpr)+(sh-ch)//2,cw,ch)
    get_rect=user.GetWindowRect
    get_rect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    report={'exe':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'cases':{}}
    try:
        for kind in ('setup','login'):
            folder=output/kind; folder.mkdir()
            exe=folder/'证件管家.exe'; shutil.copy2(source,exe)
            (folder/'ui-preferences.json').write_text('{"theme":"dark"}',encoding='utf-8')
            if kind=='login':
                paths=configure_runtime(folder); initialize_database(database_path=paths.database)
                create_account('flash-test','isolated-test-only')
            temp=folder/'component-temp'; temp.mkdir()
            env=dict(os.environ,TEMP=str(temp),TMP=str(temp),QT_QPA_PLATFORM='windows')
            capture=ScreenFrames(region); capture.start(); QTest.qWait(80)
            started=time.perf_counter()
            process=subprocess.Popen([str(exe)],cwd=folder,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
            owned=set(); found=[]
            try:
                deadline=time.monotonic()+30
                while time.monotonic()<deadline and process.poll() is None:
                    owned=descendants(process.pid); found=windows(owned)
                    if found: break
                    QTest.qWait(25)
                assert found, 'EXE did not create an owned visible dialog'
                expected='创建本机账户' if kind=='setup' else '登录证件管家'
                selected=[w for w in found if w[1]==expected]
                assert len(selected)==1, found
                hwnd=selected[0][0]
                QTest.qWait(850)
                rect=wintypes.RECT(); assert get_rect(hwnd,ctypes.byref(rect))
                capture.stop()
                metrics=capture.analyze(folder/'frames',(rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top),started)
                log=(folder/'logs'/'application.log').read_text(encoding='utf-8')
                assert 'Dialog first paint presented: class=LoginDialog theme=dark' in log
                assert 'Unhandled' not in log and 'External WM_DESTROY' not in log
                metrics['first_paint_log']=True
                report['cases'][kind]=metrics
            finally:
                if capture.process.is_alive(): capture.stop()
                for hwnd,_,_ in windows(descendants(process.pid)):
                    user.PostMessageW(hwnd,0x0010,0,0)
                process.wait(timeout=15)
            assert process.returncode==0
            report['cases'][kind]['exit_code']=process.returncode
            report['cases'][kind]['lock_removed']=not (folder/'证件管家.lock').exists()
            print(kind,report['cases'][kind],flush=True)
            backdrop.raise_(); backdrop.activateWindow(); QTest.qWait(150)
    finally:
        backdrop.close()
    report['white_flash_detected']=any(c['max_title_white']>.55 or c['max_client_white']>.15 for c in report['cases'].values())
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('REPORT',output/'report.json',flush=True)
    assert not report['white_flash_detected'], 'EXE first-frame white flash detected'


if __name__=='__main__':
    main()
