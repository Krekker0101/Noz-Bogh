from __future__ import annotations

from functools import partial
from datetime import date, datetime

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QObject,
    QPoint,
    QPointF,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRectF,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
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

from .dialogs import AdminLoginDialog, AdminPanelDialog, ExternalOrderDialog, OrderHistoryDialog, ReservationDialog, WaiterSelectionDialog
from .i18n import error_text, tr
from .services import PosService, line_total_minor, money, price_text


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


class ReadyTableCard(QFrame):
    """A lightweight pulse and two-pixel sway for an order ready to serve."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TableReady")
        self._animation: QParallelAnimationGroup | None = None

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Готовый заказ должен быть стабильным и легко читаться; внимание задаётся стилем.

    def _start_ready_animation(self) -> None:
        if self._animation and self._animation.state() == QAbstractAnimation.State.Running:
            return
        origin = self.pos()
        movement = QPropertyAnimation(self, b"pos", self)
        movement.setDuration(1300)
        movement.setStartValue(origin)
        movement.setKeyValueAt(0.25, origin + QPoint(2, 0))
        movement.setKeyValueAt(0.5, origin)
        movement.setKeyValueAt(0.75, origin - QPoint(2, 0))
        movement.setEndValue(origin)
        movement.setEasingCurve(QEasingCurve.Type.InOutSine)

        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        pulse = QPropertyAnimation(effect, b"opacity", self)
        pulse.setDuration(1300)
        pulse.setStartValue(1.0)
        pulse.setKeyValueAt(0.5, 0.82)
        pulse.setEndValue(1.0)
        pulse.setEasingCurve(QEasingCurve.Type.InOutSine)

        animation = QParallelAnimationGroup(self)
        animation.addAnimation(movement)
        animation.addAnimation(pulse)
        animation.setLoopCount(-1)
        self._animation = animation
        animation.start()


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
        self.reserve_button = QPushButton(tr(language, "new_reservation"))
        self.reserve_button.setObjectName("SecondaryButton")
        self.reserve_button.clicked.connect(self._new_reservation)
        external_layout.addWidget(self.external_title)
        external_layout.addStretch()
        external_layout.addWidget(self.reserve_button)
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
        if self.isVisible() and area in {"orders", "payment", "tables", "kitchen"}:
            self.refresh()

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(tr(language, "hall"))
        self.external_title.setText(tr(language, "active_external_orders"))
        self.reserve_button.setText(tr(language, "new_reservation"))
        self.takeaway_button.setText(tr(language, "new_takeaway"))
        self.delivery_button.setText(tr(language, "new_delivery"))
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.grid)
        external_orders = self.service.external_orders()
        tables = self.service.tables()
        reservations = self.service.reservations(date.today())
        reservations_by_table = {}
        now = datetime.now().isoformat(timespec="minutes")
        for reservation in reservations:
            if reservation["end_at"] > now:
                reservations_by_table.setdefault(reservation["table_id"], []).append(reservation)
        columns = 4
        position = 0
        for order in external_orders:
            card = QFrame()
            card.setObjectName("TableOccupied")
            card.setMinimumHeight(170)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout = QVBoxLayout(card)
            layout.setContentsMargins(16, 14, 16, 14)
            layout.setSpacing(8)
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
            ready = bool(table["is_ready"])
            card = ReadyTableCard() if ready else QFrame()
            if not ready:
                card.setObjectName("TableOccupied" if occupied else "TableFree")
            card.setMinimumHeight(190 if ready else 170)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout = QVBoxLayout(card)
            layout.setContentsMargins(16, 14, 16, 14)
            layout.setSpacing(8)
            name = QLabel(table["name_tj"] if self.language == "tj" else table["name_ru"])
            name.setObjectName("TableName")
            status_key = "order_ready" if ready else ("occupied" if occupied else "free")
            status = QLabel(tr(self.language, status_key))
            status.setWordWrap(True)
            status.setObjectName(
                "TableStatusReady" if ready else ("TableStatusOccupied" if occupied else "TableStatusFree")
            )
            layout.addWidget(name)
            layout.addWidget(status)
            if occupied:
                layout.addWidget(QLabel(f"{tr(self.language, 'total')}: {money(table['total_minor'])}"))
                waiter_text = table["waiter_name"] or tr(self.language, "waiter_unassigned")
                waiter_label = QLabel(f"{tr(self.language, 'served_by')}: {waiter_text}")
                waiter_label.setObjectName("PageHint")
                layout.addWidget(waiter_label)
            if ready:
                ready_hint = QLabel(tr(self.language, "ready_to_serve"))
                ready_hint.setObjectName("ReadyServeHint")
                layout.addWidget(ready_hint)
            upcoming = reservations_by_table.get(table["id"], [])
            if upcoming:
                reservation = upcoming[0]
                guest = QLabel(f"{tr(self.language, 'reserved')}: {reservation['start_at'][11:16]}–{reservation['end_at'][11:16]} · {reservation['guest_name']}")
                guest.setObjectName("ReservationHint")
                layout.addWidget(guest)
            layout.addStretch()
            actions = QHBoxLayout()
            button = QPushButton(tr(self.language, "open"))
            button.clicked.connect(partial(self._open_table, table["id"], occupied))
            actions.addWidget(button)
            if occupied:
                waiter_button = QPushButton(tr(self.language, "assign_waiter"))
                waiter_button.setObjectName("SecondaryButton")
                waiter_button.clicked.connect(partial(self._change_waiter, table["order_id"]))
                actions.addWidget(waiter_button)
            if not ready:
                reserve = QPushButton(tr(self.language, "reserve_short"))
                reserve.setObjectName("SecondaryButton")
                reserve.clicked.connect(partial(self._new_reservation, table["id"]))
                actions.addWidget(reserve)
            if upcoming:
                cancel = QPushButton(tr(self.language, "cancel_reservation"))
                cancel.setObjectName("DangerButton")
                cancel.clicked.connect(partial(self._cancel_reservation, upcoming[0]["id"]))
                actions.addWidget(cancel)
            layout.addLayout(actions)
            self.grid.addWidget(card, position // columns, position % columns)
            position += 1
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

    def _open_table(self, table_id: int, occupied: bool = False) -> None:
        waiter_id = None
        if not occupied:
            waiters = self.service.waiters()
            if not waiters:
                QMessageBox.information(self, tr(self.language, "select_waiter"), tr(self.language, "no_waiters"))
                return
            dialog = WaiterSelectionDialog(self.language, waiters, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            waiter_id = dialog.waiter_id()
        try:
            order_id = self.service.open_order(table_id, waiter_id)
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

    def _change_waiter(self, order_id: int) -> None:
        waiters = self.service.waiters()
        if not waiters:
            QMessageBox.information(self, tr(self.language, "select_waiter"), tr(self.language, "no_waiters"))
            return
        dialog = WaiterSelectionDialog(self.language, waiters, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.assign_order_waiter(order_id, dialog.waiter_id())
            self.bus.changed.emit("orders")
            self.refresh()
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def _new_reservation(self, table_id: int | None = None) -> None:
        dialog = ReservationDialog(self.language, self.service.tables(), self)
        if table_id is not None:
            index = dialog.table.findData(table_id)
            if index >= 0:
                dialog.table.setCurrentIndex(index)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.reserve_table(*dialog.values())
            self.bus.changed.emit("tables")
            self.refresh()
        except ValueError as error:
            QMessageBox.warning(self, tr(self.language, "error"), error_text(self.language, error))

    def _cancel_reservation(self, reservation_id: int) -> None:
        answer = QMessageBox.question(self, tr(self.language, "cancel_reservation"),
                                      tr(self.language, "cancel_reservation") + "?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.service.cancel_reservation(reservation_id)
        self.bus.changed.emit("tables")
        self.refresh()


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
        self.menu_table.currentCellChanged.connect(self.menu_selection_changed)
        menu_layout.addWidget(self.menu_table)

        self.weight_panel = QFrame()
        self.weight_panel.setObjectName("WeightPanel")
        weight_layout = QVBoxLayout(self.weight_panel)
        weight_layout.setContentsMargins(11, 9, 11, 9)
        weight_layout.setSpacing(7)
        self.weight_hint = QLabel(tr(language, "select_weight"))
        self.weight_hint.setObjectName("WeightHint")
        weight_layout.addWidget(self.weight_hint)
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self.weight_buttons: list[QPushButton] = []
        for grams in (100, 150, 200, 250, 300, 500):
            button = QPushButton(f"{grams} г")
            button.setObjectName("WeightChip")
            button.setCheckable(True)
            button.clicked.connect(partial(self.set_weight, grams))
            self.weight_buttons.append(button)
            preset_row.addWidget(button)
        preset_row.addStretch()
        weight_layout.addLayout(preset_row)
        self.weight_amount = QLabel()
        self.weight_amount.setObjectName("WeightAmount")
        weight_layout.addWidget(self.weight_amount)
        self.weight_panel.setVisible(False)
        menu_layout.addWidget(self.weight_panel)

        add_line = QHBoxLayout()
        self.quantity = QDoubleSpinBox()
        self.quantity.setRange(1, 100)
        self.quantity.setDecimals(0)
        self.quantity.setSingleStep(1)
        self.quantity.setValue(1)
        self.quantity.setPrefix(f"{tr(language, 'quantity')}: ")
        self.quantity.setMinimumWidth(175)
        self.quantity.valueChanged.connect(self.update_weight_amount)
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
        self.payment_hint = QLabel()
        self.payment_hint.setObjectName("PaymentWaiting")
        self.payment_hint.setWordWrap(True)
        order_layout.addWidget(self.payment_hint)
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
        self.weight_hint.setText(tr(language, "select_weight"))
        self.configure_quantity_for_selected(reset=False)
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
            name_cell.setData(int(Qt.ItemDataRole.UserRole) + 1, item["unit"])
            name_cell.setData(int(Qt.ItemDataRole.UserRole) + 2, item["unit_price_scaled"])
            self.menu_table.setItem(row_index, 0, name_cell)
            price = (
                f"{money(line_total_minor(item['unit_price_scaled'], 100))} / 100 г"
                if item["unit"] == "гр"
                else price_text(item["unit_price_scaled"])
            )
            self.menu_table.setItem(row_index, 1, QTableWidgetItem(price))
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

    def menu_selection_changed(
        self, current_row: int, _current_column: int, _previous_row: int, _previous_column: int
    ) -> None:
        self.configure_quantity_for_selected(reset=current_row >= 0)

    def selected_menu_data(self) -> tuple[str, int] | None:
        row = self.menu_table.currentRow()
        item = self.menu_table.item(row, 0) if row >= 0 else None
        if not item:
            return None
        return (
            str(item.data(int(Qt.ItemDataRole.UserRole) + 1)),
            int(item.data(int(Qt.ItemDataRole.UserRole) + 2)),
        )

    def configure_quantity_for_selected(self, reset: bool = True) -> None:
        selected = self.selected_menu_data()
        is_weight = bool(selected and selected[0] == "гр")
        self.quantity.blockSignals(True)
        if is_weight:
            self.quantity.setDecimals(0)
            self.quantity.setRange(10, 10_000)
            self.quantity.setSingleStep(10)
            self.quantity.setPrefix(f"{tr(self.language, 'weight')}: ")
            self.quantity.setSuffix(" г")
            if reset:
                self.quantity.setValue(200)
        else:
            self.quantity.setDecimals(0)
            self.quantity.setRange(1, 100)
            self.quantity.setSingleStep(1)
            self.quantity.setPrefix(f"{tr(self.language, 'quantity')}: ")
            self.quantity.setSuffix("")
            if reset or self.quantity.value() > 100:
                self.quantity.setValue(1)
        self.quantity.blockSignals(False)
        self.weight_panel.setVisible(is_weight)
        self.update_weight_amount()

    def set_weight(self, grams: int, _checked: bool = False) -> None:
        self.quantity.setValue(grams)

    def update_weight_amount(self, _value: float | None = None) -> None:
        selected = self.selected_menu_data()
        if not selected or selected[0] != "гр":
            return
        grams = int(self.quantity.value())
        amount = money(line_total_minor(selected[1], grams))
        self.weight_amount.setText(
            f"{tr(self.language, 'calculated_amount')}: {amount} {tr(self.language, 'somoni')}"
        )
        for button, preset in zip(self.weight_buttons, (100, 150, 200, 250, 300, 500)):
            button.setChecked(grams == preset)

    def add_selected(self) -> None:
        row = self.menu_table.currentRow()
        if row < 0 or not self.order_id:
            return
        item_id = self.menu_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        try:
            self.service.add_order_item(self.order_id, item_id, str(self.quantity.value()))
            self.configure_quantity_for_selected(reset=True)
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
        if order["waiter_name"]:
            meta_parts.append(f"{tr(self.language, 'served_by')}: {order['waiter_name']}")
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
        all_ready = bool(items) and all(item["kitchen_status"] == "ready" for item in items)
        self.pay_button.setEnabled(all_ready)
        self.pay_button.setToolTip("" if all_ready else tr(self.language, "payment_waiting_kitchen"))
        self.payment_hint.setVisible(bool(items) and not all_ready)
        self.payment_hint.setText(tr(self.language, "payment_waiting_kitchen"))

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
    order_ready = Signal(str)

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
            status_name = item["kitchen_status"]
            card.setObjectName("KitchenReady" if status_name == "ready" else "KitchenCard")
            card.setStyleSheet(f"QFrame#{card.objectName()} {{ border-left: 7px solid {colors[status_name]}; }}")
            card.setMinimumHeight(190)
            layout = QVBoxLayout(card)
            layout.setContentsMargins(16, 14, 16, 14)
            layout.setSpacing(8)
            table = item["table_tj"] if self.language == "tj" else item["table_ru"]
            if item["order_type"] != "dine_in":
                table = f"{tr(self.language, item['order_type'])} · {tr(self.language, 'order')} №{item['order_id']}"
            name = item["name_tj"] if self.language == "tj" else item["name_ru"]
            table_label = QLabel(table)
            table_label.setObjectName("PageHint")
            dish = QLabel(name)
            dish.setObjectName("TableName")
            dish.setWordWrap(True)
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
            state = QLabel(tr(self.language, item["kitchen_status"]))
            state.setObjectName("KitchenStatusReady" if status_name == "ready" else "KitchenStatus")
            layout.addWidget(state)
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
        ready_order = self.service.advance_kitchen_item(item_id)
        self.bus.changed.emit("kitchen")
        if ready_order:
            if ready_order["order_type"] == "dine_in":
                announcement = f"{ready_order['table_ru']}. Заказ готов!"
            else:
                announcement = f"Заказ номер {ready_order['id']} готов!"
            self.order_ready.emit(announcement)


class SalesTrendChart(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.rows = []
        self.empty_text = ""
        self.setMinimumHeight(210)

    def set_data(self, rows, empty_text: str) -> None:
        self.rows = list(reversed(rows))
        self.empty_text = empty_text
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        chart = QRectF(54, 18, max(10, self.width() - 74), max(10, self.height() - 52))
        if not self.rows:
            painter.setPen(QColor("#82958d"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            return

        maximum = max(1, max(int(row["total_minor"]) for row in self.rows))
        painter.setPen(QPen(QColor("#e8efeb"), 1))
        for step in range(5):
            y = chart.top() + chart.height() * step / 4
            painter.drawLine(QPointF(chart.left(), y), QPointF(chart.right(), y))
            value = maximum * (4 - step) / 4
            painter.setPen(QColor("#8a9b94"))
            painter.drawText(QRectF(0, y - 9, 47, 18), Qt.AlignmentFlag.AlignRight, f"{value / 100:.0f}")
            painter.setPen(QPen(QColor("#e8efeb"), 1))

        count = len(self.rows)
        points: list[QPointF] = []
        for index, row in enumerate(self.rows):
            x = chart.center().x() if count == 1 else chart.left() + chart.width() * index / (count - 1)
            y = chart.bottom() - chart.height() * int(row["total_minor"]) / maximum
            points.append(QPointF(x, y))

        line_path = QPainterPath(points[0])
        for point in points[1:]:
            line_path.lineTo(point)
        area_path = QPainterPath(line_path)
        area_path.lineTo(points[-1].x(), chart.bottom())
        area_path.lineTo(points[0].x(), chart.bottom())
        area_path.closeSubpath()
        gradient = QLinearGradient(0, chart.top(), 0, chart.bottom())
        gradient.setColorAt(0, QColor(39, 169, 116, 80))
        gradient.setColorAt(1, QColor(39, 169, 116, 4))
        painter.fillPath(area_path, gradient)
        painter.setPen(QPen(QColor("#1b9b68"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(line_path)
        painter.setBrush(QColor("#ffffff"))
        painter.setPen(QPen(QColor("#1b9b68"), 2))
        for point in points:
            painter.drawEllipse(point, 3.4, 3.4)

        label_indexes = sorted({0, count // 2, count - 1})
        painter.setPen(QColor("#7b8f87"))
        for index in label_indexes:
            label = str(self.rows[index]["day"])[5:]
            painter.drawText(
                QRectF(points[index].x() - 34, chart.bottom() + 8, 68, 20),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )


class OrderTypeDonut(QWidget):
    COLORS = {"dine_in": "#20a572", "takeaway": "#f0a43a", "delivery": "#7c65d1"}

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.rows = []
        self.language = "tj"
        self.empty_text = ""
        self.setMinimumSize(285, 210)

    def set_data(self, rows, language: str, empty_text: str) -> None:
        self.rows = list(rows)
        self.language = language
        self.empty_text = empty_text
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        total = sum(int(row["orders_count"]) for row in self.rows)
        if not total:
            painter.setPen(QColor("#82958d"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            return
        diameter = min(138, self.height() - 48, int(self.width() * 0.48))
        ring = QRectF(18, (self.height() - diameter) / 2, diameter, diameter)
        start = 90 * 16
        for row in self.rows:
            count = int(row["orders_count"])
            span = -round(360 * 16 * count / total)
            color = QColor(self.COLORS.get(row["order_type"], "#8aa59a"))
            painter.setPen(QPen(color, 18, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(ring.adjusted(10, 10, -10, -10), start, span)
            start += span
        painter.setPen(QColor("#183b31"))
        font = painter.font()
        font.setPointSize(17)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(ring, Qt.AlignmentFlag.AlignCenter, str(total))

        font.setPointSize(9)
        font.setBold(False)
        painter.setFont(font)
        legend_x = ring.right() + 22
        legend_y = max(22, self.height() / 2 - len(self.rows) * 25)
        for index, row in enumerate(self.rows):
            y = legend_y + index * 50
            color = QColor(self.COLORS.get(row["order_type"], "#8aa59a"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(legend_x + 5, y + 7), 5, 5)
            painter.setPen(QColor("#405c52"))
            painter.drawText(
                QRectF(legend_x + 17, y - 2, self.width() - legend_x - 20, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                tr(self.language, row["order_type"]),
            )
            painter.setPen(QColor("#7b8f87"))
            count = int(row["orders_count"])
            painter.drawText(
                QRectF(legend_x + 17, y + 17, self.width() - legend_x - 20, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"{count} · {count / total:.0%}",
            )


class SummaryCard(QFrame):
    clicked = Signal()

    def __init__(self, title: str, clickable: bool = False, accent: str = "#20a572") -> None:
        super().__init__()
        self.clickable = clickable
        self.setObjectName("SummaryCardClickable" if clickable else "SummaryCard")
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(105)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(4)
        title_row = QHBoxLayout()
        marker = QLabel("●")
        marker.setStyleSheet(f"color: {accent}; font-size: 11px;")
        self.title = QLabel(title)
        self.title.setObjectName("DashboardMetricTitle")
        title_row.addWidget(marker)
        title_row.addWidget(self.title)
        title_row.addStretch()
        self.value = QLabel("0")
        self.value.setObjectName("DashboardValue")
        layout.addLayout(title_row)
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
        root.setSpacing(13)
        top = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.title = QLabel(tr(language, "reports"))
        self.title.setObjectName("PageTitle")
        self.hint = QLabel(tr(language, "reports_hint"))
        self.hint.setObjectName("PageHint")
        title_box.addWidget(self.title)
        title_box.addWidget(self.hint)
        self.period_label = QLabel(tr(language, "period"))
        self.period_label.setObjectName("PageHint")
        self.period = QComboBox()
        self.period.setObjectName("PeriodCombo")
        self.period.addItem(tr(language, "today"), 1)
        self.period.addItem(tr(language, "last_7_days"), 7)
        self.period.addItem(tr(language, "last_30_days"), 30)
        self.period.addItem(tr(language, "all_time"), 0)
        self.period.setCurrentIndex(2)
        self.refresh_button = QPushButton(tr(language, "refresh"))
        self.refresh_button.setObjectName("SecondaryButton")
        self.refresh_button.clicked.connect(self.refresh)
        self.export_button = QPushButton(tr(language, "export_excel"))
        self.export_button.setObjectName("SecondaryButton")
        self.export_button.clicked.connect(self.export_excel)
        top.addLayout(title_box)
        top.addStretch()
        top.addWidget(self.period_label)
        top.addWidget(self.period)
        top.addWidget(self.export_button)
        top.addWidget(self.refresh_button)
        root.addLayout(top)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.orders_card = SummaryCard(tr(language, "orders"), clickable=True, accent="#20a572")
        self.orders_card.setToolTip(tr(language, "order_history"))
        self.orders_card.clicked.connect(self.open_period_orders)
        self.sales_card = SummaryCard(tr(language, "sales"), accent="#f0a43a")
        self.service_card = SummaryCard(tr(language, "service_total"), accent="#4f8edc")
        self.total_card = SummaryCard(tr(language, "grand_total"), accent="#7c65d1")
        for card in (self.orders_card, self.sales_card, self.service_card, self.total_card):
            cards.addWidget(card)
        root.addLayout(cards)

        overview_page = QWidget()
        overview_layout = QVBoxLayout(overview_page)
        overview_layout.setContentsMargins(8, 10, 8, 8)
        overview_layout.setSpacing(10)
        visual_row = QHBoxLayout()
        visual_row.setSpacing(10)
        trend_card = QFrame()
        trend_card.setObjectName("DashboardPanel")
        trend_layout = QVBoxLayout(trend_card)
        trend_title = QLabel(tr(language, "sales_trend"))
        trend_title.setObjectName("DashboardPanelTitle")
        self.trend_title = trend_title
        self.trend_chart = SalesTrendChart()
        trend_layout.addWidget(trend_title)
        trend_layout.addWidget(self.trend_chart, 1)
        donut_card = QFrame()
        donut_card.setObjectName("DashboardPanel")
        donut_layout = QVBoxLayout(donut_card)
        donut_title = QLabel(tr(language, "order_distribution"))
        donut_title.setObjectName("DashboardPanelTitle")
        self.donut_title = donut_title
        self.type_donut = OrderTypeDonut()
        donut_layout.addWidget(donut_title)
        donut_layout.addWidget(self.type_donut, 1)
        visual_row.addWidget(trend_card, 2)
        visual_row.addWidget(donut_card, 1)
        overview_layout.addLayout(visual_row, 3)

        recent_card = QFrame()
        recent_card.setObjectName("DashboardPanel")
        recent_layout = QVBoxLayout(recent_card)
        recent_header = QHBoxLayout()
        self.recent_title = QLabel(tr(language, "recent_orders"))
        self.recent_title.setObjectName("DashboardPanelTitle")
        recent_header.addWidget(self.recent_title)
        recent_header.addStretch()
        recent_layout.addLayout(recent_header)
        self.recent_table = QTableWidget(0, 5)
        self.recent_table.setObjectName("DashboardTable")
        self.recent_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.recent_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.recent_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.setShowGrid(False)
        self.recent_table.setMaximumHeight(205)
        recent_header_view = self.recent_table.horizontalHeader()
        for column in (0, 1, 3):
            recent_header_view.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        recent_header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        recent_header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.cellDoubleClicked.connect(self.open_recent_order)
        recent_layout.addWidget(self.recent_table)
        overview_layout.addWidget(recent_card, 2)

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

        self.waiter_report = QTableWidget(0, 5)
        self.waiter_report.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.waiter_report.setAlternatingRowColors(True)
        self.waiter_report.verticalHeader().setVisible(False)
        waiter_header = self.waiter_report.horizontalHeader()
        for column in range(5):
            waiter_header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        waiters_page = QWidget()
        waiters_layout = QVBoxLayout(waiters_page)
        waiters_layout.setContentsMargins(0, 8, 0, 0)
        waiters_layout.addWidget(self.waiter_report)

        self.report_tabs = QTabWidget()
        self.report_tabs.setObjectName("ReportTabs")
        self.report_tabs.addTab(overview_page, tr(language, "overview"))
        self.report_tabs.addTab(daily_page, tr(language, "by_days"))
        self.report_tabs.addTab(tables_page, tr(language, "by_tables"))
        self.report_tabs.addTab(types_page, tr(language, "by_order_types"))
        self.report_tabs.addTab(waiters_page, tr(language, "waiters"))
        root.addWidget(self.report_tabs)
        bus.changed.connect(self.on_changed)
        bus.language_changed.connect(self.set_language)
        self.period.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def on_changed(self, area: str) -> None:
        if self.isVisible() and area in {"payment", "reports"}:
            self.refresh()

    def set_language(self, language: str) -> None:
        self.language = language
        self.title.setText(tr(language, "reports"))
        self.hint.setText(tr(language, "reports_hint"))
        self.period_label.setText(tr(language, "period"))
        period_keys = ("today", "last_7_days", "last_30_days", "all_time")
        for index, key in enumerate(period_keys):
            self.period.setItemText(index, tr(language, key))
        self.orders_card.title.setText(tr(language, "orders"))
        self.orders_card.setToolTip(tr(language, "order_history"))
        self.sales_card.title.setText(tr(language, "sales"))
        self.service_card.title.setText(tr(language, "service_total"))
        self.total_card.title.setText(tr(language, "grand_total"))
        self.export_button.setText(tr(language, "export_excel"))
        self.refresh_button.setText(tr(language, "refresh"))
        self.trend_title.setText(tr(language, "sales_trend"))
        self.donut_title.setText(tr(language, "order_distribution"))
        self.recent_title.setText(tr(language, "recent_orders"))
        self.report_tabs.setTabText(0, tr(language, "overview"))
        self.report_tabs.setTabText(1, tr(language, "by_days"))
        self.report_tabs.setTabText(2, tr(language, "by_tables"))
        self.report_tabs.setTabText(3, tr(language, "by_order_types"))
        self.report_tabs.setTabText(4, tr(language, "waiters"))
        self.refresh()

    def period_days(self) -> int | None:
        days = int(self.period.currentData() or 0)
        return days or None

    def refresh(self) -> None:
        period_days = self.period_days()
        rows, totals = self.service.report_rows(period_days)
        self.orders_card.value.setText(str(totals["orders_count"]))
        self.sales_card.value.setText(money(totals["subtotal_minor"]))
        self.service_card.value.setText(money(totals["service_minor"]))
        self.total_card.value.setText(money(totals["total_minor"]))
        self.trend_chart.set_data(rows, tr(self.language, "no_report_data"))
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
            f"{self.period.currentText()}: {totals['orders_count']} · "
            f"{tr(self.language, 'total')}: {money(totals['total_minor'])} {tr(self.language, 'somoni')}"
        )
        table_rows = self.service.report_table_rows(period_days)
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
        type_rows = self.service.report_order_type_rows(period_days)
        self.type_donut.set_data(type_rows, self.language, tr(self.language, "no_report_data"))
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

        waiter_rows = self.service.waiter_report_rows(period_days)
        self.waiter_report.setHorizontalHeaderLabels([
            tr(self.language, "waiters"), tr(self.language, "orders"), tr(self.language, "tables_admin"),
            tr(self.language, "sales"), tr(self.language, "waiter_wage"),
        ])
        self.waiter_report.setRowCount(len(waiter_rows))
        for row_index, row in enumerate(waiter_rows):
            values = [row["waiter_name"], row["orders_count"], row["tables_count"],
                      money(row["revenue_minor"]), money(row["wage_minor"])]
            for column, value in enumerate(values):
                self.waiter_report.setItem(row_index, column, QTableWidgetItem(str(value)))

        recent_orders = self.service.report_orders(period_days=period_days, limit=8)
        self.recent_table.setHorizontalHeaderLabels([
            "№", tr(self.language, "order_type"), tr(self.language, "customer"),
            tr(self.language, "paid_time"), tr(self.language, "total"),
        ])
        self.recent_table.setRowCount(len(recent_orders))
        for row_index, order in enumerate(recent_orders):
            table_name = order["table_tj"] if self.language == "tj" else order["table_ru"]
            customer = order["customer_name"] or table_name or "—"
            closed_at = str(order["closed_at"] or "")
            paid_at = closed_at.replace("T", " ")[:16] or "—"
            values = [
                order["id"], tr(self.language, order["order_type"]), customer,
                paid_at, money(order["total_minor"]),
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, closed_at[:10])
                    font = cell.font()
                    font.setBold(True)
                    cell.setFont(font)
                    cell.setForeground(QColor("#087a50"))
                self.recent_table.setItem(row_index, column, cell)

    def open_day_orders(self, row: int, column: int) -> None:
        if column != 1:
            return
        day_item = self.table.item(row, 0)
        if day_item:
            self.open_orders(day_item.text())

    def open_orders_header(self, column: int) -> None:
        if column == 1:
            self.open_orders(None)

    def open_period_orders(self) -> None:
        self.open_orders(None)

    def open_orders(self, day: str | None = None) -> None:
        OrderHistoryDialog(
            self.service,
            self.language,
            day,
            self,
            period_days=None if day else self.period_days(),
        ).exec()

    def open_recent_order(self, row: int, _column: int) -> None:
        order_item = self.recent_table.item(row, 0)
        if order_item:
            self.open_orders(order_item.data(Qt.ItemDataRole.UserRole))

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
            period_days=self.period_days(),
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
            period_days=self.period_days(),
        ).exec()

    def export_excel(self) -> None:
        file_name, _ = QFileDialog.getSaveFileName(
            self, tr(self.language, "export_excel"), "report.xlsx", "Excel (*.xlsx)"
        )
        if not file_name:
            return
        try:
            destination = self.service.export_reports(
                file_name, self.language, period_days=self.period_days()
            )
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
