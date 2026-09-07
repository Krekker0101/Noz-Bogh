from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import openpyxl

from .database import Database, hash_password, now_iso, verify_password
from .menu_data import category_hint, russian_name


PRICE_SCALE = 10_000_000
MONEY_SCALE = Decimal("100")
SERVICE_POINT_IDS = {"takeaway": -1, "delivery": -2}
JOB_ROLES = ("ADMIN", "CLEANER", "DISHWASHER", "COOK", "WAITER")
DEFAULT_DAILY_RATE_MINOR = {
    "ADMIN": 0, "CLEANER": 7000, "DISHWASHER": 6000, "COOK": 10000, "WAITER": 0,
}


def job_role_label(language: str, role: str) -> str:
    labels = {
        "ru": {"ADMIN": "Администратор", "CLEANER": "Уборщица", "DISHWASHER": "Посудомойщица",
               "COOK": "Повар", "WAITER": "Официант"},
        "tj": {"ADMIN": "Маъмур", "CLEANER": "Фаррош", "DISHWASHER": "Зарфшӯй",
               "COOK": "Ошпаз", "WAITER": "Пешхизмат"},
    }
    return labels.get(language, labels["ru"]).get(role, role)


def decimal_value(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError(f"Некорректное число: {value}") from error


def price_to_scaled(value: Any) -> int:
    price = decimal_value(value)
    if price < 0:
        raise ValueError("Цена не может быть отрицательной")
    return int((price * PRICE_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def scaled_to_decimal(value: int) -> Decimal:
    return Decimal(value) / PRICE_SCALE


def line_total_minor(unit_price_scaled: int, quantity: Any) -> int:
    qty = decimal_value(quantity)
    if qty <= 0:
        raise ValueError("Количество должно быть больше нуля")
    amount = scaled_to_decimal(unit_price_scaled) * qty * MONEY_SCALE
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def money(value_minor: int) -> str:
    return f"{Decimal(value_minor) / MONEY_SCALE:.2f}"


def price_text(value_scaled: int) -> str:
    value = scaled_to_decimal(value_scaled)
    text = format(value.normalize(), "f")
    return text if "." in text else f"{text}.00"


class PosService:
    def __init__(self, database: Database) -> None:
        self.db = database

    def setting(self, key: str, default: str = "") -> str:
        with self.db.read() as connection:
            row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row[0] if row else default

    def save_settings(self, language: str, service_pct: Any, admin_id: int) -> None:
        if language not in {"tj", "ru"}:
            raise ValueError("Unsupported language")
        percentage = decimal_value(service_pct)
        if not Decimal("0") <= percentage <= Decimal("100"):
            raise ValueError("Процент должен быть от 0 до 100")
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO settings(key, value) VALUES ('language', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (language,),
            )
            connection.execute(
                "INSERT INTO settings(key, value) VALUES ('service_pct', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (format(percentage.normalize(), "f"),),
            )
            self._audit(connection, admin_id, "settings.update", "settings", None, None)

    def import_excel(self, path: Path, admin_id: int | None = None) -> dict[str, int]:
        workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
        if "База" not in workbook.sheetnames:
            raise ValueError("Лист «База» не найден")
        worksheet = workbook["База"]
        rows: list[tuple[int, str, str, int]] = []
        for values in worksheet.iter_rows(min_row=3, values_only=True):
            source_number, raw_name, raw_unit, raw_price = values[:4]
            if not raw_name or raw_price is None:
                continue
            name = str(raw_name).strip()
            unit = str(raw_unit or "порс").strip()
            if unit not in {"порс", "шт", "гр"}:
                unit = "порс"
            number = int(source_number) if source_number is not None else len(rows) + 1
            rows.append((number, name, unit, price_to_scaled(raw_price)))

        added = updated = 0
        timestamp = now_iso()
        with self.db.transaction() as connection:
            categories = {
                row["sort_order"]: row["id"]
                for row in connection.execute("SELECT id, sort_order FROM categories")
            }
            fallback_category = categories.get(999)
            if fallback_category is None:
                raise ValueError("Категория «Без категории» не найдена")
            for number, name, unit, scaled_price in rows:
                existing = connection.execute(
                    "SELECT id FROM menu_items WHERE source_number = ?", (number,)
                ).fetchone()
                category_id = categories.get(category_hint(name), fallback_category)
                translated = russian_name(name)
                if existing:
                    connection.execute(
                        """UPDATE menu_items SET name_tj = ?, name_ru = ?, unit = ?,
                           unit_price_scaled = ?, category_id = ?, updated_at = ? WHERE id = ?""",
                        (name, translated, unit, scaled_price, category_id, timestamp, existing[0]),
                    )
                    updated += 1
                else:
                    connection.execute(
                        """INSERT INTO menu_items
                           (source_number, name_tj, name_ru, unit, unit_price_scaled,
                            category_id, is_active, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                        (number, name, translated, unit, scaled_price, category_id, timestamp, timestamp),
                    )
                    added += 1
            self._audit(
                connection,
                admin_id,
                "excel.import",
                "menu_items",
                None,
                {"file": Path(path).name, "added": added, "updated": updated},
            )
        workbook.close()
        return {"found": len(rows), "added": added, "updated": updated}

    def categories(self, active_only: bool = False) -> list[sqlite3.Row]:
        where = "WHERE is_active = 1" if active_only else ""
        with self.db.read() as connection:
            return connection.execute(
                f"SELECT * FROM categories {where} ORDER BY sort_order, id"
            ).fetchall()

    def save_category(
        self,
        category_id: int | None,
        name_tj: str,
        name_ru: str,
        active: bool,
        admin_id: int,
    ) -> int:
        name_tj, name_ru = name_tj.strip(), name_ru.strip()
        if not name_tj or not name_ru:
            raise ValueError("Обязательные поля не заполнены")
        with self.db.transaction() as connection:
            duplicate = connection.execute(
                """SELECT id FROM categories
                   WHERE (name_tj = ? COLLATE NOCASE OR name_ru = ? COLLATE NOCASE)
                     AND (? IS NULL OR id != ?)""",
                (name_tj, name_ru, category_id, category_id),
            ).fetchone()
            if duplicate:
                raise ValueError("Такая категория уже существует")
            if category_id is None:
                sort_order = connection.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) + 10 FROM categories"
                ).fetchone()[0]
                cursor = connection.execute(
                    "INSERT INTO categories(name_tj, name_ru, sort_order, is_active) VALUES (?, ?, ?, ?)",
                    (name_tj, name_ru, sort_order, int(active)),
                )
                category_id = cursor.lastrowid
                action = "category.create"
            else:
                connection.execute(
                    "UPDATE categories SET name_tj = ?, name_ru = ?, is_active = ? WHERE id = ?",
                    (name_tj, name_ru, int(active), category_id),
                )
                action = "category.update"
            self._audit(connection, admin_id, action, "category", category_id, None)
            return int(category_id)

    def menu_items(self, active_only: bool = False) -> list[sqlite3.Row]:
        where = "WHERE m.is_active = 1" if active_only else ""
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT m.*, c.name_tj AS category_tj, c.name_ru AS category_ru
                    FROM menu_items m LEFT JOIN categories c ON c.id = m.category_id
                    {where} ORDER BY m.is_pinned DESC, COALESCE(c.sort_order, 999), m.source_number, m.name_tj"""
            ).fetchall()

    def save_menu_item(
        self,
        item_id: int | None,
        name_tj: str,
        name_ru: str,
        unit: str,
        price: Any,
        category_id: int,
        active: bool,
        pinned: bool,
        admin_id: int,
    ) -> int:
        name_tj, name_ru = name_tj.strip(), name_ru.strip()
        if not name_tj or not name_ru or unit not in {"порс", "шт", "гр"}:
            raise ValueError("Обязательные поля не заполнены")
        scaled = price_to_scaled(price)
        timestamp = now_iso()
        with self.db.transaction() as connection:
            if item_id is None:
                cursor = connection.execute(
                    """INSERT INTO menu_items
                       (name_tj, name_ru, unit, unit_price_scaled, category_id,
                        is_active, is_pinned, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (name_tj, name_ru, unit, scaled, category_id, int(active), int(pinned), timestamp, timestamp),
                )
                item_id = cursor.lastrowid
                action = "menu.create"
            else:
                connection.execute(
                    """UPDATE menu_items SET name_tj = ?, name_ru = ?, unit = ?,
                       unit_price_scaled = ?, category_id = ?, is_active = ?, is_pinned = ?, updated_at = ?
                       WHERE id = ?""",
                    (name_tj, name_ru, unit, scaled, category_id, int(active), int(pinned), timestamp, item_id),
                )
                action = "menu.update"
            self._audit(connection, admin_id, action, "menu_item", item_id, None)
        return int(item_id)

    def tables(self, active_only: bool = True) -> list[sqlite3.Row]:
        where = "WHERE t.id > 0 AND t.is_active = 1" if active_only else "WHERE t.id > 0"
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT t.*, o.id AS order_id, o.total_minor, o.waiter_id, o.waiter_name,
                           CASE WHEN o.id IS NOT NULL
                                  AND EXISTS (
                                      SELECT 1 FROM order_items ready_item
                                      WHERE ready_item.order_id = o.id
                                  )
                                  AND NOT EXISTS (
                                      SELECT 1 FROM order_items unfinished_item
                                      WHERE unfinished_item.order_id = o.id
                                        AND unfinished_item.kitchen_status != 'ready'
                                  )
                                THEN 1 ELSE 0 END AS is_ready
                    FROM dining_tables t
                    LEFT JOIN orders o ON o.table_id = t.id AND o.status = 'open'
                    {where} ORDER BY t.sort_order, t.id"""
            ).fetchall()

    def reservations(self, day: date | None = None) -> list[sqlite3.Row]:
        parameters: list[Any] = []
        where = "r.status = 'confirmed'"
        if day:
            day_start = datetime.combine(day, datetime.min.time()).isoformat(timespec="minutes")
            day_end = datetime.combine(day + timedelta(days=1), datetime.min.time()).isoformat(timespec="minutes")
            where += " AND r.start_at < ? AND r.end_at > ?"
            parameters.extend((day_end, day_start))
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT r.*, t.name_tj, t.name_ru FROM reservations r
                    JOIN dining_tables t ON t.id = r.table_id
                    WHERE {where} ORDER BY r.start_at, r.table_id""", parameters
            ).fetchall()

    def reserve_table(
        self, table_id: int, start_at: str, end_at: str,
        guest_name: str, guest_phone: str = "", notes: str = "",
    ) -> int:
        guest_name, guest_phone, notes = guest_name.strip(), guest_phone.strip(), notes.strip()
        try:
            start = datetime.fromisoformat(start_at)
            end = datetime.fromisoformat(end_at)
        except ValueError as error:
            raise ValueError("Укажите корректные дату и время бронирования") from error
        if not guest_name:
            raise ValueError("Укажите имя гостя")
        if end <= start:
            raise ValueError("Время окончания должно быть позже времени начала")
        if start < datetime.now():
            raise ValueError("Нельзя создать бронирование в прошлом")
        with self.db.transaction() as connection:
            table = connection.execute(
                "SELECT id FROM dining_tables WHERE id = ? AND is_active = 1", (table_id,)
            ).fetchone()
            if not table:
                raise ValueError("Стол не найден")
            conflict = connection.execute(
                """SELECT 1 FROM reservations WHERE table_id = ? AND status = 'confirmed'
                   AND start_at < ? AND end_at > ? LIMIT 1""",
                (table_id, end.isoformat(timespec="minutes"), start.isoformat(timespec="minutes")),
            ).fetchone()
            if conflict:
                raise ValueError("Этот стол уже забронирован на выбранное время")
            active_order = connection.execute(
                """SELECT 1 FROM orders WHERE table_id = ? AND status = 'open'
                   AND order_type = 'dine_in' LIMIT 1""", (table_id,)
            ).fetchone()
            if active_order and start <= datetime.now() <= end:
                raise ValueError("Стол уже занят открытым заказом")
            cursor = connection.execute(
                """INSERT INTO reservations
                   (table_id, guest_name, guest_phone, start_at, end_at, notes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (table_id, guest_name, guest_phone, start.isoformat(timespec="minutes"),
                 end.isoformat(timespec="minutes"), notes, now_iso()),
            )
            return int(cursor.lastrowid)

    def cancel_reservation(self, reservation_id: int) -> None:
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE reservations SET status = 'cancelled' WHERE id = ? AND status = 'confirmed'",
                (reservation_id,),
            )

    def save_table(
        self, table_id: int | None, name_tj: str, name_ru: str, active: bool, admin_id: int
    ) -> int:
        if not name_tj.strip() or not name_ru.strip():
            raise ValueError("Обязательные поля не заполнены")
        with self.db.transaction() as connection:
            if table_id is None:
                order_value = connection.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM dining_tables"
                ).fetchone()[0]
                cursor = connection.execute(
                    "INSERT INTO dining_tables(name_tj, name_ru, sort_order, is_active) VALUES (?, ?, ?, ?)",
                    (name_tj.strip(), name_ru.strip(), order_value, int(active)),
                )
                table_id = cursor.lastrowid
                action = "table.create"
            else:
                connection.execute(
                    "UPDATE dining_tables SET name_tj = ?, name_ru = ?, is_active = ? WHERE id = ?",
                    (name_tj.strip(), name_ru.strip(), int(active), table_id),
                )
                action = "table.update"
            self._audit(connection, admin_id, action, "dining_table", table_id, None)
        return int(table_id)

    def open_order(self, table_id: int, waiter_id: int | None = None) -> int:
        with self.db.transaction() as connection:
            row = connection.execute(
                "SELECT id FROM orders WHERE table_id = ? AND status = 'open'", (table_id,)
            ).fetchone()
            if row:
                return int(row[0])
            table = connection.execute(
                "SELECT id FROM dining_tables WHERE id = ? AND is_active = 1", (table_id,)
            ).fetchone()
            if not table:
                raise ValueError("Стол не найден")
            now = datetime.now().isoformat(timespec="minutes")
            reservation = connection.execute(
                """SELECT guest_name, end_at FROM reservations
                   WHERE table_id = ? AND status = 'confirmed'
                     AND start_at <= ? AND end_at > ? LIMIT 1""",
                (table_id, now, now),
            ).fetchone()
            if reservation:
                raise ValueError(f"Стол забронирован до {reservation['end_at'][11:16]} ({reservation['guest_name']})")
            waiter_name = ""
            if waiter_id is not None:
                waiter = connection.execute(
                    """SELECT id, username FROM admin_users
                       WHERE id = ? AND job_role = 'WAITER' AND is_active = 1""", (waiter_id,)
                ).fetchone()
                if not waiter:
                    raise ValueError("Выбранный официант недоступен")
                waiter_name = waiter["username"]
            service_pct = self._setting_from(connection, "service_pct", "10")
            cursor = connection.execute(
                """INSERT INTO orders
                   (table_id, order_type, status, service_pct, waiter_id, waiter_name, opened_at)
                   VALUES (?, 'dine_in', 'open', ?, ?, ?, ?)""",
                (table_id, service_pct, waiter_id, waiter_name, now_iso()),
            )
            return int(cursor.lastrowid)

    def waiters(self) -> list[sqlite3.Row]:
        with self.db.read() as connection:
            return connection.execute(
                """SELECT id, username FROM admin_users
                   WHERE job_role = 'WAITER' AND is_active = 1 ORDER BY username"""
            ).fetchall()

    def assign_order_waiter(self, order_id: int, waiter_id: int) -> None:
        with self.db.transaction() as connection:
            self._require_open_order(connection, order_id)
            waiter = connection.execute(
                """SELECT id, username FROM admin_users
                   WHERE id = ? AND job_role = 'WAITER' AND is_active = 1""", (waiter_id,)
            ).fetchone()
            if not waiter:
                raise ValueError("Выбранный официант недоступен")
            connection.execute(
                "UPDATE orders SET waiter_id = ?, waiter_name = ? WHERE id = ?",
                (waiter["id"], waiter["username"], order_id),
            )

    def open_external_order(
        self,
        order_type: str,
        customer_name: str = "",
        customer_phone: str = "",
        delivery_address: str = "",
        notes: str = "",
    ) -> int:
        if order_type not in SERVICE_POINT_IDS:
            raise ValueError("Некорректный тип заказа")
        customer_name = customer_name.strip()
        customer_phone = customer_phone.strip()
        delivery_address = delivery_address.strip()
        notes = notes.strip()
        if order_type == "delivery" and not delivery_address:
            raise ValueError("Для доставки укажите адрес")
        with self.db.transaction() as connection:
            cursor = connection.execute(
                """INSERT INTO orders
                   (table_id, order_type, customer_name, customer_phone, delivery_address,
                    notes, status, service_pct, opened_at)
                   VALUES (?, ?, ?, ?, ?, ?, 'open', '0', ?)""",
                (
                    SERVICE_POINT_IDS[order_type], order_type, customer_name, customer_phone,
                    delivery_address, notes, now_iso(),
                ),
            )
            return int(cursor.lastrowid)

    def external_orders(self) -> list[sqlite3.Row]:
        with self.db.read() as connection:
            return connection.execute(
                """SELECT o.*, t.name_tj AS table_tj, t.name_ru AS table_ru
                   FROM orders o JOIN dining_tables t ON t.id = o.table_id
                   WHERE o.status = 'open' AND o.order_type IN ('takeaway', 'delivery')
                   ORDER BY o.opened_at, o.id"""
            ).fetchall()

    def order_details(self, order_id: int) -> tuple[sqlite3.Row, list[sqlite3.Row]]:
        with self.db.read() as connection:
            order = connection.execute(
                """SELECT o.*, t.name_tj AS table_tj, t.name_ru AS table_ru
                   FROM orders o JOIN dining_tables t ON t.id = o.table_id WHERE o.id = ?""",
                (order_id,),
            ).fetchone()
            if not order:
                raise ValueError("Заказ не найден")
            items = connection.execute(
                "SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (order_id,)
            ).fetchall()
            return order, items

    def add_order_item(self, order_id: int, menu_item_id: int, quantity: Any) -> None:
        quantity_value = decimal_value(quantity)
        if quantity_value <= 0:
            raise ValueError("Количество должно быть больше нуля")
        with self.db.transaction() as connection:
            self._require_open_order(connection, order_id)
            item = connection.execute(
                "SELECT * FROM menu_items WHERE id = ? AND is_active = 1", (menu_item_id,)
            ).fetchone()
            if not item:
                raise ValueError("Блюдо недоступно")
            total_minor = line_total_minor(item["unit_price_scaled"], quantity_value)
            connection.execute(
                """INSERT INTO order_items
                   (order_id, menu_item_id, name_tj, name_ru, unit, unit_price_scaled,
                    quantity, line_total_minor, kitchen_status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
                (
                    order_id,
                    menu_item_id,
                    item["name_tj"],
                    item["name_ru"],
                    item["unit"],
                    item["unit_price_scaled"],
                    format(quantity_value.normalize(), "f"),
                    total_minor,
                    now_iso(),
                ),
            )
            self._recalculate(connection, order_id)

    def remove_order_item(self, item_id: int) -> None:
        with self.db.transaction() as connection:
            item = connection.execute(
                "SELECT order_id FROM order_items WHERE id = ?", (item_id,)
            ).fetchone()
            if not item:
                return
            self._require_open_order(connection, item["order_id"])
            connection.execute("DELETE FROM order_items WHERE id = ?", (item_id,))
            self._recalculate(connection, item["order_id"])

    def pay_order(self, order_id: int, payment_method: str) -> None:
        if payment_method not in {"cash", "card"}:
            raise ValueError("Некорректный способ оплаты")
        with self.db.transaction() as connection:
            self._require_open_order(connection, order_id)
            count = connection.execute(
                "SELECT COUNT(*) FROM order_items WHERE order_id = ?", (order_id,)
            ).fetchone()[0]
            if not count:
                raise ValueError("Нельзя оплатить пустой заказ")
            unfinished = connection.execute(
                "SELECT COUNT(*) FROM order_items WHERE order_id = ? AND kitchen_status != 'ready'",
                (order_id,),
            ).fetchone()[0]
            if unfinished:
                raise ValueError("Нельзя оплатить заказ: кухня ещё не отметила все блюда как готовые")
            self._recalculate(connection, order_id)
            connection.execute(
                """UPDATE orders SET status = 'paid', payment_method = ?, closed_at = ?
                   WHERE id = ?""",
                (payment_method, now_iso(), order_id),
            )

    def cancel_order(self, order_id: int) -> None:
        with self.db.transaction() as connection:
            self._require_open_order(connection, order_id)
            connection.execute(
                "UPDATE orders SET status = 'cancelled', closed_at = ? WHERE id = ?",
                (now_iso(), order_id),
            )

    def kitchen_items(self) -> list[sqlite3.Row]:
        with self.db.read() as connection:
            return connection.execute(
                """SELECT i.*, o.order_type, o.customer_name, o.customer_phone,
                          o.delivery_address, o.notes,
                          t.name_tj AS table_tj, t.name_ru AS table_ru
                   FROM order_items i
                   JOIN orders o ON o.id = i.order_id
                   JOIN dining_tables t ON t.id = o.table_id
                   WHERE o.status = 'open' AND i.kitchen_status != 'served'
                   ORDER BY CASE i.kitchen_status
                       WHEN 'ready' THEN 1 WHEN 'cooking' THEN 2 ELSE 3 END, i.created_at"""
            ).fetchall()

    def advance_kitchen_item(self, item_id: int) -> sqlite3.Row | None:
        # «Готово» — конечный кухонный статус. Карточку убирает только оплата заказа.
        next_status = {"pending": "cooking", "cooking": "ready"}
        with self.db.transaction() as connection:
            item = connection.execute(
                "SELECT order_id, kitchen_status FROM order_items WHERE id = ?", (item_id,)
            ).fetchone()
            if not item or item["kitchen_status"] not in next_status:
                return None
            new_status = next_status[item["kitchen_status"]]
            connection.execute(
                "UPDATE order_items SET kitchen_status = ? WHERE id = ?",
                (new_status, item_id),
            )
            if new_status != "ready":
                return None
            return connection.execute(
                """SELECT o.id, o.order_type,
                          t.name_tj AS table_tj, t.name_ru AS table_ru
                   FROM orders o
                   JOIN dining_tables t ON t.id = o.table_id
                   WHERE o.id = ? AND o.status = 'open'
                     AND EXISTS (
                         SELECT 1 FROM order_items ready_item
                         WHERE ready_item.order_id = o.id
                     )
                     AND NOT EXISTS (
                         SELECT 1 FROM order_items unfinished_item
                         WHERE unfinished_item.order_id = o.id
                           AND unfinished_item.kitchen_status != 'ready'
                     )""",
                (item["order_id"],),
            ).fetchone()

    @staticmethod
    def _period_start(period_days: int | None) -> str | None:
        if period_days is None or period_days <= 0:
            return None
        return (date.today() - timedelta(days=period_days - 1)).isoformat()

    def report_rows(
        self, period_days: int | None = None
    ) -> tuple[list[sqlite3.Row], dict[str, int]]:
        start_day = self._period_start(period_days)
        period_sql = " AND closed_at >= ?" if start_day else ""
        parameters = (start_day,) if start_day else ()
        with self.db.read() as connection:
            rows = connection.execute(
                f"""SELECT substr(closed_at, 1, 10) AS day, COUNT(*) AS orders_count,
                          SUM(subtotal_minor) AS subtotal_minor,
                          SUM(service_minor) AS service_minor,
                          SUM(total_minor) AS total_minor
                   FROM orders WHERE status = 'paid' {period_sql}
                   GROUP BY substr(closed_at, 1, 10) ORDER BY day DESC""",
                parameters,
            ).fetchall()
            totals = connection.execute(
                f"""SELECT COUNT(*) AS orders_count,
                          COALESCE(SUM(subtotal_minor), 0) AS subtotal_minor,
                          COALESCE(SUM(service_minor), 0) AS service_minor,
                          COALESCE(SUM(total_minor), 0) AS total_minor
                   FROM orders WHERE status = 'paid' {period_sql}""",
                parameters,
            ).fetchone()
            return rows, dict(totals)

    def report_table_rows(self, period_days: int | None = None) -> list[sqlite3.Row]:
        start_day = self._period_start(period_days)
        period_join = " AND o.closed_at >= ?" if start_day else ""
        parameters = (start_day,) if start_day else ()
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT t.id AS table_id, t.name_tj, t.name_ru,
                          COUNT(o.id) AS orders_count,
                          COALESCE(SUM(o.subtotal_minor), 0) AS subtotal_minor,
                          COALESCE(SUM(o.service_minor), 0) AS service_minor,
                          COALESCE(SUM(o.total_minor), 0) AS total_minor
                   FROM dining_tables t
                   LEFT JOIN orders o ON o.table_id = t.id AND o.status = 'paid'
                                      AND o.order_type = 'dine_in' {period_join}
                   WHERE t.id > 0
                   GROUP BY t.id, t.name_tj, t.name_ru, t.sort_order
                   HAVING COUNT(o.id) > 0
                   ORDER BY t.sort_order, t.id""",
                parameters,
            ).fetchall()

    def report_order_type_rows(self, period_days: int | None = None) -> list[sqlite3.Row]:
        start_day = self._period_start(period_days)
        period_sql = " AND closed_at >= ?" if start_day else ""
        parameters = (start_day,) if start_day else ()
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT order_type, COUNT(*) AS orders_count,
                          COALESCE(SUM(subtotal_minor), 0) AS subtotal_minor,
                          COALESCE(SUM(service_minor), 0) AS service_minor,
                          COALESCE(SUM(total_minor), 0) AS total_minor
                   FROM orders WHERE status = 'paid' {period_sql}
                   GROUP BY order_type
                   ORDER BY CASE order_type
                       WHEN 'dine_in' THEN 1 WHEN 'takeaway' THEN 2 ELSE 3 END""",
                parameters,
            ).fetchall()

    def report_orders(
        self,
        day: str | None = None,
        table_id: int | None = None,
        order_type: str | None = None,
        period_days: int | None = None,
        limit: int | None = None,
    ) -> list[sqlite3.Row]:
        parameters: list[Any] = []
        filters: list[str] = []
        if day:
            try:
                next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
            except ValueError:
                next_day = day + "\uffff"
            filters.append("o.closed_at >= ? AND o.closed_at < ?")
            parameters.extend((day, next_day))
        if table_id is not None:
            filters.append("o.table_id = ?")
            parameters.append(table_id)
        if order_type is not None:
            filters.append("o.order_type = ?")
            parameters.append(order_type)
        start_day = self._period_start(period_days)
        if start_day and not day:
            filters.append("o.closed_at >= ?")
            parameters.append(start_day)
        extra_filter = "" if not filters else "AND " + " AND ".join(filters)
        limit_sql = ""
        if limit is not None:
            limit_sql = " LIMIT ?"
            parameters.append(max(1, int(limit)))
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT o.id, o.order_type, o.customer_name, o.customer_phone,
                           o.delivery_address, o.notes,
                           o.opened_at, o.closed_at, o.payment_method,
                           o.subtotal_minor, o.service_minor, o.total_minor, o.waiter_id, o.waiter_name,
                           t.id AS table_id, t.name_tj AS table_tj, t.name_ru AS table_ru
                    FROM orders o
                    JOIN dining_tables t ON t.id = o.table_id
                    WHERE o.status = 'paid' {extra_filter}
                    ORDER BY o.closed_at DESC, o.id DESC {limit_sql}""",
                tuple(parameters),
            ).fetchall()

    def waiter_report_rows(self, period_days: int | None = None) -> list[sqlite3.Row]:
        start_day = self._period_start(period_days)
        where, parameters = "", []
        if start_day:
            where, parameters = "AND o.closed_at >= ?", [start_day]
        with self.db.read() as connection:
            return connection.execute(
                f"""SELECT o.waiter_id, o.waiter_name, COUNT(*) AS orders_count,
                           COUNT(DISTINCT o.table_id) AS tables_count,
                           COALESCE(SUM(o.total_minor), 0) AS revenue_minor,
                           CAST((COALESCE(SUM(o.total_minor), 0) * 7 + 50) / 100 AS INTEGER) AS wage_minor
                    FROM orders o
                    WHERE o.status = 'paid' AND o.order_type = 'dine_in'
                      AND o.waiter_id IS NOT NULL {where}
                    GROUP BY o.waiter_id, o.waiter_name
                    ORDER BY revenue_minor DESC, o.waiter_name COLLATE NOCASE""", parameters
            ).fetchall()

    def report_order_items(self, order_id: int) -> list[sqlite3.Row]:
        with self.db.read() as connection:
            return connection.execute(
                """SELECT i.name_tj, i.name_ru, i.quantity, i.unit,
                          i.unit_price_scaled, i.line_total_minor
                   FROM order_items i
                   JOIN orders o ON o.id = i.order_id
                   WHERE i.order_id = ? AND o.status = 'paid'
                   ORDER BY i.id""",
                (order_id,),
            ).fetchall()

    def today_summary(self) -> dict[str, int]:
        today = date.today().isoformat()
        with self.db.read() as connection:
            row = connection.execute(
                """SELECT COUNT(*) AS orders_count,
                          COALESCE(SUM(subtotal_minor), 0) AS subtotal_minor,
                          COALESCE(SUM(service_minor), 0) AS service_minor,
                          COALESCE(SUM(total_minor), 0) AS total_minor
                   FROM orders WHERE status = 'paid' AND substr(closed_at, 1, 10) = ?""",
                (today,),
            ).fetchone()
            return dict(row)

    def export_reports(
        self, path: Path, language: str, period_days: int | None = None
    ) -> Path:
        rows, totals = self.report_rows(period_days)
        table_rows = self.report_table_rows(period_days)
        type_rows = self.report_order_type_rows(period_days)
        all_orders = self.report_orders(period_days=period_days)
        labels = {
            "tj": ["Сана", "Фармоишҳо", "Фурӯш", "Хизматрасонӣ", "Ҳамагӣ"],
            "ru": ["Дата", "Заказы", "Продажи", "Обслуживание", "Итого"],
        }[language if language in {"tj", "ru"} else "tj"]
        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Ҳисобот" if language == "tj" else "Отчёт"
        worksheet.append(labels)
        for row in rows:
            worksheet.append([
                row["day"], row["orders_count"], float(Decimal(row["subtotal_minor"]) / 100),
                float(Decimal(row["service_minor"]) / 100), float(Decimal(row["total_minor"]) / 100),
            ])
        worksheet.append([])
        worksheet.append([
            "Ҳамагӣ" if language == "tj" else "Всего", totals["orders_count"],
            float(Decimal(totals["subtotal_minor"]) / 100),
            float(Decimal(totals["service_minor"]) / 100),
            float(Decimal(totals["total_minor"]) / 100),
        ])
        for cell in worksheet[1]:
            cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
            cell.fill = openpyxl.styles.PatternFill("solid", fgColor="1F755E")
        for column in ("C", "D", "E"):
            for cell in worksheet[column][1:]:
                cell.number_format = "0.00"
        for column, width in {"A": 16, "B": 14, "C": 16, "D": 20, "E": 16}.items():
            worksheet.column_dimensions[column].width = width
        worksheet.freeze_panes = "A2"

        table_sheet = workbook.create_sheet("Мизҳо" if language == "tj" else "По столам")
        table_labels = {
            "tj": ["Миз", "Фармоишҳо", "Фурӯш", "Хизматрасонӣ", "Ҳамагӣ"],
            "ru": ["Стол", "Заказы", "Продажи", "Обслуживание", "Итого"],
        }[language if language in {"tj", "ru"} else "tj"]
        table_sheet.append(table_labels)
        for row in table_rows:
            table_sheet.append([
                row["name_tj"] if language == "tj" else row["name_ru"],
                row["orders_count"], float(Decimal(row["subtotal_minor"]) / 100),
                float(Decimal(row["service_minor"]) / 100), float(Decimal(row["total_minor"]) / 100),
            ])
        for cell in table_sheet[1]:
            cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
            cell.fill = openpyxl.styles.PatternFill("solid", fgColor="1F755E")
        for column in ("C", "D", "E"):
            for cell in table_sheet[column][1:]:
                cell.number_format = "0.00"
        for column, width in {"A": 22, "B": 14, "C": 16, "D": 20, "E": 16}.items():
            table_sheet.column_dimensions[column].width = width
        table_sheet.freeze_panes = "A2"
        table_sheet.auto_filter.ref = table_sheet.dimensions

        type_sheet = workbook.create_sheet("Навъҳо" if language == "tj" else "По типам")
        type_labels = {
            "tj": ["Навъи фармоиш", "Фармоишҳо", "Фурӯш", "Хизматрасонӣ", "Ҳамагӣ"],
            "ru": ["Тип заказа", "Заказы", "Продажи", "Обслуживание", "Итого"],
        }[language if language in {"tj", "ru"} else "tj"]
        type_names = {
            "tj": {"dine_in": "Дар толор", "takeaway": "Бо худ", "delivery": "Расонидан"},
            "ru": {"dine_in": "В зале", "takeaway": "С собой", "delivery": "Доставка"},
        }[language if language in {"tj", "ru"} else "tj"]
        type_sheet.append(type_labels)
        for row in type_rows:
            type_sheet.append([
                type_names.get(row["order_type"], row["order_type"]), row["orders_count"],
                float(Decimal(row["subtotal_minor"]) / 100),
                float(Decimal(row["service_minor"]) / 100),
                float(Decimal(row["total_minor"]) / 100),
            ])
        for cell in type_sheet[1]:
            cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
            cell.fill = openpyxl.styles.PatternFill("solid", fgColor="1F755E")
        for column in ("C", "D", "E"):
            for cell in type_sheet[column][1:]:
                cell.number_format = "0.00"
        for column, width in {"A": 24, "B": 14, "C": 16, "D": 20, "E": 16}.items():
            type_sheet.column_dimensions[column].width = width
        type_sheet.freeze_panes = "A2"
        type_sheet.auto_filter.ref = type_sheet.dimensions

        details_sheet = workbook.create_sheet(
            "Фармоишҳо" if language == "tj" else "Заказы"
        )
        detail_labels = {
            "tj": ["Навъ", "Миз", "Фармоиш №", "Муштарӣ", "Телефон", "Суроға", "Эзоҳ", "Кушода шуд", "Пардохт шуд", "Пардохт", "Фурӯш", "Хизматрасонӣ", "Ҳамагӣ"],
            "ru": ["Тип", "Стол", "Заказ №", "Клиент", "Телефон", "Адрес", "Комментарий", "Открыт", "Оплачен", "Оплата", "Продажи", "Обслуживание", "Итого"],
        }[language if language in {"tj", "ru"} else "tj"]
        details_sheet.append(detail_labels)
        payment_names = {
            "tj": {"cash": "Нақдӣ", "card": "Корт"},
            "ru": {"cash": "Наличные", "card": "Карта"},
        }[language if language in {"tj", "ru"} else "tj"]
        for order in all_orders:
            details_sheet.append([
                type_names.get(order["order_type"], order["order_type"]),
                order["table_tj"] if language == "tj" else order["table_ru"], order["id"],
                order["customer_name"], order["customer_phone"], order["delivery_address"], order["notes"],
                order["opened_at"], order["closed_at"], payment_names.get(order["payment_method"], "—"),
                float(Decimal(order["subtotal_minor"]) / 100),
                float(Decimal(order["service_minor"]) / 100),
                float(Decimal(order["total_minor"]) / 100),
            ])
        for cell in details_sheet[1]:
            cell.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
            cell.fill = openpyxl.styles.PatternFill("solid", fgColor="1F755E")
        for column in ("K", "L", "M"):
            for cell in details_sheet[column][1:]:
                cell.number_format = "0.00"
        for column, width in {
            "A": 18, "B": 18, "C": 12, "D": 20, "E": 18, "F": 30, "G": 26,
            "H": 25, "I": 25, "J": 16, "K": 16, "L": 20, "M": 16,
        }.items():
            details_sheet.column_dimensions[column].width = width
        details_sheet.freeze_panes = "A2"
        details_sheet.auto_filter.ref = details_sheet.dimensions

        destination = Path(path)
        if destination.suffix.lower() != ".xlsx":
            destination = destination.with_suffix(".xlsx")
        workbook.save(destination)
        workbook.close()
        return destination

    def authenticate(self, username: str, password: str) -> sqlite3.Row | None:
        with self.db.read() as connection:
            user = connection.execute(
                "SELECT * FROM admin_users WHERE username = ? COLLATE NOCASE AND is_active = 1",
                (username.strip(),),
            ).fetchone()
            if user and verify_password(password, user["password_salt"], user["password_hash"]):
                return user
            return None

    def admin_users(self) -> list[sqlite3.Row]:
        with self.db.read() as connection:
            return connection.execute(
                """SELECT id, username, job_role, daily_rate_minor, is_active, created_at, updated_at
                   FROM admin_users ORDER BY job_role, username"""
            ).fetchall()

    def save_admin_user(
        self,
        user_id: int | None,
        username: str,
        password: str,
        active: bool,
        acting_admin_id: int,
        job_role: str = "ADMIN",
    ) -> int:
        username = username.strip()
        job_role = job_role.upper()
        if job_role not in JOB_ROLES:
            raise ValueError("Некорректная роль сотрудника")
        if not username or (user_id is None and not password):
            raise ValueError("Обязательные поля не заполнены")
        timestamp = now_iso()
        try:
            with self.db.transaction() as connection:
                if not active or job_role != "ADMIN":
                    active_count = connection.execute(
                        "SELECT COUNT(*) FROM admin_users WHERE is_active = 1 AND job_role = 'ADMIN'"
                    ).fetchone()[0]
                    previous = user_id and connection.execute(
                        "SELECT is_active, job_role FROM admin_users WHERE id = ?", (user_id,)
                    ).fetchone()
                    if active_count <= 1 and previous and previous[0] and previous[1] == "ADMIN":
                        raise ValueError("Нельзя отключить последний активный аккаунт")
                if user_id is None:
                    salt, digest = hash_password(password)
                    cursor = connection.execute(
                        """INSERT INTO admin_users
                           (username, password_salt, password_hash, job_role, daily_rate_minor, is_active, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (username, salt, digest, job_role, DEFAULT_DAILY_RATE_MINOR[job_role], int(active), timestamp, timestamp),
                    )
                    user_id = cursor.lastrowid
                    action = "admin.create"
                elif password:
                    salt, digest = hash_password(password)
                    connection.execute(
                        """UPDATE admin_users SET username = ?, password_salt = ?, password_hash = ?,
                           job_role = ?, daily_rate_minor = ?, is_active = ?, updated_at = ? WHERE id = ?""",
                        (username, salt, digest, job_role, DEFAULT_DAILY_RATE_MINOR[job_role], int(active), timestamp, user_id),
                    )
                    action = "admin.credentials_update"
                else:
                    connection.execute(
                        """UPDATE admin_users SET username = ?, job_role = ?, daily_rate_minor = ?,
                           is_active = ?, updated_at = ? WHERE id = ?""",
                        (username, job_role, DEFAULT_DAILY_RATE_MINOR[job_role], int(active), timestamp, user_id),
                    )
                    action = "admin.update"
                self._audit(connection, acting_admin_id, action, "admin_user", user_id, None)
                return int(user_id)
        except sqlite3.IntegrityError as error:
            raise ValueError("Такой логин уже существует") from error

    @staticmethod
    def _setting_from(connection: sqlite3.Connection, key: str, default: str) -> str:
        row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    @staticmethod
    def _require_open_order(connection: sqlite3.Connection, order_id: int) -> sqlite3.Row:
        order = connection.execute(
            "SELECT * FROM orders WHERE id = ? AND status = 'open'", (order_id,)
        ).fetchone()
        if not order:
            raise ValueError("Заказ уже закрыт или не найден")
        return order

    @staticmethod
    def _recalculate(connection: sqlite3.Connection, order_id: int) -> None:
        order = connection.execute("SELECT service_pct FROM orders WHERE id = ?", (order_id,)).fetchone()
        subtotal = connection.execute(
            "SELECT COALESCE(SUM(line_total_minor), 0) FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchone()[0]
        service = int(
            (Decimal(subtotal) * Decimal(order[0]) / Decimal("100")).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        connection.execute(
            "UPDATE orders SET subtotal_minor = ?, service_minor = ?, total_minor = ? WHERE id = ?",
            (subtotal, service, subtotal + service, order_id),
        )

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        admin_id: int | None,
        action: str,
        entity_type: str,
        entity_id: int | None,
        details: dict[str, Any] | None,
    ) -> None:
        connection.execute(
            """INSERT INTO audit_log
               (admin_user_id, action, entity_type, entity_id, details, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (admin_id, action, entity_type, entity_id, json.dumps(details, ensure_ascii=False) if details else None, now_iso()),
        )
