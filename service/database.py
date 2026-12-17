import sqlite3
from pathlib import Path


class MessageDatabase:
    def __init__(self, db_path: str | Path) -> None:
        self.connection = sqlite3.connect(db_path, check_same_thread=False)
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id, id)"
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                full_name TEXT,
                phone TEXT,
                username TEXT,
                registered_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.connection.commit()

    def get_history(self, chat_id: int, limit: int = 12) -> list[tuple[str, str]]:
        return self.connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (chat_id, limit),
        ).fetchall()

    def save_message(self, chat_id: int, role: str, content: str) -> None:
        self.connection.execute(
            "INSERT INTO messages (chat_id, role, content) VALUES (?, ?, ?)",
            (chat_id, role, content),
        )
        self.connection.commit()

    def clear_history(self, chat_id: int) -> None:
        self.connection.execute(
            "DELETE FROM messages WHERE chat_id = ?",
            (chat_id,),
        )
        self.connection.commit()

    def is_registered(self, chat_id: int) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM users WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        return row is not None

    def get_user(self, chat_id: int) -> tuple[str, str, str] | None:
        return self.connection.execute(
            """
            SELECT full_name, phone, username
            FROM users
            WHERE chat_id = ?
            """,
            (chat_id,),
        ).fetchone()

    def get_history_count(self, chat_id: int) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) FROM messages WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        return int(row[0]) if row else 0

    def get_recent_messages(self, chat_id: int, limit: int = 5) -> list[tuple[str, str]]:
        return self.connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (chat_id, limit),
        ).fetchall()

    def register_user(
        self,
        chat_id: int,
        full_name: str,
        phone: str,
        username: str,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO users (chat_id, full_name, phone, username)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                full_name = excluded.full_name,
                phone = excluded.phone,
                username = excluded.username,
                registered_at = CURRENT_TIMESTAMP
            """,
            (chat_id, full_name, phone, username),
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()