from __future__ import annotations

import hashlib
import hmac
import os
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .config import BACKUP_DIR, DATABASE_PATH, ensure_directories


SCHEMA_VERSION = 6


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def hash_password(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return salt, digest


def verify_password(password: str, salt: bytes, expected: bytes) -> bool:
    _, actual = hash_password(password, salt)
    return hmac.compare_digest(actual, expected)


class Database:
    def __init__(self, path: Path = DATABASE_PATH) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        ensure_directories()
        with self.transaction() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    version INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS admin_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    job_role TEXT NOT NULL DEFAULT 'ADMIN',
                    daily_rate_minor INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name_tj TEXT NOT NULL,
                    name_ru TEXT NOT NULL,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
                );

                CREATE TABLE IF NOT EXISTS menu_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_number INTEGER,
                    name_tj TEXT NOT NULL,
                    name_ru TEXT NOT NULL,
                    unit TEXT NOT NULL CHECK (unit IN ('порс', 'шт', 'гр')),
                    unit_price_scaled INTEGER NOT NULL CHECK (unit_price_scaled >= 0),
                    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                    is_pinned INTEGER NOT NULL DEFAULT 0 CHECK (is_pinned IN (0, 1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_menu_source_number
                    ON menu_items(source_number) WHERE source_number IS NOT NULL;
                CREATE INDEX IF NOT EXISTS idx_menu_active ON menu_items(is_active, category_id, name_tj);

                CREATE TABLE IF NOT EXISTS dining_tables (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name_tj TEXT NOT NULL,
                    name_ru TEXT NOT NULL,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_id INTEGER NOT NULL REFERENCES dining_tables(id),
                    order_type TEXT NOT NULL DEFAULT 'dine_in'
                        CHECK (order_type IN ('dine_in', 'takeaway', 'delivery')),
                    customer_name TEXT NOT NULL DEFAULT '',
                    customer_phone TEXT NOT NULL DEFAULT '',
                    delivery_address TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'paid', 'cancelled')),
                    service_pct TEXT NOT NULL,
                    subtotal_minor INTEGER NOT NULL DEFAULT 0,
                    service_minor INTEGER NOT NULL DEFAULT 0,
                    total_minor INTEGER NOT NULL DEFAULT 0,
                    waiter_id INTEGER REFERENCES admin_users(id) ON DELETE SET NULL,
                    waiter_name TEXT NOT NULL DEFAULT '',
                    payment_method TEXT CHECK (payment_method IN ('cash', 'card') OR payment_method IS NULL),
                    opened_at TEXT NOT NULL,
                    closed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_orders_closed ON orders(status, closed_at);
                CREATE INDEX IF NOT EXISTS idx_orders_table_reporting
                    ON orders(table_id, status, closed_at);

                CREATE TABLE IF NOT EXISTS reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_id INTEGER NOT NULL REFERENCES dining_tables(id),
                    guest_name TEXT NOT NULL,
                    guest_phone TEXT NOT NULL DEFAULT '',
                    start_at TEXT NOT NULL,
                    end_at TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'confirmed'
                        CHECK (status IN ('confirmed', 'cancelled')),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_reservations_table_time
                    ON reservations(table_id, status, start_at, end_at);

                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE RESTRICT,
                    menu_item_id INTEGER REFERENCES menu_items(id) ON DELETE SET NULL,
                    name_tj TEXT NOT NULL,
                    name_ru TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    unit_price_scaled INTEGER NOT NULL,
                    quantity TEXT NOT NULL,
                    line_total_minor INTEGER NOT NULL,
                    kitchen_status TEXT NOT NULL DEFAULT 'pending'
                        CHECK (kitchen_status IN ('pending', 'cooking', 'ready', 'served')),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
                CREATE INDEX IF NOT EXISTS idx_order_items_kitchen ON order_items(kitchen_status, created_at);

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_user_id INTEGER REFERENCES admin_users(id) ON DELETE SET NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER,
                    details TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            # Миграция существующей локальной базы без потери заказов и меню.
            category_columns = {row[1] for row in connection.execute("PRAGMA table_info(categories)")}
            if "is_active" not in category_columns:
                connection.execute("ALTER TABLE categories ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
            menu_columns = {row[1] for row in connection.execute("PRAGMA table_info(menu_items)")}
            if "is_pinned" not in menu_columns:
                connection.execute("ALTER TABLE menu_items ADD COLUMN is_pinned INTEGER NOT NULL DEFAULT 0")
            order_columns = {row[1] for row in connection.execute("PRAGMA table_info(orders)")}
            for column, definition in (
                ("order_type", "TEXT NOT NULL DEFAULT 'dine_in'"),
                ("customer_name", "TEXT NOT NULL DEFAULT ''"),
                ("customer_phone", "TEXT NOT NULL DEFAULT ''"),
                ("delivery_address", "TEXT NOT NULL DEFAULT ''"),
                ("notes", "TEXT NOT NULL DEFAULT ''"),
            ):
                if column not in order_columns:
                    connection.execute(f"ALTER TABLE orders ADD COLUMN {column} {definition}")
            for column, definition in (
                ("waiter_id", "INTEGER REFERENCES admin_users(id) ON DELETE SET NULL"),
                ("waiter_name", "TEXT NOT NULL DEFAULT ''"),
            ):
                if column not in order_columns:
                    connection.execute(f"ALTER TABLE orders ADD COLUMN {column} {definition}")
            admin_columns = {row[1] for row in connection.execute("PRAGMA table_info(admin_users)")}
            if "job_role" not in admin_columns:
                connection.execute("ALTER TABLE admin_users ADD COLUMN job_role TEXT NOT NULL DEFAULT 'ADMIN'")
            if "daily_rate_minor" not in admin_columns:
                connection.execute("ALTER TABLE admin_users ADD COLUMN daily_rate_minor INTEGER NOT NULL DEFAULT 0")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_orders_waiter_reporting ON orders(waiter_id, status, closed_at)"
            )
            connection.execute("DROP INDEX IF EXISTS idx_one_open_order_per_table")
            connection.execute(
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_one_open_order_per_table
                   ON orders(table_id) WHERE status = 'open' AND order_type = 'dine_in'"""
            )
            if connection.execute("SELECT COUNT(*) FROM schema_meta").fetchone()[0] == 0:
                connection.execute("INSERT INTO schema_meta(version) VALUES (?)", (SCHEMA_VERSION,))
            else:
                connection.execute("UPDATE schema_meta SET version = ?", (SCHEMA_VERSION,))
            connection.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('language', 'tj')")
            connection.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('service_pct', '10')")
            self._create_default_admin(connection)
            self._create_default_categories(connection)
            self._ensure_drinks_category(connection)
            self._create_default_tables(connection)
            self._create_service_points(connection)

    @staticmethod
    def _create_default_admin(connection: sqlite3.Connection) -> None:
        if connection.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0]:
            return
        salt, digest = hash_password("admin")
        timestamp = now_iso()
        connection.execute(
            """INSERT INTO admin_users
               (username, password_salt, password_hash, is_active, created_at, updated_at)
               VALUES (?, ?, ?, 1, ?, ?)""",
            ("admin", salt, digest, timestamp, timestamp),
        )

    @staticmethod
    def _create_default_categories(connection: sqlite3.Connection) -> None:
        if connection.execute("SELECT COUNT(*) FROM categories").fetchone()[0]:
            return
        categories = [
            ("Таомҳои миллӣ", "Национальные блюда", 10),
            ("Таомҳои якум", "Первые блюда", 20),
            ("Таомҳои дуюм", "Вторые блюда", 30),
            ("Наҳорӣ", "Завтраки", 40),
            ("Фастфуд", "Фастфуд", 50),
            ("Иловаҳо", "Добавки", 60),
            ("Нӯшокиҳо", "Напитки", 70),
            ("Бе категория", "Без категории", 999),
        ]
        connection.executemany(
            "INSERT INTO categories(name_tj, name_ru, sort_order) VALUES (?, ?, ?)", categories
        )

    @staticmethod
    def _ensure_drinks_category(connection: sqlite3.Connection) -> None:
        """Add drinks to databases created before schema version 4."""
        existing = connection.execute(
            """SELECT id FROM categories
               WHERE name_tj = ? COLLATE NOCASE OR name_ru = ? COLLATE NOCASE""",
            ("Нӯшокиҳо", "Напитки"),
        ).fetchone()
        if not existing:
            connection.execute(
                """INSERT INTO categories(name_tj, name_ru, sort_order, is_active)
                   VALUES (?, ?, 70, 1)""",
                ("Нӯшокиҳо", "Напитки"),
            )

    @staticmethod
    def _create_default_tables(connection: sqlite3.Connection) -> None:
        if connection.execute("SELECT COUNT(*) FROM dining_tables").fetchone()[0]:
            return
        connection.executemany(
            "INSERT INTO dining_tables(name_tj, name_ru, sort_order) VALUES (?, ?, ?)",
            [(f"Мизи {number}", f"Стол {number}", number) for number in range(1, 13)],
        )

    @staticmethod
    def _create_service_points(connection: sqlite3.Connection) -> None:
        connection.executemany(
            """INSERT OR IGNORE INTO dining_tables
               (id, name_tj, name_ru, sort_order, is_active) VALUES (?, ?, ?, ?, 0)""",
            [(-1, "Бо худ", "С собой", -2), (-2, "Расонидан", "Доставка", -1)],
        )

    def backup(self) -> Path:
        ensure_directories()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = BACKUP_DIR / f"bogi_noz_{timestamp}.db"
        source = self.connect()
        target = sqlite3.connect(destination)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        return destination

    def integrity_check(self) -> bool:
        with self.read() as connection:
            return connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
