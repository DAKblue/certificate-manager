"""Application-private font registration; never install fonts in Windows."""
import logging
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase


def load_application_font(app):
    path = Path(__file__).resolve().parent / "assets" / "fonts" / "HarmonyOS_Sans_SC.ttf"
    identifier = QFontDatabase.addApplicationFont(str(path))
    families = QFontDatabase.applicationFontFamilies(identifier) if identifier >= 0 else []
    family = families[0] if families else "Microsoft YaHei UI"
    if not families:
        logging.warning("Bundled HarmonyOS font could not be loaded: %s", path)
    font = QFont(family)
    font.setPixelSize(17)
    font.setWeight(QFont.Weight.Normal)
    # Small CJK text needs scalable outlines at fractional Windows DPI.
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.PreferOutline)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setProperty("bundledFontFamily", family)
    return family
