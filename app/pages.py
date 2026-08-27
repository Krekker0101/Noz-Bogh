from __future__ import annotations

from functools import partial
from datetime import date

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .dialogs import AdminLoginDialog, AdminPanelDialog, ExternalOrderDialog, OrderHistoryDialog
from .i18n import error_text, tr
from .services import PosService, money, price_text


class DataBus(QObject):
    changed = Signal(str)
    language_changed = Signal(str)


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def page_header(language: str, title_key: str, hint: str = "") -> tuple[QWidget, QLabel, QLabel]:
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 8)
    title = QLabel(tr(language, title_key))
    title.setObjectName("PageTitle")
    hint_label = QLabel(hint)
    hint_label.setObjectName("PageHint")
    layout.addWidget(title)
    if hint:
        layout.addWidget(hint_label)
    return widget, title, hint_label


class HallPage(QWidget):
    table_opened = Signal(int)

    def __init__(self, service: PosService, bus: DataBus, language: str) -> None:
        super().__init__()
        self.service, self.bus, self.language = service, bus, language
        root = QVBoxLayout(self)
        header, self.title, _ = page_header(language, "hall")
        root.addWidget(header)
        external_bar = QFrame()
        external_bar.setObjectName("Card")
        external_layout = QHBoxLayout(external_bar)
        self.external_title = QLabel(tr(language, "active_external_orders"))
        self.external_title.setObjectName("TableName")
        self.takeaway_button = QPushButton(tr(language, "new_takeaway"))
        self.delivery_button = QPushButton(tr(language, "new_delivery"))
        self.takeaway_button.clicked.connect(partial(self._new_external_order, "takeaway"))
        self.delivery_button.clicked.connect(partial(self._new_external_order, "delivery"))
        external_layout.addWidget(self.external_title)
        external_layout.addStretch()
        external_layout.addWidget(self.takeaway_button)
        external_layout.addWidget(self.delivery_button)
        root.addWidget(external_bar)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.grid = QGridLayout(self.content)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.grid.setSpacing(14)
        self.scroll.setWidget(self.content)
        root.addWidget(self.scroll)
        bus.changed.connect(self.on_changed)
        bus.language_changed.connect(self.set_language)
        self.refresh()

    def on_changed(self, area: str) -> None:
        if self.isVisible() and area in {"orders", "payment", "tables"}:
            self.refresh()

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(tr(language, "hall"))
        self.external_title.setText(tr(language, "active_external_orders"))
        self.takeaway_button.setText(tr(language, "new_takeaway"))
        self.delivery_button.setText(tr(language, "new_delivery"))
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.grid)
        external_orders = self.service.external_orders()
        tables = self.service.tables()
        columns = 4
        position = 0
        for order in external_orders:
            card = QFrame()
            card.setObjectName("TableOccupied")
            card.setMinimumHeight(145)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout = QVBoxLayout(card)
            order_type = QLabel(
                f"{tr(self.language, order['order_type'])} · {tr(self.language, 'order')} №{order['id']}"
            )
            order_type.setObjectName("TableName")
            customer = " · ".join(
                value for value in (order["customer_name"], order["customer_phone"]) if value
            )
            layout.addWidget(order_type)
            if customer:
                layout.addWidget(QLabel(customer))
            if order["order_type"] == "delivery" and order["delivery_address"]:
                address = QLabel(order["delivery_address"])
                address.setWordWrap(True)
                layout.addWidget(address)
            layout.addWidget(QLabel(f"{tr(self.language, 'total')}: {money(order['total_minor'])}"))
            layout.addStretch()
            button = QPushButton(tr(self.language, "open"))
            button.clicked.connect(
                lambda checked=False, order_id=order["id"]: self.table_opened.emit(order_id)
            )
            layout.addWidget(button)
            self.grid.addWidget(card, position // columns, position % columns)
            position += 1
        for table in tables:
            occupied = table["order_id"] is not None
            card = QFrame()
            card.setObjectName("TableOccupied" if occupied else "TableFree")
            card.setMinimumHeight(145)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout = QVBoxLayout(card)
            name = QLabel(table["name_tj"] if self.language == "tj" else table["name_ru"])
            name.setObjectName("TableName")
            status = QLabel(tr(self.language, "occupied" if occupied else "free"))
            status.setObjectName("TableStatusOccupied" if occupied else "TableStatusFree")
            layout.addWidget(name)
            layout.addWidget(status)
            if occupied:
                layout.addWidget(QLabel(f"{tr(self.language, 'total')}: {money(table['total_minor'])}"))
            layout.addStretch()
            button = QPushButton(tr(self.language, "open"))
            button.clicked.connect(partial(self._open_table, table["id"]))
            layout.addWidget(button)
            self.grid.addWidget(card, position // columns, position % columns)
            position += 1
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

    def _open_table(self, table_id: int) -> None:
        try:
            order_id = self.service.open_order(table_id)
            self.bus.changed.emit("orders")
            self.table_opened.emit(order_id)
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def _new_external_order(self, order_type: str) -> None:
        dialog = ExternalOrderDialog(self.language, order_type, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            order_id = self.service.open_external_order(*dialog.values())
            self.bus.changed.emit("orders")
            self.table_opened.emit(order_id)
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))


class OrderPage(QWidget):
    back_requested = Signal()

    def __init__(self, service: PosService, bus: DataBus, language: str) -> None:
        super().__init__()
        self.service, self.bus, self.language = service, bus, language
        self.order_id: int | None = None
        self.selected_category: str | int = "all"
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.back_button = QPushButton(tr(language, "back"))
        self.back_button.setObjectName("SecondaryButton")
        self.back_button.clicked.connect(self.back_requested)
        self.title = QLabel(tr(language, "order"))
        self.title.setObjectName("PageTitle")
        self.order_meta = QLabel()
        self.order_meta.setObjectName("PageHint")
        self.order_meta.setWordWrap(True)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_box.addWidget(self.title)
        title_box.addWidget(self.order_meta)
        top.addWidget(self.back_button)
        top.addLayout(title_box)
        top.addStretch()
        root.addLayout(top)

        columns = QHBoxLayout()
        menu_card = QFrame()
        menu_card.setObjectName("Card")
        menu_layout = QVBoxLayout(menu_card)
        menu_title = QLabel(tr(language, "menu"))
        menu_title.setObjectName("TableName")
        menu_layout.addWidget(menu_title)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr(language, "search"))
        self.search.textChanged.connect(self.filter_menu)
        menu_layout.addWidget(self.search)
        self.category_scroll = QScrollArea()
        self.category_scroll.setWidgetResizable(True)
        self.category_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.category_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.category_scroll.setFixedHeight(52)
        self.category_widget = QWidget()
        self.category_layout = QHBoxLayout(self.category_widget)
        self.category_layout.setContentsMargins(0, 4, 0, 4)
        self.category_layout.setSpacing(7)
        self.category_scroll.setWidget(self.category_widget)
        menu_layout.addWidget(self.category_scroll)
        self.menu_table = QTableWidget(0, 3)
        self.menu_table.setHorizontalHeaderLabels([tr(language, "menu"), tr(language, "price"), tr(language, "unit")])
        self.menu_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.menu_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.menu_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.menu_table.setAlternatingRowColors(True)
        self.menu_table.verticalHeader().setVisible(False)
        self.menu_table.horizontalHeader().setStretchLastSection(True)
        self.menu_table.doubleClicked.connect(self.add_selected)
        menu_layout.addWidget(self.menu_table)
        add_line = QHBoxLayout()
        self.quantity = QDoubleSpinBox()
        self.quantity.setRange(0.001, 100_000)
        self.quantity.setDecimals(3)
        self.quantity.setValue(1)
        self.quantity.setPrefix(f"{tr(language, 'quantity')}: ")
        self.add_button = QPushButton(tr(language, "add"))
        self.add_button.clicked.connect(self.add_selected)
        add_line.addWidget(self.quantity)
        add_line.addWidget(self.add_button)
        menu_layout.addLayout(add_line)

        order_card = QFrame()
        order_card.setObjectName("Card")
        order_layout = QVBoxLayout(order_card)
        order_title = QLabel(tr(language, "order"))
        order_title.setObjectName("TableName")
        order_layout.addWidget(order_title)
        self.cart = QTableWidget(0, 4)
        self.cart.setHorizontalHeaderLabels([tr(language, "menu"), tr(language, "quantity"), tr(language, "amount"), ""])
        self.cart.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.cart.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.cart.verticalHeader().setVisible(False)
        self.cart.horizontalHeader().setStretchLastSection(False)
        order_layout.addWidget(self.cart)
        self.subtotal = QLabel()
        self.service_label = QLabel()
        self.total = QLabel()
        self.total.setObjectName("TableName")
        order_layout.addWidget(self.subtotal)
        order_layout.addWidget(self.service_label)
        order_layout.addWidget(self.total)
        pay_line = QHBoxLayout()
        self.payment = QComboBox()
        self.payment.addItem(tr(language, "cash"), "cash")
        self.payment.addItem(tr(language, "card"), "card")
        self.pay_button = QPushButton(tr(language, "pay"))
        self.pay_button.setObjectName("PayButton")
        self.pay_button.clicked.connect(self.pay)
        self.cancel_order_button = QPushButton(tr(language, "cancel_order"))
        self.cancel_order_button.setObjectName("DangerButton")
        self.cancel_order_button.clicked.connect(self.cancel_order)
        pay_line.addWidget(self.payment)
        pay_line.addWidget(self.cancel_order_button)
        pay_line.addWidget(self.pay_button, 1)
        order_layout.addLayout(pay_line)

        columns.addWidget(menu_card, 3)
        columns.addWidget(order_card, 2)
        root.addLayout(columns)
        bus.language_changed.connect(self.set_language)

    def load_order(self, order_id: int) -> None:
        self.order_id = order_id
        self.refresh_menu()
        self.refresh_order()

    def set_language(self, language: str) -> None:
        self.language = language
        self.back_button.setText(tr(language, "back"))
        self.search.setPlaceholderText(tr(language, "search"))
        self.add_button.setText(tr(language, "add"))
        self.quantity.setPrefix(f"{tr(language, 'quantity')}: ")
        self.pay_button.setText(tr(language, "pay"))
        self.cancel_order_button.setText(tr(language, "cancel_order"))
        self.payment.setItemText(0, tr(language, "cash"))
        self.payment.setItemText(1, tr(language, "card"))
        self.menu_table.setHorizontalHeaderLabels([tr(language, "menu"), tr(language, "price"), tr(language, "unit")])
        self.cart.setHorizontalHeaderLabels([tr(language, "menu"), tr(language, "quantity"), tr(language, "amount"), ""])
        self.refresh_menu()
        if self.order_id:
            self.refresh_order()

    def refresh_menu(self) -> None:
        self.menu_rows = self.service.menu_items(active_only=True)
        self.rebuild_categories()
        self.filter_menu()

    def rebuild_categories(self) -> None:
        clear_layout(self.category_layout)
        self.category_group = QButtonGroup(self)
        self.category_group.setExclusive(True)
        options: list[tuple[str, str | int]] = [
            (tr(self.language, "all"), "all"),
            (f"★ {tr(self.language, 'favorites')}", "pinned"),
        ]
        options.extend(
            (
                category["name_tj"] if self.language == "tj" else category["name_ru"],
                category["id"],
            )
            for category in self.service.categories(active_only=True)
        )
        available = {value for _, value in options}
        if self.selected_category not in available:
            self.selected_category = "all"
        for label, value in options:
            button = QPushButton(label)
            button.setObjectName("CategoryChip")
            button.setCheckable(True)
            button.setChecked(value == self.selected_category)
            button.clicked.connect(partial(self.select_category, value))
            self.category_group.addButton(button)
            self.category_layout.addWidget(button)
        self.category_layout.addStretch()

    def select_category(self, category: str | int, checked: bool = True) -> None:
        if checked:
            self.selected_category = category
            self.filter_menu()

    def _populate_menu(self, rows) -> None:
        self.menu_table.setRowCount(len(rows))
        for row_index, item in enumerate(rows):
            name = item["name_tj"] if self.language == "tj" else item["name_ru"]
            if item["is_pinned"]:
                name = f"★  {name}"
            name_cell = QTableWidgetItem(name)
            name_cell.setData(Qt.ItemDataRole.UserRole, item["id"])
            self.menu_table.setItem(row_index, 0, name_cell)
            self.menu_table.setItem(row_index, 1, QTableWidgetItem(price_text(item["unit_price_scaled"])))
            self.menu_table.setItem(row_index, 2, QTableWidgetItem(item["unit"]))
        self.menu_table.resizeColumnsToContents()
        self.menu_table.horizontalHeader().setStretchLastSection(True)

    def filter_menu(self, query: str | None = None) -> None:
        value = (self.search.text() if query is None else query).strip().casefold()
        rows = self.menu_rows
        if self.selected_category == "pinned":
            rows = [row for row in rows if row["is_pinned"]]
        elif isinstance(self.selected_category, int):
            rows = [row for row in rows if row["category_id"] == self.selected_category]
        rows = [
            row for row in rows
            if value in row["name_tj"].casefold() or value in row["name_ru"].casefold()
        ]
        self._populate_menu(rows)

    def add_selected(self) -> None:
        row = self.menu_table.currentRow()
        if row < 0 or not self.order_id:
            return
        item_id = self.menu_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        try:
            self.service.add_order_item(self.order_id, item_id, str(self.quantity.value()))
            self.quantity.setValue(1)
            self.refresh_order()
            self.bus.changed.emit("orders")
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def refresh_order(self) -> None:
        if not self.order_id:
            return
        order, items = self.service.order_details(self.order_id)
        table_name = order["table_tj"] if self.language == "tj" else order["table_ru"]
        self.title.setText(f"{table_name} · {tr(self.language, 'order')} №{order['id']}")
        meta_parts = []
        if order["order_type"] != "dine_in":
            meta_parts.append(tr(self.language, order["order_type"]))
        if order["customer_name"]:
            meta_parts.append(f"{tr(self.language, 'customer_name')}: {order['customer_name']}")
        if order["customer_phone"]:
            meta_parts.append(f"{tr(self.language, 'customer_phone')}: {order['customer_phone']}")
        if order["delivery_address"]:
            meta_parts.append(f"{tr(self.language, 'delivery_address')}: {order['delivery_address']}")
        if order["notes"]:
            meta_parts.append(f"{tr(self.language, 'notes')}: {order['notes']}")
        self.order_meta.setText("  ·  ".join(meta_parts))
        self.order_meta.setVisible(bool(meta_parts))
        self.cart.setRowCount(len(items))
        for row_index, item in enumerate(items):
            name = item["name_tj"] if self.language == "tj" else item["name_ru"]
            self.cart.setItem(row_index, 0, QTableWidgetItem(name))
            self.cart.setItem(row_index, 1, QTableWidgetItem(f"{item['quantity']} {item['unit']}"))
            self.cart.setItem(row_index, 2, QTableWidgetItem(money(item["line_total_minor"])))
            remove = QPushButton("×")
            remove.setObjectName("DangerButton")
            remove.setToolTip(tr(self.language, "remove"))
            remove.clicked.connect(partial(self.remove_item, item["id"]))
            self.cart.setCellWidget(row_index, 3, remove)
        self.cart.resizeColumnsToContents()
        self.cart.horizontalHeader().setStretchLastSection(False)
        self.cart.setColumnWidth(0, max(200, self.cart.columnWidth(0)))
        self.subtotal.setText(f"{tr(self.language, 'subtotal')}: {money(order['subtotal_minor'])}")
        self.service_label.setText(f"{tr(self.language, 'service')} ({order['service_pct']}%): {money(order['service_minor'])}")
        self.total.setText(f"{tr(self.language, 'total')}: {money(order['total_minor'])} {tr(self.language, 'somoni')}")
        self.pay_button.setEnabled(bool(items))

    def remove_item(self, item_id: int) -> None:
        try:
            self.service.remove_order_item(item_id)
            self.refresh_order()
            self.bus.changed.emit("orders")
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def pay(self) -> None:
        if not self.order_id:
            return
        response = QMessageBox.question(
            self, tr(self.language, "payment"), tr(self.language, "confirm_pay"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.pay_order(self.order_id, self.payment.currentData())
            self.bus.changed.emit("payment")
            self.order_id = None
            self.back_requested.emit()
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def cancel_order(self) -> None:
        if not self.order_id:
            return
        response = QMessageBox.question(
            self, tr(self.language, "cancel_order"), tr(self.language, "confirm_cancel_order"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.cancel_order(self.order_id)
            self.bus.changed.emit("orders")
            self.order_id = None
            self.back_requested.emit()
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))


class KitchenPage(QWidget):
    def __init__(self, service: PosService, bus: DataBus, language: str) -> None:
        super().__init__()
        self.service, self.bus, self.language = service, bus, language
        root = QVBoxLayout(self)
        header, self.title, _ = page_header(language, "kitchen")
        root.addWidget(header)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        self.grid = QGridLayout(content)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(content)
        root.addWidget(scroll)
        bus.changed.connect(self.on_changed)
        bus.language_changed.connect(self.set_language)
        self.refresh()

    def on_changed(self, area: str) -> None:
        if self.isVisible() and area in {"orders", "kitchen", "payment", "menu"}:
            self.refresh()

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(tr(language, "kitchen"))
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.grid)
        rows = self.service.kitchen_items()
        if not rows:
            label = QLabel(tr(self.language, "no_kitchen"))
            label.setObjectName("PageHint")
            self.grid.addWidget(label, 0, 0)
            return
        colors = {"pending": "#e79a2d", "cooking": "#d5b52f", "ready": "#3a9a70"}
        for index, item in enumerate(rows):
            card = QFrame()
            card.setObjectName("Card")
            card.setStyleSheet(f"QFrame#Card {{ border-left: 7px solid {colors[item['kitchen_status']]}; }}")
            layout = QVBoxLayout(card)
            table = item["table_tj"] if self.language == "tj" else item["table_ru"]
            if item["order_type"] != "dine_in":
                table = f"{tr(self.language, item['order_type'])} · {tr(self.language, 'order')} №{item['order_id']}"
            name = item["name_tj"] if self.language == "tj" else item["name_ru"]
            table_label = QLabel(table)
            table_label.setObjectName("PageHint")
            dish = QLabel(name)
            dish.setObjectName("TableName")
            layout.addWidget(table_label)
            customer = " · ".join(
                value for value in (
                    item["customer_name"], item["customer_phone"], item["delivery_address"]
                ) if value
            )
            if customer:
                customer_label = QLabel(customer)
                customer_label.setWordWrap(True)
                layout.addWidget(customer_label)
            layout.addWidget(dish)
            layout.addWidget(QLabel(f"{item['quantity']} {item['unit']}"))
            layout.addWidget(QLabel(tr(self.language, item["kitchen_status"])))
            if item["kitchen_status"] == "ready":
                waiting = QLabel(tr(self.language, "awaiting_payment"))
                waiting.setObjectName("ReadyWaiting")
                layout.addWidget(waiting)
            else:
                button = QPushButton(tr(self.language, "next"))
                button.clicked.connect(partial(self.advance, item["id"]))
                layout.addWidget(button)
            self.grid.addWidget(card, index // 3, index % 3)
        for column in range(3):
            self.grid.setColumnStretch(column, 1)

    def advance(self, item_id: int) -> None:
        self.service.advance_kitchen_item(item_id)
        self.bus.changed.emit("kitchen")


class SummaryCard(QFrame):
    clicked = Signal()

    def __init__(self, title: str, clickable: bool = False) -> None:
        super().__init__()
        self.clickable = clickable
        self.setObjectName("SummaryCardClickable" if clickable else "SummaryCard")
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        self.title = QLabel(title)
        self.title.setObjectName("PageHint")
        self.value = QLabel("0")
        self.value.setObjectName("PageTitle")
        layout.addWidget(self.title)
        layout.addWidget(self.value)

    def mousePressEvent(self, event) -> None:
        if self.clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ReportsPage(QWidget):
    def __init__(self, service: PosService, bus: DataBus, language: str) -> None:
        super().__init__()
        self.service, self.bus, self.language = service, bus, language
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.title = QLabel(tr(language, "reports"))
        self.title.setObjectName("PageTitle")
        refresh = QPushButton(tr(language, "refresh"))
        refresh.setObjectName("SecondaryButton")
        refresh.clicked.connect(self.refresh)
        self.export_button = QPushButton(tr(language, "export_excel"))
        self.export_button.setObjectName("SecondaryButton")
        self.export_button.clicked.connect(self.export_excel)
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.export_button)
        top.addWidget(refresh)
        root.addLayout(top)
        cards = QHBoxLayout()
        self.orders_card = SummaryCard(tr(language, "orders"), clickable=True)
        self.orders_card.setToolTip(tr(language, "order_history"))
        self.orders_card.clicked.connect(lambda: self.open_orders(date.today().isoformat()))
        self.sales_card = SummaryCard(tr(language, "sales"))
        self.service_card = SummaryCard(tr(language, "service_total"))
        self.total_card = SummaryCard(tr(language, "grand_total"))
        for card in (self.orders_card, self.sales_card, self.service_card, self.total_card):
            cards.addWidget(card)
        root.addLayout(cards)
        self.table = QTableWidget(0, 5)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        report_header = self.table.horizontalHeader()
        for column in range(4):
            report_header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        report_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        report_header.sectionClicked.connect(self.open_orders_header)
        self.table.cellClicked.connect(self.open_day_orders)
        self.all_time = QLabel()
        self.all_time.setObjectName("TableName")
        daily_page = QWidget()
        daily_layout = QVBoxLayout(daily_page)
        daily_layout.setContentsMargins(0, 8, 0, 0)
        daily_layout.addWidget(self.table)
        daily_layout.addWidget(self.all_time)

        self.table_report = QTableWidget(0, 5)
        self.table_report.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_report.setAlternatingRowColors(True)
        self.table_report.verticalHeader().setVisible(False)
        table_header = self.table_report.horizontalHeader()
        for column in range(4):
            table_header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        table_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table_report.cellClicked.connect(self.open_table_orders)
        tables_page = QWidget()
        tables_layout = QVBoxLayout(tables_page)
        tables_layout.setContentsMargins(0, 8, 0, 0)
        tables_layout.addWidget(self.table_report)

        self.type_report = QTableWidget(0, 5)
        self.type_report.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.type_report.setAlternatingRowColors(True)
        self.type_report.verticalHeader().setVisible(False)
        type_header = self.type_report.horizontalHeader()
        for column in range(4):
            type_header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        type_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.type_report.cellClicked.connect(self.open_type_orders)
        types_page = QWidget()
        types_layout = QVBoxLayout(types_page)
        types_layout.setContentsMargins(0, 8, 0, 0)
        types_layout.addWidget(self.type_report)

        self.report_tabs = QTabWidget()
        self.report_tabs.addTab(daily_page, tr(language, "by_days"))
        self.report_tabs.addTab(tables_page, tr(language, "by_tables"))
        self.report_tabs.addTab(types_page, tr(language, "by_order_types"))
        root.addWidget(self.report_tabs)
        bus.changed.connect(self.on_changed)
        bus.language_changed.connect(self.set_language)
        self.refresh()

    def on_changed(self, area: str) -> None:
        if self.isVisible() and area in {"payment", "reports"}:
            self.refresh()

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(tr(language, "reports"))
        self.orders_card.title.setText(tr(language, "orders"))
        self.orders_card.setToolTip(tr(language, "order_history"))
        self.sales_card.title.setText(tr(language, "sales"))
        self.service_card.title.setText(tr(language, "service_total"))
        self.total_card.title.setText(tr(language, "grand_total"))
        self.export_button.setText(tr(language, "export_excel"))
        self.report_tabs.setTabText(0, tr(language, "by_days"))
        self.report_tabs.setTabText(1, tr(language, "by_tables"))
        self.report_tabs.setTabText(2, tr(language, "by_order_types"))
        self.refresh()

    def refresh(self) -> None:
        today = self.service.today_summary()
        self.orders_card.value.setText(str(today["orders_count"]))
        self.sales_card.value.setText(money(today["subtotal_minor"]))
        self.service_card.value.setText(money(today["service_minor"]))
        self.total_card.value.setText(money(today["total_minor"]))
        rows, totals = self.service.report_rows()
        self.table.setHorizontalHeaderLabels([
            tr(self.language, "date"), tr(self.language, "orders"), tr(self.language, "sales"),
            tr(self.language, "service_total"), tr(self.language, "total")
        ])
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = [row["day"], row["orders_count"], money(row["subtotal_minor"]),
                      money(row["service_minor"]), money(row["total_minor"])]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 1:
                    font = cell.font()
                    font.setUnderline(True)
                    font.setBold(True)
                    cell.setFont(font)
                    cell.setForeground(QColor("#087a50"))
                    cell.setToolTip(tr(self.language, "order_history"))
                self.table.setItem(row_index, column, cell)
        # Последний столбец заполняет оставшуюся ширину — пустой области справа нет.
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.all_time.setText(
            f"{tr(self.language, 'all_time')}: {totals['orders_count']} · "
            f"{tr(self.language, 'total')}: {money(totals['total_minor'])} {tr(self.language, 'somoni')}"
        )
        table_rows = self.service.report_table_rows()
        self.table_report.setHorizontalHeaderLabels([
            tr(self.language, "table"), tr(self.language, "orders"), tr(self.language, "sales"),
            tr(self.language, "service_total"), tr(self.language, "total"),
        ])
        self.table_report.setRowCount(len(table_rows))
        for row_index, row in enumerate(table_rows):
            values = [
                row["name_tj"] if self.language == "tj" else row["name_ru"],
                row["orders_count"], money(row["subtotal_minor"]),
                money(row["service_minor"]), money(row["total_minor"]),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, row["table_id"])
                if column == 1:
                    font = cell.font()
                    font.setUnderline(True)
                    font.setBold(True)
                    cell.setFont(font)
                    cell.setForeground(QColor("#087a50"))
                    cell.setToolTip(tr(self.language, "order_history"))
                self.table_report.setItem(row_index, column, cell)
        self.table_report.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        type_rows = self.service.report_order_type_rows()
        self.type_report.setHorizontalHeaderLabels([
            tr(self.language, "order_type"), tr(self.language, "orders"), tr(self.language, "sales"),
            tr(self.language, "service_total"), tr(self.language, "total"),
        ])
        self.type_report.setRowCount(len(type_rows))
        for row_index, row in enumerate(type_rows):
            values = [
                tr(self.language, row["order_type"]), row["orders_count"],
                money(row["subtotal_minor"]), money(row["service_minor"]), money(row["total_minor"]),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, row["order_type"])
                if column == 1:
                    font = cell.font()
                    font.setUnderline(True)
                    font.setBold(True)
                    cell.setFont(font)
                    cell.setForeground(QColor("#087a50"))
                    cell.setToolTip(tr(self.language, "order_history"))
                self.type_report.setItem(row_index, column, cell)
        self.type_report.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

    def open_day_orders(self, row: int, column: int) -> None:
        if column != 1:
            return
        day_item = self.table.item(row, 0)
        if day_item:
            self.open_orders(day_item.text())

    def open_orders_header(self, column: int) -> None:
        if column == 1:
            self.open_orders(None)

    def open_orders(self, day: str | None = None) -> None:
        OrderHistoryDialog(self.service, self.language, day, self).exec()

    def open_table_orders(self, row: int, column: int) -> None:
        if column != 1:
            return
        table_item = self.table_report.item(row, 0)
        if not table_item:
            return
        OrderHistoryDialog(
            self.service,
            self.language,
            parent=self,
            table_id=table_item.data(Qt.ItemDataRole.UserRole),
            table_name=table_item.text(),
        ).exec()

    def open_type_orders(self, row: int, column: int) -> None:
        if column != 1:
            return
        type_item = self.type_report.item(row, 0)
        if not type_item:
            return
        order_type = type_item.data(Qt.ItemDataRole.UserRole)
        OrderHistoryDialog(
            self.service,
            self.language,
            parent=self,
            order_type=order_type,
            table_name=type_item.text(),
        ).exec()

    def export_excel(self) -> None:
        file_name, _ = QFileDialog.getSaveFileName(
            self, tr(self.language, "export_excel"), "report.xlsx", "Excel (*.xlsx)"
        )
        if not file_name:
            return
        try:
            destination = self.service.export_reports(file_name, self.language)
            QMessageBox.information(
                self, tr(self.language, "success"), f"{tr(self.language, 'export_done')}\n{destination}"
            )
        except OSError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))


