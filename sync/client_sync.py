"""
Модуль синхронизации с сервером.
"""
import json
import shutil
import sqlite3
import hashlib
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode

_PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_PATH   = _PROJECT_ROOT / "data" / "sync_config.json"
DB_PATH       = _PROJECT_ROOT / "data" / "dictionary.db"
SEEN_PATH     = _PROJECT_ROOT / "data" / "seen_notifications.json"

DEFAULT_CONFIG = {
    "server_url":     "https://lugat-server.onrender.com",
    "admin_token":    "",            # токен администратора сервера — только в data/sync_config.json, не в коде
    "client_version": 0,
    "client_hash":    "",
    "auto_check":     True,
    "last_check":     "",
}

TIMEOUT = 40


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            for k, v in DEFAULT_CONFIG.items():
                cfg.setdefault(k, v)
            return cfg
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(cfg: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def get_server_url() -> str:
    return load_config().get("server_url", "").rstrip("/")


def set_server_url(url: str):
    cfg = load_config()
    cfg["server_url"] = url.rstrip("/")
    save_config(cfg)


def _get(url: str, params: dict = None) -> dict:
    if params:
        url = f"{url}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "Lugat/1.0"})
    with urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post(url: str, data: dict, headers: dict = None) -> dict:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    req  = Request(
        url, data=body,
        headers={"Content-Type": "application/json", "User-Agent": "Lugat/1.0",
                 **(headers or {})},
        method="POST"
    )
    with urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, params: dict = None) -> Optional[bytes]:
    if params:
        url = f"{url}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "Lugat/1.0"})
    with urlopen(req, timeout=60) as resp:
        if resp.status == 200:
            return resp.read()
    return None


def _file_hash(path: Path) -> str:
    if not path.exists():
        return ""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def is_configured() -> bool:
    """True если сервер настроен."""
    return bool(get_server_url())


# ── Повтор запросов (Render засыпает) ────────────────────────────────────────

def _retry_post(url: str, data: dict, headers: dict,
                retries: int = 2, timeout: int = 45) -> dict:
    """POST с повтором — для Render который засыпает. HTTPError не ретраится."""
    import socket
    for attempt in range(retries + 1):
        try:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            req  = Request(url, data=body,
                           headers={"Content-Type": "application/json",
                                    "User-Agent": "Lugat/1.0", **headers},
                           method="POST")
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            return {"ok": False, "error": f"HTTP {e.code}"}
        except (TimeoutError, socket.timeout, URLError):
            if attempt < retries:
                continue
    return {"ok": False, "error": f"Сервер не отвечает (попыток: {retries+1}). Попробуйте ещё раз — сервер просыпается ~30 сек."}


def _retry_get(url: str, headers: dict,
               retries: int = 2, timeout: int = 45) -> dict:
    """GET с повтором. HTTPError не ретраится."""
    import socket
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": "Lugat/1.0", **headers})
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            return {"ok": False, "error": f"HTTP {e.code}"}
        except (TimeoutError, socket.timeout, URLError):
            if attempt < retries:
                continue
    return {"ok": False, "error": "Сервер не отвечает. Попробуйте ещё раз."}


# ── Пользователи ─────────────────────────────────────────────────────────────

def sync_users_to_server() -> Tuple[bool, str]:
    """
    Отправляет список локальных пользователей на сервер.
    Вызывается после публикации словаря.
    """
    server = get_server_url()
    cfg    = load_config()
    token  = cfg.get("admin_token", "")
    if not server:
        return False, "Сервер не настроен"
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT username, password_hash, role FROM users").fetchall()
        conn.close()
        users = [{"username": r["username"], "password_hash": r["password_hash"], "role": r["role"]}
                 for r in rows]
        body = json.dumps({"users": users}).encode("utf-8")
        req  = Request(f"{server}/api/users/sync", data=body,
                       headers={"Content-Type": "application/json", "X-Admin-Token": token},
                       method="POST")
        with urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        if result.get("ok"):
            return True, f"Синхронизировано {result.get('synced', 0)} пользователей"
        return False, result.get("error", "Ошибка сервера")
    except Exception as e:
        return False, str(e)


