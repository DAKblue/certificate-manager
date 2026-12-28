"""Reproduce resize regressions using isolated synthetic data under build/."""
import os
import sys
import faulthandler
import json
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from app.runtime import configure_runtime
from app.db import initialize_database
from app.services import certificate_service, category_service
from desktop_ui.fonts import load_application_font
from desktop_ui.theme import ThemeManager
from desktop_ui.window import MainWindow
from desktop_ui.diagnostics import Diagnostics


def main():
    target = ROOT / "build" / "resize-check"
    target.mkdir(parents=True, exist_ok=True)
    fault = (target / "reproduction-fault.log").open("a", encoding="utf-8")
    faulthandler.enable(file=fault, all_threads=True)
    paths = configure_runtime(tempfile.mkdtemp(prefix="run-", dir=target))
    initialize_database(database_path=paths.database)
    # The original fault capture above is kept for comparison with the broken
    # version. The application diagnostics now own the live fault descriptor.
    diagnostics = Diagnostics(paths.logs)
    app = QApplication([])
    app.setStyle("Fusion")
    load_application_font(app)
    theme = ThemeManager(app)
    window = MainWindow("缩放核验虚构账户")
    window.show()
    widths = [1040, 1100, 1179, 1180, 1200, 1300, 1550, 1900, 1550, 1300, 1200, 1180, 1179, 1100, 1040]
    step = 0
    timer = QTimer(app)
    def tick():
        nonlocal step
        if step == 1500:
            categories = category_service.list_categories()
            for index in range(12):
                certificate_service.save_certificate(dict(
                    name=f"缩放核验虚构资料{index}", category_id=str(categories[index % 5]["id"]),
                    certificate_type="演示", number="SYNTHETIC", issue_date="", expiry_kind="dated",
                    expiry_date=(date.today() + timedelta(days=index * 7 - 14)).isoformat(),
                    issuer="虚构", reminder_enabled=True, remind_days="30", remark="仅用于缩放核验"))
        if step % 150 == 0:
            page = (step // 150) % 5
            window._navigate(page)
            if page == 0:
                theme.set_mode("light" if (step // 750) % 2 == 0 else "dark")
            print(f"step={step} page={page} theme={theme.mode}", flush=True)
        if step >= 3000:
            print("PASS: 3000 resize events / five pages / both themes / empty and populated", flush=True)
            timer.stop()
            window.close()
            app.quit()
            return
        window.resize(widths[step % len(widths)], 680 + (step % 7) * 43)
        step += 1
    timer.timeout.connect(tick)
    timer.start(5)
    result = app.exec()
    diagnostics.close(clean=result == 0)
    (target / "result.json").write_text(json.dumps({"resize_count": step, "logs": str(paths.logs),
        "pages": 5, "themes": ["light", "dark"], "platform": app.platformName(),
        "exit_code": result}, indent=2), encoding="utf-8")
    fault.close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