class SettingsPage(QWidget):
    def __init__(self, service: PosService, bus: DataBus, language: str) -> None:
        super().__init__()
        self.service, self.bus, self.language = service, bus, language
        root = QVBoxLayout(self)
        header, self.title, _ = page_header(language, "settings")
        root.addWidget(header)
        card = QFrame()
        card.setObjectName("Card")
        card.setMaximumWidth(600)
        layout = QVBoxLayout(card)
        self.admin_title = QLabel(tr(language, "admin_panel"))
        self.admin_title.setObjectName("TableName")
        self.hint = QLabel(tr(language, "admin_hint"))
        self.hint.setWordWrap(True)
        self.button = QPushButton(tr(language, "admin_panel"))
        self.button.clicked.connect(self.open_admin)
        layout.addWidget(self.admin_title)
        layout.addWidget(self.hint)
        layout.addWidget(self.button)
        root.addWidget(card)
        root.addStretch()
        bus.language_changed.connect(self.set_language)

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(tr(language, "settings"))
        self.admin_title.setText(tr(language, "admin_panel"))
        self.hint.setText(tr(language, "admin_hint"))
        self.button.setText(tr(language, "admin_panel"))

    def open_admin(self) -> None:
        login = AdminLoginDialog(self.service, self.language, self)
        if login.exec() != QDialog.DialogCode.Accepted or login.user is None:
            return
        panel = AdminPanelDialog(
            self.service, self.language, login.user, self.bus.changed.emit, self
        )
        panel.exec()
