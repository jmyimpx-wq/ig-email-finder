
import sqlite3
from typing import Optional

class Db:
    def __init__(self, path: str = "log.db"):
        self.path = path

    def _conn(self):
        return sqlite3.connect(self.path, check_same_thread=False)

    def init(self):
        con = self._conn()
        try:
            cur = con.cursor()
            cur.execute("""
            CREATE TABLE IF NOT EXISTS processed_usernames(
                username TEXT PRIMARY KEY,
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
            cur.execute("""
            CREATE TABLE IF NOT EXISTS emails(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                website TEXT,
                email TEXT,
                found_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(username, email)
            )
            """)
            con.commit()
        finally:
            con.close()

    def is_username_processed(self, username: str) -> bool:
        con = self._conn()
        try:
            cur = con.cursor()
            cur.execute("SELECT 1 FROM processed_usernames WHERE username=?", (username,))
            return cur.fetchone() is not None
        finally:
            con.close()

    def mark_username_processed(self, username: str):
        con = self._conn()
        try:
            cur = con.cursor()
            cur.execute("INSERT OR IGNORE INTO processed_usernames(username) VALUES(?)", (username,))
            con.commit()
        finally:
            con.close()

    def insert_email(self, username: str, website: str, email: str) -> bool:
        con = self._conn()
        try:
            cur = con.cursor()
            try:
                cur.execute(
                    "INSERT INTO emails(username, website, email) VALUES(?,?,?)",
                    (username, website, email),
                )
                con.commit()
                return True
            except sqlite3.IntegrityError:
                return False
        finally:
            con.close()
