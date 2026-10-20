"""
Canlı Lugat — Крымскотатарский словарь
Точка входа. Совместимость: Windows 7 / 8 / 10 / 11 (32 и 64 бит)
"""
import sys
import os
import platform
from pathlib import Path

ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# ── Определяем версию Windows ─────────────────────────────────────────────────

def _win_version():
    """Возвращает (major, minor) версии Windows."""
    try:
        ver = platform.version()          # '10.0.19041' и т.д.
        parts = ver.split(".")
        return int(parts[0]), int(parts[1])
    except Exception:
        return 10, 0                       # дефолт

WIN_MAJOR, WIN_MINOR = _win_version()
# Windows 11 — сборка 22000+
IS_WIN11 = WIN_MAJOR >= 10 and int(platform.version().split(".")[-1]) >= 22000 \
           if platform.system() == "Windows" else False
IS_WIN10 = WIN_MAJOR == 10 and not IS_WIN11
IS_WIN7  = WIN_MAJOR == 6 and WIN_MINOR == 1
IS_WIN8  = WIN_MAJOR == 6 and WIN_MINOR in (2, 3)

# ── Переменные окружения ДО создания QApplication ────────────────────────────
# Порядок важен — должны быть установлены до import PyQt5

# Масштабирование High DPI
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")

if platform.system() == "Windows":
    if IS_WIN11:
        # Win11: GPU рендеринг вызывает пропажу текста — принудительно software
        os.environ["QT_OPENGL"]              = "software"
        os.environ["QT_QUICK_BACKEND"]       = "software"
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
    elif IS_WIN10:
        # Win10: ANGLE d3d11 стабилен, но на некоторых GPU глючит
        # Пробуем desktop OpenGL, при сбое упадёт на software
        os.environ.setdefault("QT_OPENGL", "angle")
        os.environ.setdefault("QT_ANGLE_PLATFORM", "d3d11")
    elif IS_WIN8:
        # Win8/8.1: ANGLE d3d9 надёжнее
        os.environ.setdefault("QT_OPENGL", "angle")
        os.environ.setdefault("QT_ANGLE_PLATFORM", "d3d9")
    elif IS_WIN7:
        # Win7: только software — OpenGL часто отсутствует
        os.environ["QT_OPENGL"] = "software"
        os.environ["QT_QUICK_BACKEND"] = "software"

# ── Импорт PyQt5 ──────────────────────────────────────────────────────────────

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt, QCoreApplication
from PyQt5.QtGui import QFont, QSurfaceFormat

# ── Атрибуты приложения (до QApplication) ────────────────────────────────────

# Win7/Win11: принудительный software OpenGL
if IS_WIN7 or IS_WIN11:
    QCoreApplication.setAttribute(Qt.AA_UseSoftwareOpenGL)

# ── Формат поверхности рендеринга ─────────────────────────────────────────────

fmt = QSurfaceFormat()
if IS_WIN7 or IS_WIN11:
    # Software rendering — SingleBuffer стабильнее
    fmt.setSwapBehavior(QSurfaceFormat.SingleBuffer)
else:
    # Win8/Win10 — двойная буферизация для плавности
    fmt.setSwapBehavior(QSurfaceFormat.DoubleBuffer)
QSurfaceFormat.setDefaultFormat(fmt)

# ── Запуск приложения ─────────────────────────────────────────────────────────

def main():
    # Глобальный перехватчик ошибок — пишем в файл рядом с программой
    import traceback as _tb
    _log_path = ROOT / "error_log.txt"

    def _except_hook(exc_type, exc_value, exc_tb):
        msg = "".join(_tb.format_exception(exc_type, exc_value, exc_tb))
        try:
            with open(_log_path, "a", encoding="utf-8") as f:
                import datetime
                f.write(f"\n{'='*60}\n{datetime.datetime.now()}\n{msg}")
        except Exception:
            pass
        # Показываем диалог с ошибкой
        try:
            from PyQt5.QtWidgets import QMessageBox, QApplication
            if QApplication.instance():
                QMessageBox.critical(None, "Ошибка",
                    f"Произошла ошибка:\n{exc_value}\n\n"
                    f"Подробности записаны в:\n{_log_path}")
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _except_hook

    app = QApplication(sys.argv)
    app.setApplicationName("Canli Lugat")
    app.setApplicationDisplayName("Canlı Lugat — Крымскотатарский словарь")
    app.setOrganizationName("CrimeanTatarDict")

    # Шрифт — Segoe UI есть на Win7+, на более старых падаем на Arial
    font_name = "Segoe UI" if WIN_MAJOR >= 6 else "Arial"
    font = QFont(font_name, 10)
    font.setHintingPreference(QFont.PreferFullHinting)
    app.setFont(font)

    # Тёмная тема (владелец 2026-10-20): палитра Qt для виджетов без своих стилей — поля ввода,
    # списки, контекстные меню, стандартные диалоги. Цвета те же, что в resources/style.qss.
    from PyQt5.QtGui import QColor, QPalette
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in ((QPalette.Window, "#15191e"), (QPalette.WindowText, "#e6edf3"),
                        (QPalette.Base, "#1d232a"), (QPalette.AlternateBase, "#222932"),
                        (QPalette.Text, "#e6edf3"), (QPalette.Button, "#222932"),
                        (QPalette.ButtonText, "#e6edf3"), (QPalette.BrightText, "#ffffff"),
                        (QPalette.Highlight, "#1f8f82"), (QPalette.HighlightedText, "#ffffff"),
                        (QPalette.ToolTipBase, "#10141a"), (QPalette.ToolTipText, "#e6edf3"),
                        (QPalette.Link, "#2bb3a3"), (QPalette.LinkVisited, "#26a294"),
                        (QPalette.PlaceholderText, "#8b98a5"), (QPalette.Light, "#3a4550"),
                        (QPalette.Midlight, "#2d3640"), (QPalette.Mid, "#2d3640"),
                        (QPalette.Dark, "#10141a"), (QPalette.Shadow, "#000000")):
        pal.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#5d6875"))
    app.setPalette(pal)

    # Стили
    style_path = ROOT / "resources" / "style.qss"
    if style_path.exists():
        app.setStyleSheet(style_path.read_text(encoding="utf-8"))

    from ui.main_window import MainWindow
    window = MainWindow()
    window.show()

    # Win11 / Win10 fix: принудительный repaint после показа
    window.update()
    window.repaint()
    app.processEvents()

    # Ещё один repaint через 200мс — ловит случаи когда первый не помог
    from PyQt5.QtCore import QTimer
    QTimer.singleShot(200, lambda: (window.update(), window.repaint()))

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