def verify_user_remote(username: str, password: str) -> Optional[str]:
    """
    Проверяет пользователя через сервер (новый эндпоинт /api/users/login).
    Принимает plain password. Возвращает role или None.
    """
    server = get_server_url()
    if not server:
        return None
    try:
        body = json.dumps({"username": username, "password": password}).encode("utf-8")
        req = Request(f"{server}/api/users/login", data=body,
                      headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(req, timeout=40) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        return result.get("role") if result.get("ok") else None
    except Exception:
        return None


def get_admin_token(username: str, password: str) -> Optional[str]:
    """Получить серверный токен администратора при входе."""
    server = get_server_url()
    if not server:
        return None
    try:
        body = json.dumps({"username": username, "password": password}).encode("utf-8")
        req = Request(f"{server}/api/users/login", data=body,
                      headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(req, timeout=40) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        return result.get("token") if result.get("ok") else None
    except Exception:
        return None


def get_server_users(admin_token: str) -> list:
    """Получить список пользователей с сервера (с повтором)."""
    result = _retry_get(f"{get_server_url()}/api/users/list",
                        headers={"X-Admin-Token": admin_token})
    return result.get("users", [])


def create_server_user(admin_token: str, username: str, password: str,
                       role: str = "editor", full_name: str = "") -> dict:
    """Создать пользователя на сервере (с повтором)."""
    return _retry_post(f"{get_server_url()}/api/users/create",
                       {"username": username, "password": password,
                        "role": role, "full_name": full_name},
                       headers={"X-Admin-Token": admin_token})


def update_server_user(admin_token: str, user_id: int, **kwargs) -> dict:
    """Обновить пользователя на сервере (с повтором)."""
    return _retry_post(f"{get_server_url()}/api/users/update",
                       {"user_id": user_id, **kwargs},
                       headers={"X-Admin-Token": admin_token})


def delete_server_user(admin_token: str, user_id: int) -> dict:
    """Удалить пользователя с сервера (с повтором)."""
    return _retry_post(f"{get_server_url()}/api/users/delete",
                       {"user_id": user_id},
                       headers={"X-Admin-Token": admin_token})


# ── Обновление словаря ────────────────────────────────────────────────────────

def check_for_updates() -> Tuple[bool, dict]:
    """
    Проверяет наличие обновлений.
    Возвращает (has_update: bool, info: dict).
    info содержит: version, words_count, db_size, released_at
    """
    server = get_server_url()
    if not server:
        return False, {"error": "URL сервера не найден"}
    cfg = load_config()
    try:
        data = _get(f"{server}/api/version")
        server_version = data.get("version", 0)
        client_version = cfg.get("client_version", 0)
        client_hash    = cfg.get("client_hash", _file_hash(DB_PATH))
        has_update = (server_version > client_version or
                      data.get("db_hash", "") != client_hash)
        return has_update, data
    except (URLError, HTTPError, OSError) as e:
        return False, {"error": str(e)}
    except Exception as e:
        return False, {"error": f"Ошибка соединения: {e}"}


def download_update(progress_cb=None) -> Tuple[bool, str]:
    """
    Скачивает и применяет обновление словаря.
    progress_cb(percent: int) — опциональный коллбэк прогресса.
    Возвращает (success: bool, message: str).
    """
    server = get_server_url()
    if not server:
        return False, "Сервер не настроен"
    cfg            = load_config()
    client_version = cfg.get("client_version", 0)
    client_hash    = cfg.get("client_hash", _file_hash(DB_PATH))
    try:
        if progress_cb:
            progress_cb(10)
        url      = f"{server}/api/updates"
        params   = {"client_version": client_version, "client_hash": client_hash}
        full_url = f"{url}?{urlencode(params)}"
        req      = Request(full_url, headers={"User-Agent": "Lugat/1.0"})
        with urlopen(req, timeout=120) as resp:
            if resp.status == 200:
                content_type = resp.headers.get("Content-Type", "")
                if "json" in content_type:
                    data = json.loads(resp.read())
                    if data.get("up_to_date"):
                        return True, "Словарь уже актуален"
                    return False, data.get("error", "Неизвестная ошибка")
                if progress_cb:
                    progress_cb(40)
                db_bytes = resp.read()
                if progress_cb:
                    progress_cb(70)
                tmp = Path(tempfile.mktemp(suffix=".db"))
                tmp.write_bytes(db_bytes)
                try:
                    test_conn = sqlite3.connect(tmp)
                    wc = test_conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
                    test_conn.close()
                    if wc < 100:
                        tmp.unlink(missing_ok=True)
                        return False, "Скачанный файл повреждён"
                except Exception as e:
                    tmp.unlink(missing_ok=True)
                    return False, f"Ошибка проверки файла: {e}"
                if progress_cb:
                    progress_cb(85)
                if DB_PATH.exists():
                    shutil.copy2(DB_PATH, DB_PATH.with_suffix(".db.bak"))
                shutil.move(tmp, DB_PATH)
                if progress_cb:
                    progress_cb(95)
                try:
                    ver_data    = _get(f"{server}/api/version")
                    new_version = ver_data.get("version", client_version + 1)
                    new_hash    = ver_data.get("db_hash", _file_hash(DB_PATH))
                except Exception:
                    new_version = client_version + 1
                    new_hash    = _file_hash(DB_PATH)
                cfg["client_version"] = new_version
                cfg["client_hash"]    = new_hash
                from datetime import datetime
                cfg["last_check"] = datetime.now().isoformat()
                save_config(cfg)
                if progress_cb:
                    progress_cb(100)
                return True, f"Словарь обновлён до версии {new_version} ({wc:,} слов)"
            elif resp.status == 304:
                return True, "Словарь уже актуален"
            else:
                return False, f"Сервер вернул код {resp.status}"
    except (URLError, HTTPError, OSError) as e:
        return False, f"Ошибка соединения: {e}"
    except Exception as e:
        return False, f"Ошибка обновления: {e}"


def submit_word(word_data: dict) -> Tuple[bool, str]:
    """
    Отправляет новое слово на сервер.
    word_data: {word, translation, example, locality, speaker, contributor, contact, direction}
    Возвращает (success: bool, message: str).
    """
    server = get_server_url()
    if not server:
        return False, "Сервер не настроен. Обратитесь к администратору."
    try:
        result = _post(f"{server}/api/submit", word_data)
        if result.get("ok"):
            return True, result.get("message", "Слово отправлено!")
        return False, result.get("error", "Неизвестная ошибка")
    except HTTPError as e:
        try:
            body = json.loads(e.read())
            return False, body.get("error", str(e))
        except Exception:
            return False, f"Ошибка сервера: {e.code}"
    except (URLError, OSError) as e:
        return False, f"Нет соединения с сервером: {e}"
    except Exception as e:
        return False, f"Ошибка: {e}"


def ping_server(url: str) -> Tuple[bool, str]:
    """Проверяет доступность сервера по URL."""
    try:
        data = _get(f"{url.rstrip('/')}/")
        if data.get("name") == "Lügat API":
            return True, f"Сервер доступен (версия {data.get('version', '?')})"
        return False, "Неверный ответ сервера"
    except Exception as e:
        return False, f"Сервер недоступен: {e}"


# ── Уведомления ───────────────────────────────────────────────────────────────

def _load_seen_ids() -> set:
    try:
        if SEEN_PATH.exists():
            return set(json.loads(SEEN_PATH.read_text(encoding="utf-8")))
    except Exception:
        pass
    return set()


def _save_seen_ids(ids: set):
    try:
        SEEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        SEEN_PATH.write_text(json.dumps(list(ids)), encoding="utf-8")
    except Exception:
        pass


def send_notification(admin_token: str, title: str, message: str,
                      target: str = "all") -> dict:
    """
    Отправить уведомление через сервер.
    target: 'all' | 'editors' | 'admins'
    """
    return _retry_post(
        f"{get_server_url()}/api/notifications/send",
        {"title": title, "message": message, "target": target},
        headers={"X-Admin-Token": admin_token}
    )


def get_notifications_sent(admin_token: str) -> list:
    """История отправленных уведомлений (только для администраторов)."""
    result = _retry_get(f"{get_server_url()}/api/notifications/list",
                        headers={"X-Admin-Token": admin_token})
    return result.get("notifications", [])


def get_new_notifications(role: str) -> list:
    """
    Получить непрочитанные уведомления для данной роли.
    role: 'all', 'editor', 'admin'
    Возвращает только те, которые ещё не были показаны на этом ПК.
    """
    server = get_server_url()
    if not server:
        return []
    try:
        data = _get(f"{server}/api/notifications", {"role": role})
        all_notifs = data.get("notifications", [])
        seen = _load_seen_ids()
        return [n for n in all_notifs if n.get("id") not in seen]
    except Exception:
        return []


def mark_notifications_seen(ids: list):
    """Пометить уведомления как прочитанные на данном ПК."""
    seen = _load_seen_ids()
    seen.update(ids)
    _save_seen_ids(seen)


# ── Обновление приложения ─────────────────────────────────────────────────────

def _parse_version(v: str) -> tuple:
    try:
        return tuple(int(x) for x in str(v).split("."))
    except Exception:
        return (0,)


def check_app_update(current_version: str = "") -> Tuple[bool, dict]:
    """
    Проверяет наличие новой версии приложения на сервере.
    Возвращает (has_update: bool, info: dict).
    info: {version, download_url, changelog, released_at}
    """
    server = get_server_url()
    if not server:
        return False, {}
    try:
        if not current_version:
            from version import APP_VERSION
            current_version = APP_VERSION
        data   = _get(f"{server}/api/app/release")
        latest = data.get("version") or "0.0.0"
        return _parse_version(latest) > _parse_version(current_version), data
    except Exception:
        return False, {}


def publish_app_release(admin_token: str, version: str,
                        download_url: str, changelog: str = "") -> dict:
    """Опубликовать новую версию приложения (только для администраторов)."""
    return _retry_post(
        f"{get_server_url()}/api/app/release",
        {"version": version, "download_url": download_url, "changelog": changelog},
        headers={"X-Admin-Token": admin_token}
    )


# ── Фразеологизмы / словосочетания ───────────────────────────────────────────

def _read_extra_table(table: str) -> list:
    """Читает все записи из phraseology или collocations локальной БД."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"SELECT crimean_tatar, russian, definition, example, category, "
        f"is_verified, entry_lang FROM {table}"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def sync_extra_to_server(admin_token: str, table: str) -> Tuple[bool, str]:
    """Отправляет локальную таблицу (phraseology/collocations) на сервер."""
    rows   = _read_extra_table(table)
    result = _retry_post(
        f"{get_server_url()}/api/extra/{table}/sync",
        {"rows": rows},
        headers={"X-Admin-Token": admin_token}
    )
    if result.get("ok"):
        return True, f"Синхронизировано {result.get('synced', 0)} записей"
    return False, result.get("error", "Ошибка")


def upload_dict_to_server(admin_token: str) -> Tuple[bool, str]:
    """Загружает локальный словарь (dictionary.db) на сервер через /api/upload_dict."""
    import uuid as _uuid
    server = get_server_url()
    if not server:
        return False, "Сервер не настроен"
    try:
        boundary  = _uuid.uuid4().hex
        file_data = DB_PATH.read_bytes()
        body = (
            f"--{boundary}\r\n"
            "Content-Disposition: form-data; name=\"file\"; filename=\"dictionary.db\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + file_data + f"\r\n--{boundary}--\r\n".encode("utf-8")
        req = Request(
            f"{server}/api/upload_dict",
            data=body,
            headers={
                "Content-Type":  f"multipart/form-data; boundary={boundary}",
                "User-Agent":    "Lugat/1.0",
                "X-Admin-Token": admin_token,
            },
            method="POST"
        )
        with urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        if result.get("ok"):
            return True, f"Словарь загружен на сервер ({result.get('words_count', 0)} слов)"
        return False, result.get("error", "Ошибка сервера")
    except HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception as e:
        return False, str(e)


def download_extra_from_server(table: str) -> Tuple[bool, str]:
    """Скачивает phraseology/collocations с сервера и записывает в локальную БД."""
    server = get_server_url()
    if not server:
        return False, "Сервер не настроен"
    try:
        data = _get(f"{server}/api/extra/{table}")
        rows = data.get("rows", [])
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute(f"DELETE FROM {table}")
        conn.executemany(
            f"INSERT INTO {table} (crimean_tatar, russian, definition, example, "
            f"category, is_verified, entry_lang) VALUES (?,?,?,?,?,?,?)",
            [(r.get("crimean_tatar", ""), r.get("russian", ""), r.get("definition", ""),
              r.get("example", ""), r.get("category", ""), r.get("is_verified", 0),
              r.get("entry_lang", "ct")) for r in rows]
        )
        conn.commit()
        conn.close()
        return True, f"Загружено {len(rows)} записей"
    except Exception as e:
        return False, str(e)
