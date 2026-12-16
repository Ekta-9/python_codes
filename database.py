"""All the SQLite code for the banking app lives in this file."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "bank.db"


class Database:
    def __init__(self, path=DB_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None lets us start and end transactions ourselves
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row  # read columns by name
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.create_tables()

    def create_tables(self):
        #money is stored in paise (whole numbers) to avoid decimal rounding errors
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id              INTEGER PRIMARY KEY,
                username        TEXT UNIQUE NOT NULL,
                password_hash   BLOB NOT NULL,
                salt            BLOB NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until    REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS accounts (
                id      INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                type    TEXT NOT NULL,
                balance INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS transactions (
                id            INTEGER PRIMARY KEY,
                account_id    INTEGER NOT NULL REFERENCES accounts(id),
                kind          TEXT NOT NULL,
                amount        INTEGER NOT NULL,
                balance_after INTEGER NOT NULL,
                created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
        """)

    @contextmanager
    def transaction(self):
        """Save every change inside the block, or none of them if something fails."""
        self.conn.execute("BEGIN IMMEDIATE")  # stops other programs writing meanwhile
        try:
            yield
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    # The ? placeholders below protect against SQL injection

    # ---------- users ----------
    def add_user(self, username, password_hash, salt):
        self.conn.execute(
            "INSERT INTO users (username, password_hash, salt) VALUES (?, ?, ?)",
            (username, password_hash, salt))

    def get_user(self, username):
        return self.conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    def set_login_state(self, user_id, failed_attempts, locked_until):
        self.conn.execute(
            "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (failed_attempts, locked_until, user_id))

    def set_password(self, user_id, password_hash, salt):
        self.conn.execute(
            "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
            (password_hash, salt, user_id))

    # ---------- accounts ----------
    def add_account(self, user_id, account_type):
        cursor = self.conn.execute(
            "INSERT INTO accounts (user_id, type) VALUES (?, ?)",
            (user_id, account_type))
        return cursor.lastrowid

    def get_account(self, account_id):
        return self.conn.execute(
            "SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()

    def get_user_accounts(self, user_id):
        return self.conn.execute(
            "SELECT * FROM accounts WHERE user_id = ?", (user_id,)).fetchall()

    # ---------- transactions ----------
    def save_balance(self, account_id, balance, kind, amount):
        """Update the balance and write a history entry. Call inside transaction()."""
        self.conn.execute(
            "UPDATE accounts SET balance = ? WHERE id = ?", (balance, account_id))
        self.conn.execute(
            "INSERT INTO transactions (account_id, kind, amount, balance_after) "
            "VALUES (?, ?, ?, ?)", (account_id, kind, amount, balance))

    def get_history(self, account_id, limit=10):
        return self.conn.execute(
            "SELECT * FROM transactions WHERE account_id = ? ORDER BY id DESC LIMIT ?",
            (account_id, limit)).fetchall()

    def close(self):
        self.conn.close()
