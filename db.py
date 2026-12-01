# SQLite DB: 싫어하는 음식(dislikes)과 먹은 메뉴 기록(eaten)을 menu.db 파일에 저장한다
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).with_name("menu.db")
KEEP_DAYS = 30  # 먹은 기록 보관 기간
RECENT_DAYS = 3  # 추천에서 제외할 최근 먹은 기간


def _run(sql, params=(), fetch=False):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cur = conn.execute(sql, params)
        rows = cur.fetchall() if fetch else None
        conn.commit()
        return rows


def _days_ago(days):
    return (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")


def init_db():
    """테이블을 만들고 보관 기간이 지난 먹은 기록을 지운다 (앱 실행마다 호출)."""
    _run("""CREATE TABLE IF NOT EXISTS dislikes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        food TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL)""")
    _run("""CREATE TABLE IF NOT EXISTS eaten (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        menu TEXT NOT NULL,
        eaten_at TEXT NOT NULL)""")
    _run("DELETE FROM eaten WHERE eaten_at < ?", (_days_ago(KEEP_DAYS),))


# ---- 싫어하는 음식 ----
def list_dislikes():
    return _run("SELECT id, food FROM dislikes ORDER BY id", fetch=True)


def add_dislike(food):
    """저장했으면 True, 비었거나 이미 있으면 False."""
    food = food.strip()
    if not food:
        return False
    try:
        _run("INSERT INTO dislikes (food, created_at) VALUES (?, ?)",
             (food, datetime.now().isoformat(timespec="seconds")))
        return True
    except sqlite3.IntegrityError:  # UNIQUE: 이미 등록된 음식
        return False


def remove_dislike(item_id):
    _run("DELETE FROM dislikes WHERE id = ?", (item_id,))


# ---- 먹은 메뉴 ----
def list_eaten():
    """보관 중인 먹은 기록 (최근 것부터): [(id, menu, eaten_at), ...]"""
    return _run("SELECT id, menu, eaten_at FROM eaten ORDER BY eaten_at DESC", fetch=True)


def recent_eaten():
    """추천에서 제외할 최근 RECENT_DAYS일 내 먹은 메뉴 이름 목록 (중복 제거)."""
    rows = _run("SELECT DISTINCT menu FROM eaten WHERE eaten_at >= ?",
                (_days_ago(RECENT_DAYS),), fetch=True)
    return [r[0] for r in rows]


def last_eaten_at():
    """가장 최근에 "이거 먹을게"를 누른 시각 (없으면 None)."""
    rows = _run("SELECT MAX(eaten_at) FROM eaten", fetch=True)
    return datetime.fromisoformat(rows[0][0]) if rows and rows[0][0] else None


def add_eaten(menu):
    """기록하고 새 기록의 id를 돌려준다."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cur = conn.execute("INSERT INTO eaten (menu, eaten_at) VALUES (?, ?)",
                           (menu.strip(), datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return cur.lastrowid


def remove_eaten(item_id):
    _run("DELETE FROM eaten WHERE id = ?", (item_id,))
