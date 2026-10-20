"""
Сессия администратора — запоминает вход между запусками.
Хранится в data/session.json рядом с БД.
"""
import json
import hashlib
from pathlib import Path
from typing import Optional

SESSION_PATH = Path(__file__).parent.parent / "data" / "session.json"


def _token(username: str, role: str) -> str:
    """Простой токен сессии."""
    raw = f"{username}:{role}:canli_lugat_2024"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def save_session(username: str, role: str, server_token: str = ""):
    """Сохраняет сессию на диск."""
    try:
        SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "username":     username,
            "role":         role,
            "token":        server_token or _token(username, role),
            "local_token":  _token(username, role),
        }
        SESSION_PATH.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass


def load_session() -> Optional[dict]:
    """Загружает сессию. Возвращает {"username", "role", "token"} или None."""
    try:
        if not SESSION_PATH.exists():
            return None
        data = json.loads(SESSION_PATH.read_text(encoding="utf-8"))
        username    = data.get("username", "")
        role        = data.get("role", "")
        local_token = data.get("local_token", "")
        if local_token == _token(username, role) and username and role:
            return {
                "username": username,
                "role":     role,
                "token":    data.get("token", ""),
            }
    except Exception:
        pass
    return None


def clear_session():
    """Удаляет сохранённую сессию (выход)."""
    try:
        if SESSION_PATH.exists():
            SESSION_PATH.unlink()
    except Exception:
        pass
