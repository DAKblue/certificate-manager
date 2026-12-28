"""Capture real Windows compositor pixels around dialog creation, with isolated data.

No QWidget.grab()/offscreen rendering is used for temporal measurements. Screen
captures are restricted to the test window region. Does not resize user windows.
"""
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
import logging
import multiprocessing
import os
import pickle
from pathlib import Path
import statistics
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'windows'
parser = argparse.ArgumentParser()
parser.add_argument('--baseline', action='store_true')
args = parser.parse_args()
if args.baseline:
    import desktop_ui
    desktop_ui.__path__.insert(0, str(ROOT / 'build/before-dialog-theme-fix-20261009-181013'))

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel
from app.runtime import configure_runtime
from app.db import initialize_database
from app.services import category_service, certificate_service
from desktop_ui.theme import ThemeManager
from desktop_ui.fonts import load_application_font
from desktop_ui.window import MainWindow
from desktop_ui.dialogs import CertificateDialog, CertificateDetailsDialog, LoginDialog
from desktop_ui.widgets import NativeDialog


class BitmapInfo(C.Structure):
    _fields_ = [('size', W.DWORD), ('width', W.LONG), ('height', W.LONG),
                ('planes', W.WORD), ('bits', W.WORD), ('compression', W.DWORD),
                ('image_size', W.DWORD), ('x', W.LONG), ('y', W.LONG),
                ('used', W.DWORD), ('important', W.DWORD)]


