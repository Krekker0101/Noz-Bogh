from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.database import Database
from app.branding import save_custom_logo
from app.services import PosService, line_total_minor, price_to_scaled


ROOT = Path(__file__).resolve().parent.parent
EXCEL = ROOT / "Боғи ноз (2).xlsx"


class MoneyTests(unittest.TestCase):
    def test_excel_gram_price_rounds_to_sixteen_somoni(self) -> None:
        self.assertEqual(line_total_minor(price_to_scaled("0.0888888"), "180"), 1600)

    def test_custom_logo_is_normalized_to_square_png(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "branding" / "logo.png"
            save_custom_logo(ROOT / "assets" / "bogi_noz_photo.png", destination)
            from PySide6.QtGui import QImage
            image = QImage(str(destination))
            self.assertFalse(image.isNull())
            self.assertEqual((image.width(), image.height()), (512, 512))


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.temp.name) / "test.db")
        self.database.initialize()
        self.service = PosService(self.database)
        self.service.import_excel(EXCEL)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def item_id(self, source_number: int) -> int:
        return next(row["id"] for row in self.service.menu_items() if row["source_number"] == source_number)

    def _ready_and_pay(self, order_id: int, payment: str) -> None:
        with self.database.transaction() as connection:
            connection.execute("UPDATE order_items SET kitchen_status = 'ready' WHERE order_id = ?", (order_id,))
        self.service.pay_order(order_id, payment)

    def test_imports_exactly_54_menu_items_in_two_languages(self) -> None:
        rows = self.service.menu_items()
        self.assertEqual(len(rows), 54)
        self.assertTrue(all(row["name_tj"] and row["name_ru"] for row in rows))
        self.assertEqual(sum(row["unit"] == "гр" for row in rows), 1)

    def test_repeated_import_updates_without_duplicates(self) -> None:
        result = self.service.import_excel(EXCEL)
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["updated"], 54)
        self.assertEqual(len(self.service.menu_items()), 54)

    def test_categories_can_be_added_and_items_can_be_pinned(self) -> None:
        admin = self.service.authenticate("admin", "admin")
        category_id = self.service.save_category(
            None, "Шириниҳо", "Десерты", True, admin["id"]
        )
        item = next(row for row in self.service.menu_items() if row["source_number"] == 1)
        self.service.save_menu_item(
            item["id"], item["name_tj"], item["name_ru"], item["unit"],
            "15", category_id, True, True, admin["id"],
        )
        first = self.service.menu_items(active_only=True)[0]
        self.assertEqual(first["id"], item["id"])
        self.assertEqual(first["category_id"], category_id)
        self.assertEqual(first["is_pinned"], 1)

    def test_drinks_category_exists_in_both_languages(self) -> None:
        drinks = next(row for row in self.service.categories() if row["name_ru"] == "Напитки")
        self.assertEqual(drinks["name_tj"], "Нӯшокиҳо")
        self.assertEqual(drinks["sort_order"], 70)
        self.assertEqual(drinks["is_active"], 1)

    def test_drinks_category_is_added_to_an_existing_database(self) -> None:
        with self.database.transaction() as connection:
            connection.execute("DELETE FROM categories WHERE name_ru = 'Напитки'")
        self.database.initialize()
        names = {(row["name_tj"], row["name_ru"]) for row in self.service.categories()}
        self.assertIn(("Нӯшокиҳо", "Напитки"), names)

    def test_excel_sample_order_is_61_60(self) -> None:
        order_id = self.service.open_order(1)
        self.service.add_order_item(order_id, self.item_id(1), "2")
        self.service.add_order_item(order_id, self.item_id(30), "180")
        self.service.add_order_item(order_id, self.item_id(22), "4")
        order, _ = self.service.order_details(order_id)
        self.assertEqual(order["subtotal_minor"], 5600)
        self.assertEqual(order["service_minor"], 560)
        self.assertEqual(order["total_minor"], 6160)

    def test_paid_order_appears_in_reports_immediately(self) -> None:
        order_id = self.service.open_order(1)
        self.service.add_order_item(order_id, self.item_id(1), "2")
        self._ready_and_pay(order_id, "cash")
        rows, totals = self.service.report_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(totals["orders_count"], 1)
        self.assertEqual(totals["total_minor"], 3300)

    def test_report_period_filters_dashboard_details_and_export(self) -> None:
        old_order = self.service.open_order(1)
        self.service.add_order_item(old_order, self.item_id(1), "1")
        self._ready_and_pay(old_order, "cash")
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE orders SET closed_at = ? WHERE id = ?",
                ("2000-01-01T10:00:00", old_order),
            )

        current_order = self.service.open_order(2)
        self.service.add_order_item(current_order, self.item_id(1), "2")
        self._ready_and_pay(current_order, "card")

        rows, totals = self.service.report_rows(period_days=7)
        self.assertEqual(len(rows), 1)
        self.assertEqual(totals["orders_count"], 1)
        self.assertEqual(self.service.report_table_rows(period_days=7)[0]["table_id"], 2)
        self.assertEqual(len(self.service.report_order_type_rows(period_days=7)), 1)
        recent = self.service.report_orders(period_days=7, limit=1)
        self.assertEqual([row["id"] for row in recent], [current_order])

        destination = Path(self.temp.name) / "period-report.xlsx"
        self.service.export_reports(destination, "ru", period_days=7)
        import openpyxl
        workbook = openpyxl.load_workbook(destination, read_only=True)
        self.assertEqual(workbook["Заказы"].max_row, 2)
        self.assertEqual(workbook["Заказы"].cell(2, 3).value, current_order)
        workbook.close()

    def test_report_order_details_include_time_table_and_items(self) -> None:
        order_id = self.service.open_order(1)
        self.service.add_order_item(order_id, self.item_id(1), "2")
        self._ready_and_pay(order_id, "card")
        orders = self.service.report_orders()
        self.assertEqual(orders[0]["id"], order_id)
        self.assertTrue(orders[0]["opened_at"])
        self.assertTrue(orders[0]["closed_at"])
        self.assertEqual(orders[0]["payment_method"], "card")
        items = self.service.report_order_items(order_id)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["name_tj"], "Биринҷова")

    def test_reports_are_aggregated_by_table(self) -> None:
        self.assertEqual(self.service.report_table_rows(), [])
        first_order = self.service.open_order(1)
        self.service.add_order_item(first_order, self.item_id(1), "1")
        self._ready_and_pay(first_order, "cash")
        second_order = self.service.open_order(2)
        self.service.add_order_item(second_order, self.item_id(1), "2")
        self._ready_and_pay(second_order, "card")
        rows = self.service.report_table_rows()
        self.assertEqual(len(rows), 2)
        table_one = next(row for row in rows if row["table_id"] == 1)
        table_two = next(row for row in rows if row["table_id"] == 2)
        self.assertEqual((table_one["orders_count"], table_one["total_minor"]), (1, 1650))
        self.assertEqual((table_two["orders_count"], table_two["total_minor"]), (1, 3300))
        self.assertEqual(len(self.service.report_orders(table_id=2)), 1)

    def test_kitchen_stops_at_ready_until_payment(self) -> None:
        order_id = self.service.open_order(1)
        self.service.add_order_item(order_id, self.item_id(1), "1")
        item_id = self.service.kitchen_items()[0]["id"]
        self.service.advance_kitchen_item(item_id)
        self.service.advance_kitchen_item(item_id)
        self.service.advance_kitchen_item(item_id)
        self.assertEqual(self.service.kitchen_items()[0]["kitchen_status"], "ready")
        self.service.pay_order(order_id, "cash")
        self.assertEqual(self.service.kitchen_items(), [])

    def test_table_becomes_ready_only_after_every_item_is_ready(self) -> None:
        order_id = self.service.open_order(1)
        self.service.add_order_item(order_id, self.item_id(1), "1")
        self.service.add_order_item(order_id, self.item_id(2), "1")
        first_id, second_id = [row["id"] for row in self.service.kitchen_items()]

        self.assertEqual(self.service.tables()[0]["is_ready"], 0)
        self.service.advance_kitchen_item(first_id)
        self.assertIsNone(self.service.advance_kitchen_item(first_id))
        self.assertEqual(self.service.tables()[0]["is_ready"], 0)

        self.service.advance_kitchen_item(second_id)
        completed = self.service.advance_kitchen_item(second_id)
        self.assertIsNotNone(completed)
        self.assertEqual(completed["id"], order_id)
        self.assertEqual(self.service.tables()[0]["is_ready"], 1)

    def test_takeaway_and_delivery_orders_work_concurrently(self) -> None:
        takeaway_one = self.service.open_external_order("takeaway", "Фарид", "+992100000001")
        takeaway_two = self.service.open_external_order("takeaway", "Меҳрубон", "+992100000002")
        delivery = self.service.open_external_order(
            "delivery", "Зуҳро", "+992100000003", "к. Рӯдакӣ 10", "Занги дарро пахш кунед"
        )
        self.assertEqual(len(self.service.external_orders()), 3)
        self.assertEqual(len({takeaway_one, takeaway_two, delivery}), 3)
        for order_id in (takeaway_one, takeaway_two, delivery):
            self.service.add_order_item(order_id, self.item_id(1), "1")
        order, _ = self.service.order_details(delivery)
        self.assertEqual(order["order_type"], "delivery")
        self.assertEqual(order["delivery_address"], "к. Рӯдакӣ 10")
        self.assertEqual(order["service_pct"], "0")
        self.assertEqual(order["service_minor"], 0)
        kitchen = self.service.kitchen_items()
        self.assertEqual({row["order_type"] for row in kitchen}, {"takeaway", "delivery"})

    def test_external_orders_are_reported_by_type_not_as_tables(self) -> None:
        order_id = self.service.open_external_order(
            "delivery", "Саид", "+992900000000", "хиёбони Исмоили Сомонӣ 1"
        )
        self.service.add_order_item(order_id, self.item_id(1), "1")
        self._ready_and_pay(order_id, "card")
        self.assertEqual(self.service.report_table_rows(), [])
        type_rows = self.service.report_order_type_rows()
        self.assertEqual(len(type_rows), 1)
        self.assertEqual(type_rows[0]["order_type"], "delivery")
        self.assertEqual(type_rows[0]["orders_count"], 1)
        reported = self.service.report_orders(order_type="delivery")
        self.assertEqual(reported[0]["customer_name"], "Саид")
        self.assertEqual(reported[0]["delivery_address"], "хиёбони Исмоили Сомонӣ 1")

    def test_delivery_requires_an_address(self) -> None:
        with self.assertRaises(ValueError):
            self.service.open_external_order("delivery", "Муштарӣ", "+992900000000")

    def test_external_order_can_be_cancelled(self) -> None:
        order_id = self.service.open_external_order("takeaway", "Муштарӣ")
        self.service.add_order_item(order_id, self.item_id(1), "1")
        self.service.cancel_order(order_id)
        self.assertEqual(self.service.external_orders(), [])
        self.assertEqual(self.service.kitchen_items(), [])
        self.assertEqual(self.service.report_orders(), [])

    def test_admin_can_change_own_login_and_password(self) -> None:
        user = self.service.authenticate("admin", "admin")
        self.assertIsNotNone(user)
        self.service.save_admin_user(user["id"], "manager", "secure-password", True, user["id"])
        self.assertIsNone(self.service.authenticate("admin", "admin"))
        self.assertIsNotNone(self.service.authenticate("manager", "secure-password"))

    def test_second_admin_can_be_created(self) -> None:
        user = self.service.authenticate("admin", "admin")
        new_id = self.service.save_admin_user(None, "owner", "owner-password", True, user["id"])
        self.assertGreater(new_id, 0)
        self.assertIsNotNone(self.service.authenticate("owner", "owner-password"))

    def test_last_active_admin_cannot_be_disabled(self) -> None:
        user = self.service.authenticate("admin", "admin")
        with self.assertRaises(ValueError):
            self.service.save_admin_user(user["id"], "admin", "", False, user["id"])

    def test_waiter_role_assignment_and_seven_percent_report(self) -> None:
        admin = self.service.authenticate("admin", "admin")
        waiter_id = self.service.save_admin_user(
            None, "waiter-a", "waiter-password", True, admin["id"], job_role="WAITER"
        )
        self.service.save_admin_user(
            None, "cook-a", "cook-password", True, admin["id"], job_role="COOK"
        )
        self.assertEqual([row["id"] for row in self.service.waiters()], [waiter_id])

        order_id = self.service.open_order(1, waiter_id)
        self.service.add_order_item(order_id, self.item_id(1), "1")
        with self.database.transaction() as connection:
            connection.execute("UPDATE order_items SET kitchen_status = 'ready' WHERE order_id = ?", (order_id,))
        self.service.pay_order(order_id, "cash")

        order, _ = self.service.order_details(order_id)
        self.assertEqual((order["waiter_id"], order["waiter_name"]), (waiter_id, "waiter-a"))
        report = self.service.waiter_report_rows()
        self.assertEqual((report[0]["orders_count"], report[0]["tables_count"]), (1, 1))
        self.assertEqual((report[0]["revenue_minor"], report[0]["wage_minor"]), (1650, 116))

    def test_database_integrity(self) -> None:
        self.assertTrue(self.database.integrity_check())

    def test_report_export_is_valid_excel(self) -> None:
        order_id = self.service.open_order(1)
        self.service.add_order_item(order_id, self.item_id(1), "1")
        self._ready_and_pay(order_id, "cash")
        destination = Path(self.temp.name) / "report.xlsx"
        self.service.export_reports(destination, "tj")
        self.assertTrue(destination.exists())
        import openpyxl
        workbook = openpyxl.load_workbook(destination, read_only=True)
        self.assertEqual(workbook.active.cell(1, 1).value, "Сана")
        self.assertIn("Мизҳо", workbook.sheetnames)
        self.assertIn("Навъҳо", workbook.sheetnames)
        self.assertIn("Фармоишҳо", workbook.sheetnames)
        self.assertEqual(workbook["Мизҳо"].cell(2, 2).value, 1)
        self.assertEqual(workbook["Навъҳо"].cell(2, 1).value, "Дар толор")
        self.assertEqual(workbook["Фармоишҳо"].cell(2, 3).value, order_id)
        workbook.close()

    def test_delivery_details_are_exported_to_excel(self) -> None:
        order_id = self.service.open_external_order(
            "delivery", "Мадина", "+992901112233", "Душанбе, Рӯдакӣ 20", "Ошёнаи 2"
        )
        self.service.add_order_item(order_id, self.item_id(1), "1")
        self._ready_and_pay(order_id, "cash")
        destination = Path(self.temp.name) / "delivery-report.xlsx"
        self.service.export_reports(destination, "tj")
        import openpyxl
        workbook = openpyxl.load_workbook(destination, read_only=True)
        detail = workbook["Фармоишҳо"]
        self.assertEqual(detail.cell(2, 1).value, "Расонидан")
        self.assertEqual(detail.cell(2, 4).value, "Мадина")
        self.assertEqual(detail.cell(2, 5).value, "+992901112233")
        self.assertEqual(detail.cell(2, 6).value, "Душанбе, Рӯдакӣ 20")
        self.assertEqual(detail.cell(2, 7).value, "Ошёнаи 2")
        workbook.close()


if __name__ == "__main__":
    unittest.main()
