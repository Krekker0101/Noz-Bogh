from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import QDate, QTime, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTimeEdit,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .i18n import error_text, tr
from .branding import active_logo_path, reset_custom_logo, save_custom_logo
from .services import JOB_ROLES, PosService, job_role_label, price_text


def display_timestamp(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d.%m.%Y  %H:%M:%S")
    except ValueError:
        return value


class ReservationDialog(QDialog):
    def __init__(self, language: str, tables, parent=None) -> None:
        super().__init__(parent)
        self.language = language
        self.setWindowTitle(tr(language, "new_reservation"))
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        title = QLabel(tr(language, "reservation_title"))
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        form = QFormLayout()
        self.table = QComboBox()
        for table in tables:
            name = table["name_tj"] if language == "tj" else table["name_ru"]
            self.table.addItem(name, table["id"])
        self.day = QDateEdit(QDate.currentDate())
        self.day.setCalendarPopup(True)
        self.day.setMinimumDate(QDate.currentDate())
        self.start = QTimeEdit(QTime(19, 0))
        self.end = QTimeEdit(QTime(21, 0))
        for field in (self.start, self.end):
            field.setDisplayFormat("HH:mm")
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr(language, "guest_name_hint"))
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("+992 ...")
        self.notes = QLineEdit()
        self.notes.setPlaceholderText(tr(language, "optional"))
        form.addRow(tr(language, "table"), self.table)
        form.addRow(tr(language, "reservation_date"), self.day)
        form.addRow(tr(language, "from_time"), self.start)
        form.addRow(tr(language, "to_time"), self.end)
        form.addRow(tr(language, "customer_name"), self.name)
        form.addRow(tr(language, "customer_phone"), self.phone)
        form.addRow(tr(language, "notes"), self.notes)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr(language, "reserve"))
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def values(self) -> tuple[int, str, str, str, str, str]:
        day = self.day.date().toPython()
        start = datetime.combine(day, self.start.time().toPython()).isoformat(timespec="minutes")
        end = datetime.combine(day, self.end.time().toPython()).isoformat(timespec="minutes")
        return self.table.currentData(), start, end, self.name.text(), self.phone.text(), self.notes.text()


class WaiterSelectionDialog(QDialog):
    def __init__(self, language: str, waiters, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(language, "select_waiter"))
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        title = QLabel(tr(language, "select_waiter"))
        title.setObjectName("PageTitle")
        hint = QLabel(tr(language, "select_waiter_hint"))
        hint.setObjectName("PageHint")
        hint.setWordWrap(True)
        self.waiter = QComboBox()
        for waiter in waiters:
            self.waiter.addItem(waiter["username"], waiter["id"])
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.waiter)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr(language, "assign_waiter"))
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def waiter_id(self) -> int:
        return int(self.waiter.currentData())


class NetworkDialog(QDialog):
    connected = Signal(str, str, str)
    def __init__(self, language: str, network, parent=None) -> None:
        super().__init__(parent)
        self.language, self.network = language, network
        self.setWindowTitle(tr(language, "network_title"))
        self.setMinimumSize(470, 360)
        layout = QVBoxLayout(self)
        title = QLabel(tr(language, "network_title"))
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        layout.addWidget(QLabel(f"{tr(language, 'device_name')}: {network.device_name}"))
        self.list = QListWidget()
        layout.addWidget(self.list)
        form = QFormLayout()
        self.username = QLineEdit("admin")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(tr(language, "owner_password"))
        form.addRow(tr(language, "owner_login"), self.username)
        form.addRow(tr(language, "owner_password"), self.password)
        layout.addLayout(form)
        row = QHBoxLayout()
        refresh = QPushButton(tr(language, "scan_devices"))
        connect = QPushButton(tr(language, "connect_device"))
        connect.clicked.connect(self.connect_selected)
        refresh.clicked.connect(self.refresh)
        row.addWidget(refresh)
        row.addWidget(connect)
        layout.addLayout(row)
        network.peers_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for peer in sorted(self.network.peers.values(), key=lambda item: item["name"].lower()):
            item = QListWidgetItem(f"{peer['name']}  ·  {peer['host']}")
            item.setData(Qt.ItemDataRole.UserRole, peer["id"])
            self.list.addItem(item)

    def connect_selected(self) -> None:
        item = self.list.currentItem()
        if item:
            peer_id = item.data(Qt.ItemDataRole.UserRole)
            self.connected.emit(peer_id, self.username.text(), self.password.text())
            self.accept()