class ScreenFrames:
    """Independent GDI sampling thread; capture wall-clock timestamps per frame."""
    width, height = 660, 480

    def __init__(self, rect):
        self.rect = rect
        self.frames = []
        self.ready = threading.Event()
        self.stop_event = threading.Event()
        self.error = None

    def start(self):
        context = multiprocessing.get_context('spawn')
        self.ready = context.Event()
        self.stop_event = context.Event()
        self.recording_file = ROOT/'build'/f'flash-capture-{os.getpid()}.pickle'
        self.process = context.Process(target=capture_worker, args=(self.rect,self.ready,self.stop_event,self.recording_file))
        self.process.start()
        if not self.ready.wait(10):
            raise RuntimeError('Capture did not start')
        if self.error:
            raise RuntimeError(self.error)

    def stop(self):
        self.stop_event.set()
        self.process.join(10)
        if self.process.is_alive():
            raise RuntimeError('Capture worker did not stop')
        with self.recording_file.open('rb') as stream:
            self.frames,self.error = pickle.load(stream)
        self.recording_file.unlink()
        if self.error:
            raise RuntimeError(self.error)

    def capture(self):
        user, gdi = C.windll.user32, C.windll.gdi32
        user.GetDC.argtypes = [W.HWND]; user.GetDC.restype = W.HDC
        user.ReleaseDC.argtypes = [W.HWND, W.HDC]
        gdi.CreateCompatibleDC.argtypes = [W.HDC]; gdi.CreateCompatibleDC.restype = W.HDC
        gdi.CreateDIBSection.argtypes = [W.HDC, C.c_void_p, W.UINT, C.POINTER(C.c_void_p), W.HANDLE, W.DWORD]
        gdi.CreateDIBSection.restype = W.HBITMAP
        gdi.SelectObject.argtypes = [W.HDC, W.HANDLE]; gdi.SelectObject.restype = W.HANDLE
        gdi.DeleteObject.argtypes = [W.HANDLE]; gdi.DeleteDC.argtypes = [W.HDC]
        gdi.StretchBlt.argtypes = [W.HDC, C.c_int, C.c_int, C.c_int, C.c_int,
                                  W.HDC, C.c_int, C.c_int, C.c_int, C.c_int, W.DWORD]
        screen = user.GetDC(None)
        memory = gdi.CreateCompatibleDC(screen)
        bits = C.c_void_p()
        info = BitmapInfo(C.sizeof(BitmapInfo), self.width, -self.height, 1, 32, 0, 0, 0, 0, 0, 0)
        bitmap = gdi.CreateDIBSection(screen, C.byref(info), 0, C.byref(bits), None, 0)
        previous = gdi.SelectObject(memory, bitmap)
        gdi.SetStretchBltMode.argtypes = [W.HDC, C.c_int]
        gdi.SetStretchBltMode(memory, 4)
        try:
            if not bits.value:
                raise RuntimeError('No screen capture bitmap')
            while not self.stop_event.is_set():
                begin = time.perf_counter()
                x, y, w, h = self.rect
                ok = gdi.StretchBlt(memory, 0, 0, self.width, self.height, screen, x, y, w, h, 0x40CC0020)
                gdi.GdiFlush()
                if not ok:
                    raise RuntimeError('Screen capture failed')
                self.frames.append((time.perf_counter(), C.string_at(bits, self.width * self.height * 4)))
                self.ready.set()
                self.stop_event.wait(max(0, 1 / 120 - (time.perf_counter() - begin)))
        except Exception as error:
            self.error = repr(error)
            self.ready.set()
        finally:
            gdi.SelectObject(memory, previous)
            gdi.DeleteObject(bitmap); gdi.DeleteDC(memory); user.ReleaseDC(None, screen)

    def image(self, data):
        return QImage(data, self.width, self.height, self.width * 4, QImage.Format.Format_RGB32).copy()

    def region(self, rect):
        x, y, w, h = self.rect
        rx, ry, rw, rh = rect
        return (max(0, round((rx-x)*self.width/w)), max(0, round((ry-y)*self.height/h)),
                min(self.width, round((rx+rw-x)*self.width/w)),
                min(self.height, round((ry+rh-y)*self.height/h)))

    def analyze(self, folder, rect, show_time):
        folder.mkdir()
        x1,y1,x2,y2 = self.region(rect)
        title_bottom = min(y2, y1 + max(8, round(30 * self.height/self.rect[3])))
        def white_fraction(data, top, bottom):
            offsets = [4*(y*self.width+x) for y in range(top, bottom, 2) for x in range(x1+3, x2-3, 3)]
            return sum(data[i]>205 and data[i+1]>205 and data[i+2]>205 for i in offsets) / max(1,len(offsets))
        frames = []
        for index, (stamp, pixels) in enumerate(self.frames):
            row = {'frame': index, 'ms': round((stamp-show_time)*1000,2),
                   'title_white': white_fraction(pixels,y1+2,title_bottom),
                   'client_white': white_fraction(pixels,title_bottom+4,y2-3)}
            frames.append(row)
            self.image(pixels).save(str(folder / f'{index:03d}.png'))
        active = [row for row in frames if row['ms']>=0]
        gaps = [(b[0]-a[0])*1000 for a,b in zip(self.frames,self.frames[1:])]
        result = {'samples':len(frames), 'mean_interval_ms':statistics.mean(gaps),
                  'max_interval_ms':max(gaps), 'max_title_white':max(r['title_white'] for r in active),
                  'max_client_white':max(r['client_white'] for r in active), 'frames':frames}
        (folder/'metrics.json').write_text(json.dumps(result,indent=2))
        worst = sorted(active, key=lambda r:max(r['title_white'],r['client_white']),reverse=True)[:3]
        chosen = sorted(set([r['frame'] for r in active[:9]]+[r['frame'] for r in worst]+[active[-1]['frame']]))
        sheet = QImage(self.width*3,self.height*((len(chosen)+2)//3),QImage.Format.Format_RGB32)
        sheet.fill(QColor('#888888'))
        painter=QPainter(sheet)
        for j,index in enumerate(chosen):
            x=(j%3)*self.width; y=(j//3)*self.height
            painter.drawImage(x,y,self.image(self.frames[index][1]))
            painter.fillRect(x,y,240,24,QColor('#000000'))
            painter.setPen(QColor('#ffffff')); painter.drawText(x+5,y+18,f"frame {index}: {frames[index]['ms']} ms")
        painter.end(); sheet.save(str(folder/'contact.png'))
        return {key:value for key,value in result.items() if key!='frames'}


def capture_worker(rect,ready,stop,path):
    recorder=ScreenFrames(rect)
    recorder.ready=ready; recorder.stop_event=stop
    recorder.capture()
    with path.open('wb') as stream:
        pickle.dump((recorder.frames,recorder.error),stream)


def main():
    output=ROOT/'build'/('dialog-flash-'+('baseline-' if args.baseline else 'fixed-')+time.strftime('%Y%m%d-%H%M%S'))
    output.mkdir(parents=True)
    logging.basicConfig(filename=output/'events.log',level=logging.INFO,format='%(asctime)s %(message)s')
    app=QApplication([]); app.setStyle('Fusion'); app.setQuitOnLastWindowClosed(False)
    paths=configure_runtime(output/'data'); initialize_database(database_path=paths.database)
    load_application_font(app)
    manager=ThemeManager(app); manager.set_mode('dark')
    categories=category_service.list_categories()
    cid=certificate_service.save_certificate(dict(name='闪白测试证件',category_id=str(categories[0]['id']),
        certificate_type='测试',number='TEST',issue_date='',expiry_kind='no_expiry',expiry_date='',
        issuer='测试',reminder_enabled=False,remind_days='30',remark='隔离测试'))
    parent=MainWindow('隔离测试'); parent.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True)
    parent.showMaximized(); parent.raise_(); parent.activateWindow()
    QTest.qWait(900)
    screen=app.primaryScreen(); geo=screen.geometry(); dpr=screen.devicePixelRatio()
    sw,sh=round(geo.width()*dpr),round(geo.height()*dpr)
    cw,ch=min(1400,sw),min(1500,sh)
    rect=(round(geo.x()*dpr)+(sw-cw)//2,round(geo.y()*dpr)+(sh-ch)//2,cw,ch)
    # Keep test windows centered inside the test app, which covers this screen.
    report={'platform':app.platformName(),'baseline':args.baseline,'screen':rect,'cases':{}}
    tests=[('add-first',lambda:CertificateDialog(categories,parent=parent)),
           ('add-repeat',lambda:CertificateDialog(categories,parent=parent)),
           ('detail',lambda:CertificateDetailsDialog(cid,parent=parent)),
           ('login',lambda:LoginDialog(parent=parent)),
           ('setup',lambda:LoginDialog(setup=True,parent=parent))]
    if not args.baseline:
        tests.extend((f'add-cycle-{i}',lambda:CertificateDialog(categories,parent=parent)) for i in range(1,5))
    try:
        for name,factory in tests:
            capture=ScreenFrames(rect); capture.start(); QTest.qWait(100)
            dialog=factory(); dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True); dialog.adjustSize()
            dialog.move(parent.geometry().center()-dialog.rect().center())
            show_time=time.perf_counter()
            QTimer.singleShot(900,dialog.reject)
            # Same nested modal event loop used by the real application.
            QTimer.singleShot(600,lambda d=dialog: setattr(d,'captured_geometry',d.frameGeometry()))
            dialog.exec()
            capture.stop()
            assert dialog.windowOpacity() == 1.0, 'Opacity must restore after normal modal close'
            g=dialog.captured_geometry
            popup=tuple(round(v*dpr) for v in (g.x(),g.y(),g.width(),g.height()))
            report['cases'][name]=capture.analyze(output/name,popup,show_time)
            dialog.deleteLater(); QTest.qWait(100)
            print(name,report['cases'][name],flush=True)
        manager.set_mode('light'); QTest.qWait(150); manager.set_mode('dark'); QTest.qWait(150)
        capture=ScreenFrames(rect); capture.start(); QTest.qWait(100)
        dialog=CertificateDialog(categories,parent=parent); dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True); dialog.adjustSize()
        dialog.move(parent.geometry().center()-dialog.rect().center()); show_time=time.perf_counter()
        QTimer.singleShot(600,lambda:setattr(dialog,'captured_geometry',dialog.frameGeometry()))
        QTimer.singleShot(900,dialog.reject); dialog.exec(); capture.stop()
        g=dialog.captured_geometry
        report['cases']['after-theme-switch']=capture.analyze(output/'after-theme-switch',tuple(round(v*dpr) for v in (g.x(),g.y(),g.width(),g.height())),show_time)
        if not args.baseline:
            early=CertificateDialog(categories,parent=parent)
            early.show(); early.reject(); QTest.qWait(60)
            assert not early.isVisible() and early.windowOpacity()==1.0
            assert not early._awaiting_first_paint and not early._reveal_timer.isActive()
            QTimer.singleShot(150,early.reject); early.exec()
            assert early.windowOpacity()==1.0 and not early._awaiting_first_paint
            manager.set_mode('light'); QTest.qWait(80)
            light=CertificateDialog(categories,parent=parent)
            QTimer.singleShot(150,light.reject); light.exec()
            assert light.windowOpacity()==1.0 and not light._awaiting_first_paint
            report['lifecycle']={'early_close':True,'same_instance_reopen':True,'light_dialog':True}
    finally:
        parent.close(); app.processEvents()
    report['white_flash_detected']=any(c['max_title_white']>.55 or c['max_client_white']>.15 for c in report['cases'].values())
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('REPORT',output/'report.json',flush=True)


if __name__=='__main__':
    main()
