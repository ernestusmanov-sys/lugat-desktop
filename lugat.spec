# -*- mode: python ; coding: utf-8 -*-
# Сборка в .exe:
#   pip install pyinstaller
#   pyinstaller lugat.spec
#
# Готовая папка: dist/Lugat/
# Передайте пользователям папку dist/Lugat/ целиком.

from pathlib import Path
ROOT = Path(SPECPATH)

a = Analysis(
    [str(ROOT / 'main.py')],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / 'resources' / 'style.qss'), 'resources'),
        (str(ROOT / 'database'  / 'schema.sql'), 'database'),
        (str(ROOT / 'data'      / 'dictionary.db'), 'data'),
        (str(ROOT / 'resources' / 'icons'), 'resources/icons'),
    ],
    hiddenimports=[
        'PyQt5', 'PyQt5.QtCore', 'PyQt5.QtGui', 'PyQt5.QtWidgets', 'PyQt5.QtNetwork',
        'PyQt5.sip',
        'sqlite3', 'json', 'hashlib', 'urllib.request', 'urllib.parse', 'urllib.error',
        'openpyxl', 'openpyxl.styles', 'openpyxl.utils',
        'docx', 'docx.oxml',
        'sync.client_sync',
        'models.word',
        'database.db_manager',
        'database.session',
        'importers.xlsx_importer',
        'importers.docx_importer',
        'version',
        'ui.main_window', 'ui.word_card', 'ui.search_widget',
        'ui.submit_word_dialog', 'ui.update_dialog',
        'ui.favorites_widget', 'ui.history_widget', 'ui.stats_widget',
        'ui.extra_dict_widget',
        'ui.admin.admin_window', 'ui.admin.words_tab', 'ui.admin.import_tab',
        'ui.admin.log_tab', 'ui.admin.login_dialog', 'ui.admin.moderation_tab',
        'ui.admin.users_tab', 'ui.admin.word_editor_dialog',
        'ui.admin.extra_import_tab', 'ui.admin.server_users_tab',
        'ui.admin.notifications_tab',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        'tkinter', 'matplotlib', 'numpy', 'scipy', 'pandas',
        'PyQt5.QtWebEngine', 'PyQt5.QtBluetooth', 'PyQt5.QtMultimedia',
        'PyQt6',
    ],
    collect_submodules=['sync', 'models', 'database', 'importers', 'ui'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='Lugat',
    debug=False,
    strip=False,
    upx=True,
    console=False,
    icon=None,
)

coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Lugat',
)