class ExternalOrderDialog(QDialog):
    def __init__(self, language: str, order_type: str, parent=None) -> None:
        super().__init__(parent)
        self.language = language
        self.order_type = order_type
        self.setWindowTitle(tr(language, order_type))
        self.setMinimumWidth(460)
        root = QVBoxLayout(self)
        title = QLabel(tr(language, order_type))
        title.setObjectName("PageTitle")
        root.addWidget(title)
        form = QFormLayout()
        self.customer_name = QLineEdit()
        self.customer_name.setPlaceholderText(tr(language, "optional"))
        self.customer_phone = QLineEdit()
        self.customer_phone.setPlaceholderText(tr(language, "optional"))
        self.delivery_address = QLineEdit()
        if order_type != "delivery":
            self.delivery_address.setVisible(False)
        self.notes = QLineEdit()
        self.notes.setPlaceholderText(tr(language, "optional"))
        form.addRow(tr(language, "customer_name"), self.customer_name)
        form.addRow(tr(language, "customer_phone"), self.customer_phone)
        if order_type == "delivery":
            form.addRow(tr(language, "delivery_address"), self.delivery_address)
        form.addRow(tr(language, "notes"), self.notes)
        root.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr(language, "create_order"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr(language, "cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def values(self) -> tuple[str, str, str, str, str]:
        return (
            self.order_type,
            self.customer_name.text(),
            self.customer_phone.text(),
            self.delivery_address.text(),
            self.notes.text(),
        )


class OrderHistoryDialog(QDialog):
    def __init__(
        self,
        service: PosService,
        language: str,
        day: str | None = None,
        parent=None,
        *,
        table_id: int | None = None,
        table_name: str | None = None,
        order_type: str | None = None,
        period_days: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.language = language
        self.day = day
        self.setWindowTitle(tr(language, "order_history"))
        self.resize(960, 650)
        root = QVBoxLayout(self)
        suffixes = [value for value in (table_name, day) if value]
        title = QLabel(tr(language, "order_history") + (f" · {' · '.join(suffixes)}" if suffixes else ""))
        title.setObjectName("PageTitle")
        root.addWidget(title)

        self.orders = service.report_orders(
            day, table_id, order_type, period_days=period_days
        )
        self.orders_table = QTableWidget(0, 8)
        self.orders_table.setHorizontalHeaderLabels([
            "№", tr(language, "order_type"), tr(language, "table"),
            tr(language, "customer"),
            tr(language, "opened_time"), tr(language, "paid_time"),
            tr(language, "payment"), tr(language, "total"),
        ])
        self.orders_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.orders_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.orders_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.orders_table.verticalHeader().setVisible(False)
        self.orders_table.currentCellChanged.connect(self._order_selected)
        self.orders_table.setRowCount(len(self.orders))
        for row_index, order in enumerate(self.orders):
            payment = tr(language, order["payment_method"]) if order["payment_method"] else "—"
            customer = " · ".join(
                value for value in (
                    order["customer_name"], order["customer_phone"], order["delivery_address"]
                ) if value
            ) or "—"
            values = [
                order["id"], tr(language, order["order_type"]),
                order["table_tj"] if language == "tj" else order["table_ru"],
                customer,
                display_timestamp(order["opened_at"]), display_timestamp(order["closed_at"]),
                payment, f"{order['total_minor'] / 100:.2f}",
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, order["id"])
                self.orders_table.setItem(row_index, column, cell)
        self.orders_table.resizeColumnsToContents()
        self.orders_table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.orders_table, 3)

        contents_title = QLabel(tr(language, "contents"))
        contents_title.setObjectName("TableName")
        root.addWidget(contents_title)
        self.items_table = QTableWidget(0, 4)
        self.items_table.setHorizontalHeaderLabels([
            tr(language, "menu"), tr(language, "quantity"), tr(language, "price"), tr(language, "amount")
        ])
        self.items_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.items_table, 2)
        close_button = QPushButton(tr(language, "close"))
        close_button.setObjectName("SecondaryButton")
        close_button.clicked.connect(self.accept)
        root.addWidget(close_button, alignment=Qt.AlignmentFlag.AlignRight)
        if self.orders:
            self.orders_table.selectRow(0)
            self._load_items(self.orders[0]["id"])
        else:
            self.items_table.setRowCount(1)
            self.items_table.setItem(0, 0, QTableWidgetItem(tr(language, "no_orders")))

    def _order_selected(self, current_row: int, _current_column: int, _previous_row: int, _previous_column: int) -> None:
        if current_row < 0:
            return
        order_id = self.orders_table.item(current_row, 0).data(Qt.ItemDataRole.UserRole)
        self._load_items(order_id)

    def _load_items(self, order_id: int) -> None:
        items = self.service.report_order_items(order_id)
        self.items_table.setRowCount(len(items))
        for row_index, item in enumerate(items):
            values = [
                item["name_tj"] if self.language == "tj" else item["name_ru"],
                f"{item['quantity']} {item['unit']}", price_text(item["unit_price_scaled"]),
                f"{item['line_total_minor'] / 100:.2f}",
            ]
            for column, value in enumerate(values):
                self.items_table.setItem(row_index, column, QTableWidgetItem(str(value)))
        self.items_table.resizeColumnsToContents()
        self.items_table.horizontalHeader().setStretchLastSection(True)


class AdminLoginDialog(QDialog):
    def __init__(self, service: PosService, language: str, parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self.language = language
        self.user: sqlite3.Row | None = None
        self.setWindowTitle(tr(language, "admin_panel"))
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        title = QLabel(tr(language, "admin_panel"))
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        layout.addWidget(QLabel(tr(language, "admin_hint")))
        form = QFormLayout()
        self.username = QLineEdit()
        self.username.setPlaceholderText(tr(language, "login"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(tr(language, "password"))
        form.addRow(tr(language, "login"), self.username)
        form.addRow(tr(language, "password"), self.password)
        layout.addLayout(form)
        buttons = QDialogButtonBox()
        sign_in = buttons.addButton(tr(language, "sign_in"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr(language, "cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        sign_in.clicked.connect(self.try_login)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.password.returnPressed.connect(self.try_login)

    def try_login(self) -> None:
        self.user = self.service.authenticate(self.username.text(), self.password.text())
        if not self.user or self.user["job_role"] != "ADMIN":
            QMessageBox.warning(self, tr(self.language, "error"), tr(self.language, "invalid_login"))
            self.password.clear()
            self.password.setFocus()
            return
        self.accept()


class MenuItemDialog(QDialog):
    def __init__(self, language: str, categories, item=None, parent=None) -> None:
        super().__init__(parent)
        self.language = language
        self.setWindowTitle(tr(language, "edit_item" if item else "new_item"))
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.name_tj = QLineEdit(item["name_tj"] if item else "")
        self.name_ru = QLineEdit(item["name_ru"] if item else "")
        self.unit = QComboBox()
        self.unit.addItems(["порс", "шт", "гр"])
        if item:
            self.unit.setCurrentText(item["unit"])
        self.price = QDoubleSpinBox()
        self.price.setRange(0, 1_000_000)
        self.price.setDecimals(7)
        self.price.setValue(float(Decimal(item["unit_price_scaled"]) / 10_000_000) if item else 0)
        self.category = QComboBox()
        for category in categories:
            label = category["name_tj"] if language == "tj" else category["name_ru"]
            self.category.addItem(label, category["id"])
        if item:
            index = self.category.findData(item["category_id"])
            self.category.setCurrentIndex(max(index, 0))
        self.active = QCheckBox(tr(language, "active"))
        self.active.setChecked(bool(item["is_active"]) if item else True)
        self.pinned = QCheckBox(tr(language, "pinned"))
        self.pinned.setChecked(bool(item["is_pinned"]) if item else False)
        form.addRow(tr(language, "name_tj"), self.name_tj)
        form.addRow(tr(language, "name_ru"), self.name_ru)
        form.addRow(tr(language, "unit"), self.unit)
        form.addRow(tr(language, "price"), self.price)
        form.addRow(tr(language, "category"), self.category)
        form.addRow("", self.active)
        form.addRow("", self.pinned)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr(language, "save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr(language, "cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> tuple:
        return (
            self.name_tj.text(), self.name_ru.text(), self.unit.currentText(),
            str(self.price.value()), self.category.currentData(), self.active.isChecked(),
            self.pinned.isChecked(),
        )


class CategoryEditDialog(QDialog):
    def __init__(self, language: str, category=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(language, "edit_category" if category else "new_category"))
        self.setMinimumWidth(430)
        form = QFormLayout(self)
        self.name_tj = QLineEdit(category["name_tj"] if category else "")
        self.name_ru = QLineEdit(category["name_ru"] if category else "")
        self.active = QCheckBox(tr(language, "active"))
        self.active.setChecked(bool(category["is_active"]) if category else True)
        form.addRow(tr(language, "name_tj"), self.name_tj)
        form.addRow(tr(language, "name_ru"), self.name_ru)
        form.addRow("", self.active)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr(language, "save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr(language, "cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class TableEditDialog(QDialog):
    def __init__(self, language: str, table=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(language, "edit_table" if table else "new_table"))
        form = QFormLayout(self)
        self.name_tj = QLineEdit(table["name_tj"] if table else "")
        self.name_ru = QLineEdit(table["name_ru"] if table else "")
        self.active = QCheckBox(tr(language, "active"))
        self.active.setChecked(bool(table["is_active"]) if table else True)
        form.addRow(tr(language, "name_tj"), self.name_tj)
        form.addRow(tr(language, "name_ru"), self.name_ru)
        form.addRow("", self.active)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class AccountEditDialog(QDialog):
    def __init__(self, language: str, user=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(language, "edit_account" if user else "new_account"))
        form = QFormLayout(self)
        self.username = QLineEdit(user["username"] if user else "")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(tr(language, "leave_blank") if user else tr(language, "password"))
        self.role = QComboBox()
        for role in JOB_ROLES:
            self.role.addItem(job_role_label(language, role), role)
        self.role.setCurrentIndex(max(0, self.role.findData(user["job_role"] if user else "WAITER")))
        self.active = QCheckBox(tr(language, "active"))
        self.active.setChecked(bool(user["is_active"]) if user else True)
        form.addRow(tr(language, "username"), self.username)
        form.addRow(tr(language, "new_password" if user else "password"), self.password)
        form.addRow(tr(language, "employee_role"), self.role)
        form.addRow("", self.active)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class AdminPanelDialog(QDialog):
    def __init__(self, service: PosService, language: str, admin_user, changed_callback, parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self.language = language
        self.admin_id = int(admin_user["id"])
        self.changed_callback = changed_callback
        self.setWindowTitle(tr(language, "admin_panel"))
        self.resize(940, 650)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        title = QLabel(tr(language, "admin_panel"))
        title.setObjectName("PageTitle")
        top.addWidget(title)
        top.addStretch()
        top.addWidget(QLabel(f"{tr(language, 'login')}: {admin_user['username']}"))
        layout.addLayout(top)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._menu_tab(), tr(language, "menu_admin"))
        self.tabs.addTab(self._categories_tab(), tr(language, "categories"))
        self.tabs.addTab(self._tables_tab(), tr(language, "tables_admin"))
        self.tabs.addTab(self._accounts_tab(), tr(language, "accounts"))
        self.tabs.addTab(self._general_tab(), tr(language, "general"))
        layout.addWidget(self.tabs)
        close_button = QPushButton(tr(language, "close"))
        close_button.setObjectName("SecondaryButton")
        close_button.clicked.connect(self.accept)
        layout.addWidget(close_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.refresh_all()

    def _menu_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        buttons = QHBoxLayout()
        add = QPushButton(tr(self.language, "new_item"))
        edit = QPushButton(tr(self.language, "edit_item"))
        add.clicked.connect(lambda: self.edit_menu_item(None))
        edit.clicked.connect(self.edit_selected_menu)
        buttons.addWidget(add)
        buttons.addWidget(edit)
        self.account_role_filter = QComboBox()
        self.account_role_filter.addItem(tr(self.language, "all"), "")
        for role in JOB_ROLES:
            self.account_role_filter.addItem(job_role_label(self.language, role), role)
        self.account_role_filter.currentIndexChanged.connect(self._refresh_accounts)
        buttons.addWidget(self.account_role_filter)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.menu_table = QTableWidget(0, 7)
        self.menu_table.setHorizontalHeaderLabels([
            tr(self.language, "name_tj"), tr(self.language, "name_ru"), tr(self.language, "unit"),
            tr(self.language, "price"), tr(self.language, "category"), tr(self.language, "pinned"),
            tr(self.language, "active")
        ])
        self.menu_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.menu_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.menu_table.doubleClicked.connect(self.edit_selected_menu)
        self.menu_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.menu_table)
        return tab

    def _categories_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        buttons = QHBoxLayout()
        add = QPushButton(tr(self.language, "new_category"))
        edit = QPushButton(tr(self.language, "edit_category"))
        add.clicked.connect(lambda: self.edit_category(None))
        edit.clicked.connect(self.edit_selected_category)
        buttons.addWidget(add)
        buttons.addWidget(edit)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.categories_table = QTableWidget(0, 3)
        self.categories_table.setHorizontalHeaderLabels([
            tr(self.language, "name_tj"), tr(self.language, "name_ru"), tr(self.language, "active")
        ])
        self.categories_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.categories_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.categories_table.doubleClicked.connect(self.edit_selected_category)
        self.categories_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.categories_table)
        return tab

    def _tables_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        buttons = QHBoxLayout()
        add = QPushButton(tr(self.language, "new_table"))
        edit = QPushButton(tr(self.language, "edit_table"))
        add.clicked.connect(lambda: self.edit_table(None))
        edit.clicked.connect(self.edit_selected_table)
        buttons.addWidget(add)
        buttons.addWidget(edit)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.tables_table = QTableWidget(0, 3)
        self.tables_table.setHorizontalHeaderLabels([
            tr(self.language, "name_tj"), tr(self.language, "name_ru"), tr(self.language, "active")
        ])
        self.tables_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tables_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tables_table.doubleClicked.connect(self.edit_selected_table)
        self.tables_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tables_table)
        return tab

    def _accounts_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        buttons = QHBoxLayout()
        add = QPushButton(tr(self.language, "new_account"))
        edit = QPushButton(tr(self.language, "edit_account"))
        add.clicked.connect(lambda: self.edit_account(None))
        edit.clicked.connect(self.edit_selected_account)
        buttons.addWidget(add)
        buttons.addWidget(edit)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.accounts_table = QTableWidget(0, 3)
        self.accounts_table.setHorizontalHeaderLabels([tr(self.language, "username"), tr(self.language, "employee_role"), tr(self.language, "active")])
        self.accounts_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.accounts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.accounts_table.doubleClicked.connect(self.edit_selected_account)
        self.accounts_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.accounts_table)
        return tab

    def _general_tab(self) -> QWidget:
        tab = QWidget()
        form = QFormLayout(tab)
        self.service_pct = QDoubleSpinBox()
        self.service_pct.setRange(0, 100)
        self.service_pct.setDecimals(2)
        self.service_pct.setValue(float(self.service.setting("service_pct", "10")))
        self.default_language = QComboBox()
        self.default_language.addItem(tr(self.language, "tajik"), "tj")
        self.default_language.addItem(tr(self.language, "russian"), "ru")
        self.default_language.setCurrentIndex(max(0, self.default_language.findData(self.service.setting("language", "tj"))))
        save = QPushButton(tr(self.language, "save"))
        save.clicked.connect(self.save_general)
        backup = QPushButton(tr(self.language, "backup"))
        backup.clicked.connect(self.make_backup)
        import_button = QPushButton(tr(self.language, "import_excel"))
        import_button.clicked.connect(self.import_excel)
        self.logo_preview = QLabel()
        self.logo_preview.setFixedSize(96, 96)
        self.logo_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_preview.setObjectName("LogoPreview")
        logo_buttons = QHBoxLayout()
        change_logo = QPushButton(tr(self.language, "change_icon"))
        change_logo.clicked.connect(self.choose_logo)
        reset_logo = QPushButton(tr(self.language, "reset_icon"))
        reset_logo.setObjectName("SecondaryButton")
        reset_logo.clicked.connect(self.reset_logo)
        logo_buttons.addWidget(change_logo)
        logo_buttons.addWidget(reset_logo)
        logo_buttons.addStretch()
        form.addRow(tr(self.language, "service_percent"), self.service_pct)
        form.addRow(tr(self.language, "default_language"), self.default_language)
        form.addRow(save)
        form.addRow(import_button)
        form.addRow(backup)
        form.addRow(tr(self.language, "brand_icon"), self.logo_preview)
        form.addRow(logo_buttons)
        self._refresh_logo_preview()
        return tab

    def refresh_all(self) -> None:
        self._refresh_menu()
        self._refresh_categories()
        self._refresh_tables()
        self._refresh_accounts()

    def _refresh_menu(self) -> None:
        rows = self.service.menu_items()
        self.menu_rows = rows
        self.menu_table.setRowCount(len(rows))
        for row_index, item in enumerate(rows):
            values = [item["name_tj"], item["name_ru"], item["unit"], price_text(item["unit_price_scaled"]),
                      item["category_tj"] if self.language == "tj" else item["category_ru"],
                      "★" if item["is_pinned"] else "—", "✓" if item["is_active"] else "—"]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                self.menu_table.setItem(row_index, column, cell)
        self.menu_table.resizeColumnsToContents()

    def _refresh_categories(self) -> None:
        rows = self.service.categories()
        self.category_rows = rows
        self.categories_table.setRowCount(len(rows))
        for row_index, category in enumerate(rows):
            values = [category["name_tj"], category["name_ru"], "✓" if category["is_active"] else "—"]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, category["id"])
                self.categories_table.setItem(row_index, column, cell)

    def _refresh_tables(self) -> None:
        rows = self.service.tables(active_only=False)
        self.table_rows = rows
        self.tables_table.setRowCount(len(rows))
        for row_index, item in enumerate(rows):
            for column, value in enumerate([item["name_tj"], item["name_ru"], "✓" if item["is_active"] else "—"]):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                self.tables_table.setItem(row_index, column, cell)

    def _refresh_accounts(self) -> None:
        role = self.account_role_filter.currentData() if hasattr(self, "account_role_filter") else ""
        rows = [row for row in self.service.admin_users() if not role or row["job_role"] == role]
        self.account_rows = rows
        self.accounts_table.setRowCount(len(rows))
        for row_index, user in enumerate(rows):
            for column, value in enumerate([user["username"], "✓" if user["is_active"] else "—"]):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, user["id"])
                self.accounts_table.setItem(row_index, column, cell)
            role_cell = QTableWidgetItem(job_role_label(self.language, user["job_role"]))
            self.accounts_table.setItem(row_index, 1, role_cell)
            active_cell = QTableWidgetItem("✓" if user["is_active"] else "—")
            self.accounts_table.setItem(row_index, 2, active_cell)

    def _selected(self, table: QTableWidget, rows) -> sqlite3.Row | None:
        row_index = table.currentRow()
        if row_index < 0:
            return None
        item_id = table.item(row_index, 0).data(Qt.ItemDataRole.UserRole)
        return next((row for row in rows if row["id"] == item_id), None)

    def edit_selected_menu(self) -> None:
        item = self._selected(self.menu_table, self.menu_rows)
        if item:
            self.edit_menu_item(item)

    def edit_menu_item(self, item) -> None:
        dialog = MenuItemDialog(self.language, self.service.categories(), item, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_menu_item(item["id"] if item else None, *dialog.values(), self.admin_id)
            self._refresh_menu()
            self.changed_callback("menu")
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def edit_selected_category(self) -> None:
        category = self._selected(self.categories_table, self.category_rows)
        if category:
            self.edit_category(category)

    def edit_category(self, category) -> None:
        dialog = CategoryEditDialog(self.language, category, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_category(
                category["id"] if category else None,
                dialog.name_tj.text(),
                dialog.name_ru.text(),
                dialog.active.isChecked(),
                self.admin_id,
            )
            self._refresh_categories()
            self._refresh_menu()
            self.changed_callback("menu")
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def edit_selected_table(self) -> None:
        table = self._selected(self.tables_table, self.table_rows)
        if table:
            self.edit_table(table)

    def edit_table(self, table) -> None:
        dialog = TableEditDialog(self.language, table, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_table(table["id"] if table else None, dialog.name_tj.text(),
                                    dialog.name_ru.text(), dialog.active.isChecked(), self.admin_id)
            self._refresh_tables()
            self.changed_callback("tables")
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def edit_selected_account(self) -> None:
        account = self._selected(self.accounts_table, self.account_rows)
        if account:
            self.edit_account(account)

    def edit_account(self, account) -> None:
        dialog = AccountEditDialog(self.language, account, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_admin_user(
                account["id"] if account else None, dialog.username.text(), dialog.password.text(),
                dialog.active.isChecked(), self.admin_id, job_role=dialog.role.currentData(),
            )
            self._refresh_accounts()
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def save_general(self) -> None:
        try:
            self.service.save_settings(self.default_language.currentData(), str(self.service_pct.value()), self.admin_id)
            self.changed_callback("settings")
            QMessageBox.information(self, tr(self.language, "success"), tr(self.language, "success"))
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def make_backup(self) -> None:
        destination = self.service.db.backup()
        QMessageBox.information(self, tr(self.language, "success"), f"{tr(self.language, 'backup_done')}\n{destination}")

    def import_excel(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self, tr(self.language, "import_excel"), "", "Excel (*.xlsx)"
        )
        if not file_name:
            return
        try:
            # Сначала сохраняем рабочую базу: повторный импорт всегда обратим.
            self.service.db.backup()
            result = self.service.import_excel(file_name, self.admin_id)
            self._refresh_menu()
            self.changed_callback("menu")
            QMessageBox.information(
                self,
                tr(self.language, "success"),
                f"{tr(self.language, 'import_done')}: {result['found']}\n"
                f"+ {result['added']} · ↻ {result['updated']}",
            )
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def _refresh_logo_preview(self) -> None:
        path = active_logo_path()
        if path.exists():
            self.logo_preview.setPixmap(
                QPixmap(str(path)).scaled(
                    88, 88, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )

    def choose_logo(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            tr(self.language, "change_icon"),
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.ico *.webp)",
        )
        if not file_name:
            return
        try:
            save_custom_logo(file_name)
            self._refresh_logo_preview()
            self.changed_callback("branding")
            QMessageBox.information(
                self, tr(self.language, "success"), tr(self.language, "icon_updated")
            )
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def reset_logo(self) -> None:
        reset_custom_logo()
        self._refresh_logo_preview()
        self.changed_callback("branding")
