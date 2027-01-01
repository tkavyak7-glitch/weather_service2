"""SQLite chat history storage using chat.db."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "chat.db"


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Ensure the chats table and optional session/city columns exist."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message TEXT,
                reply TEXT,
                lang TEXT,
                created TEXT DEFAULT (datetime('now', 'localtime')),
                session_id TEXT,
                city TEXT
            )
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(chats)").fetchall()}
        if "session_id" not in cols:
            conn.execute("ALTER TABLE chats ADD COLUMN session_id TEXT")
        if "city" not in cols:
            conn.execute("ALTER TABLE chats ADD COLUMN city TEXT")
        conn.commit()


def save_chat(message, reply, lang="en", city=None, session_id=None):
    """Save one user-bot exchange to chat.db."""
    if not message or not reply:
        return
    with _connect() as conn:
        conn.execute(
            "INSERT INTO chats (message, reply, lang, session_id, city) VALUES (?, ?, ?, ?, ?)",
            (str(message), str(reply), str(lang or "en"), session_id, city),
        )
        conn.commit()


def get_history(session_id=None, limit=50):
    """Return recent chat turns (oldest first) for a session."""
    limit = max(1, min(int(limit or 50), 200))
    with _connect() as conn:
        if session_id:
            rows = conn.execute(
                """
                SELECT id, message, reply, lang, city, created
                FROM chats
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, message, reply, lang, city, created
                FROM chats
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in reversed(rows)]


def clear_history(session_id=None):
    """Delete saved chat history for a session (or all if omitted)."""
    with _connect() as conn:
        if session_id:
            conn.execute("DELETE FROM chats WHERE session_id = ?", (session_id,))
        else:
            conn.execute("DELETE FROM chats")
        conn.commit()
