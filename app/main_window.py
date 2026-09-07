from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QLocale, QPropertyAnimation, QTimer, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtTextToSpeech import QTextToSpeech
from PySide6.QtWidgets import QApplication, QButtonGroup, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .branding import active_icon, active_logo_path, apply_branding
from .config import APP_NAME, APP_VERSION
from .i18n import tr
from .dialogs import NetworkDialog
from .pages import DataBus, HallPage, KitchenPage, OrderPage, ReportsPage, SettingsPage
from .services import PosService
from .network import NetworkHub


class AnimatedStackedWidget(QStackedWidget):
    """Одна короткая opacity-анимация; скрытые страницы не отрисовываются."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._animation: QPropertyAnimation | None = None

    def transition_to(self, index: int) -> None:
        if index == self.currentIndex():
            return
        if self._animation:
            self._animation.stop()
        super().setCurrentIndex(index)
        target = self.widget(index)
        effect = QGraphicsOpacityEffect(target)
        target.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(135)
        animation.setStartValue(0.35)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        def finish() -> None:
            if target.graphicsEffect() is effect:
                target.setGraphicsEffect(None)

        animation.finished.connect(finish)
        self._animation = animation
        animation.start()


class MainWindow(QMainWindow):
    def __init__(self, service: PosService) -> None:
        super().__init__()
        self.service = service
        self.language = service.setting("language", "tj")
        if self.language not in {"tj", "ru"}:
            self.language = "tj"
        self.bus = DataBus()
        self.network = NetworkHub(service=service, parent=self)
        self.network.remote_changed.connect(self.bus.changed.emit)
        self.network.peer_found.connect(self.show_peer_notification)
        self.network.peer_lost.connect(self.show_peer_left_notification)
        self.setWindowTitle(APP_NAME)
        icon = active_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.resize(1280, 800)
        self.setMinimumSize(1024, 650)
        root = QWidget()
        root.setObjectName("AppRoot")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._create_sidebar())
        self.stack = AnimatedStackedWidget()
        self.stack.setContentsMargins(20, 18, 20, 18)
        self.hall = HallPage(service, self.bus, self.language)
        self.kitchen = KitchenPage(service, self.bus, self.language)
        self.reports = ReportsPage(service, self.bus, self.language)
        self.settings = SettingsPage(service, self.bus, self.language)
        self.order = OrderPage(service, self.bus, self.language)
        for page in (self.hall, self.kitchen, self.reports, self.settings, self.order):
            self.stack.addWidget(page)
        layout.addWidget(self.stack, 1)
        self.hall.table_opened.connect(self.open_order)
        self.kitchen.order_ready.connect(self.announce_ready_order)
        self.order.back_requested.connect(self.show_hall)
        self.nav_buttons[0].setChecked(True)
        self.bus.changed.connect(self.on_data_changed)
        self.bus.changed.connect(self.network.broadcast_changed)
        self.speech = QTextToSpeech(self)
        self.speech.setLocale(QLocale(QLocale.Language.Russian, QLocale.Country.Russia))
        self.speech.setRate(-0.08)
        self.speech.setVolume(1.0)

    def announce_ready_order(self, message: str) -> None:
        self.speech.stop()
        self.speech.say(message)

    def _create_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 18)
        brand_row = QHBoxLayout()
        self.logo_label = QLabel()
        self.logo_label.setObjectName("LogoMark")
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_label.setFixedSize(44, 44)
        icon_path = active_logo_path()
        if icon_path.exists():
            self.logo_label.setPixmap(
                QPixmap(str(icon_path)).scaled(
                    44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
        else:
            self.logo_label.setText("BN")
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand = QLabel("Боғи Ноз")
        brand.setObjectName("Brand")
        brand_sub = QLabel("RESTAURANT · POS")
        brand_sub.setObjectName("BrandSub")
        brand_box.addWidget(brand)
        brand_box.addWidget(brand_sub)
        brand_row.addWidget(self.logo_label)
        brand_row.addLayout(brand_box, 1)
        layout.addLayout(brand_row)
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for index, key in enumerate(("hall", "kitchen", "reports", "settings")):
            button = QPushButton(tr(self.language, key))
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, page=index: self._navigate(page))
            self.button_group.addButton(button, index)
            self.nav_buttons.append(button)
            layout.addWidget(button)
        layout.addStretch()
        self.language_button = QPushButton(tr(self.language, "language"))
        self.language_button.setObjectName("LanguageButton")
        self.language_button.clicked.connect(self.toggle_language)
        self.network_button = QPushButton(tr(self.language, "network_title"))
        self.network_button.setObjectName("LanguageButton")
        self.network_button.clicked.connect(self.open_network)
        layout.addWidget(self.network_button)
        self.network_notice = QLabel()
        self.network_notice.setObjectName("NetworkNotice")
        self.network_notice.setWordWrap(True)
        self.network_notice.hide()
        layout.addWidget(self.network_notice)
        layout.addWidget(self.language_button)
        version = QLabel(f"v{APP_VERSION.rsplit('.', 1)[0]} · LOCAL")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version.setStyleSheet("color: #79a995; font-size: 11px; padding-top: 8px;")
        layout.addWidget(version)
        return sidebar

    def _navigate(self, index: int) -> None:
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
            self.open_detached_page(index)
        else:
            self.show_page(index)

    def open_detached_page(self, index: int) -> None:
        pages = (HallPage, KitchenPage, ReportsPage, SettingsPage)
        keys = ("hall", "kitchen", "reports", "settings")
        window = QMainWindow(self)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        window.setWindowTitle(f"{tr(self.language, keys[index])} · {APP_NAME}")
        page = pages[index](self.service, self.bus, self.language)
        window.setCentralWidget(page)
        window.resize(1100, 760)
        window.show()
        if not hasattr(self, "detached_windows"):
            self.detached_windows = []
        self.detached_windows.append(window)
        window.destroyed.connect(lambda: self.detached_windows.remove(window) if window in self.detached_windows else None)

    def show_page(self, index: int) -> None:
        self.stack.transition_to(index)
        if index == 0:
            self.hall.refresh()
        elif index == 1:
            self.kitchen.refresh()
        elif index == 2:
            self.reports.refresh()

    def show_hall(self) -> None:
        self.nav_buttons[0].setChecked(True)
        self.show_page(0)

    def open_order(self, order_id: int) -> None:
        self.button_group.setExclusive(False)
        for button in self.nav_buttons:
            button.setChecked(False)
        self.button_group.setExclusive(True)
        self.order.load_order(order_id)
        self.stack.transition_to(self.stack.indexOf(self.order))

    def toggle_language(self) -> None:
        self.language = "ru" if self.language == "tj" else "tj"
        for button, key in zip(self.nav_buttons, ("hall", "kitchen", "reports", "settings")):
            button.setText(tr(self.language, key))
        self.language_button.setText(tr(self.language, "language"))
        self.network_button.setText(tr(self.language, "network_title"))
        self.bus.language_changed.emit(self.language)

    def open_network(self) -> None:
        dialog = NetworkDialog(self.language, self.network, self)
        dialog.connected.connect(self.switch_to_remote_service)
        dialog.exec()

    def switch_to_remote_service(self, peer_id: str, username: str, password: str) -> None:
        try:
            remote = self.network.remote_service(peer_id, username, password)
        except (OSError, ValueError) as error:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, tr(self.language, "error"), str(error))
            return
        self.service = remote
        for page in (self.hall, self.kitchen, self.reports, self.settings, self.order):
            page.service = remote
        self.network_notice.setText(tr(self.language, "database_connected"))
        self.network_notice.show()
        self.show_page(0)

    def show_peer_notification(self, name: str) -> None:
        self.network_notice.setText(f"● {tr(self.language, 'device_online')}: {name}")
        self.network_notice.show()
        QTimer.singleShot(5000, self.network_notice.hide)

    def show_peer_left_notification(self, name: str) -> None:
        self.network_notice.setText(f"○ {tr(self.language, 'device_offline')}: {name}")
        self.network_notice.show()
        QTimer.singleShot(5000, self.network_notice.hide)

    def on_data_changed(self, area: str) -> None:
        if area != "branding":
            return
        icon = apply_branding()
        if not icon.isNull():
            self.setWindowIcon(icon)
        path = active_logo_path()
        if path.exists():
            self.logo_label.setText("")
            self.logo_label.setPixmap(
                QPixmap(str(path)).scaled(
                    44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
