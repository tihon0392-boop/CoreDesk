import os
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QPropertyAnimation, QEasingCurve, Signal, QFileInfo
from PySide6.QtGui import QIcon, QAction, QPixmap, QPainter, QPen, QColor
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLineEdit, QStackedWidget, QLabel, QFrame, QScrollArea,
    QFileIconProvider, QMenu, QSystemTrayIcon, QApplication, QMessageBox
)

from backend.explorer_hook import ExplorerWindowInterceptor
from backend.process_watcher import BlackWindowWatcher
from database.storage import Storage
from ui.candidates_view import CandidatesView
from ui.explorer_view import ExplorerView
from ui.monitor_view import MonitorView
from ui.style_editor import StyleEditorView
from ui.watcher_view import WatcherView
from ui.theme_manager import get_theme_palette, build_app_stylesheet
from ui.app_icon import create_app_icon, ensure_ico_file, apply_windows_titlebar_theme




def make_search_icon(color_hex: str = "#d4d4d8") -> QIcon:
    pix = QPixmap(20, 20)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color_hex), 1.8)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.drawEllipse(3, 3, 10, 10)
    painter.drawLine(12, 12, 17, 17)
    painter.end()
    return QIcon(pix)


class PinnedShelfWidget(QFrame):
    open_folder_requested = Signal(str)

    def __init__(self, storage: Storage, parent=None):
        super().__init__(parent)
        self.storage = storage
        self.icon_provider = QFileIconProvider()
        self.setAcceptDrops(True)
        self.setObjectName("PinnedShelf")
        self.setFixedHeight(52)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(6, 4, 6, 4)
        main_layout.setSpacing(6)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll.setStyleSheet("background: transparent;")

        self.container = QWidget()
        self.container.setStyleSheet("background: transparent;")
        self.items_layout = QHBoxLayout(self.container)
        self.items_layout.setContentsMargins(0, 0, 0, 0)
        self.items_layout.setSpacing(6)
        self.items_layout.addStretch()

        self.scroll.setWidget(self.container)
        main_layout.addWidget(self.scroll)
        self.reload_items()

    def reload_items(self):
        while self.items_layout.count() > 1:
            item = self.items_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        items = self.storage.get_pinned_items()
        if not items:
            hint = QLabel("Перетащите сюда программы, папки или файлы для быстрого запуска")
            hint.setObjectName("MutedHintLabel")
            hint.setStyleSheet("font-size: 12px; padding-left: 6px;")
            self.items_layout.insertWidget(0, hint)
            return

        for idx, data in enumerate(items):
            btn = self._create_pinned_button(data)
            self.items_layout.insertWidget(idx, btn)

    def _create_pinned_button(self, data: dict) -> QPushButton:
        path = data["path"]
        title = data["title"]
        btn = QPushButton(title)
        btn.setObjectName("PinnedBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(34)
        btn.setToolTip(path)

        custom_icon = self.storage.get_custom_icon(path) or data.get("custom_icon")
        if custom_icon and os.path.exists(custom_icon):
            btn.setIcon(QIcon(custom_icon))
        elif os.path.exists(path):
            btn.setIcon(self.icon_provider.icon(QFileInfo(path)))
        btn.setIconSize(QSize(18, 18))

        btn.clicked.connect(lambda _=False, p=path: self._launch_item(p))
        btn.setContextMenuPolicy(Qt.CustomContextMenu)
        btn.customContextMenuRequested.connect(lambda pos, b=btn, p=path: self._show_context_menu(b, pos, p))
        return btn

    def _launch_item(self, path: str):
        if not os.path.exists(path):
            QMessageBox.warning(self, "Объект не найден", f"Путь больше не существует:\n{path}")
            return
        if os.path.isdir(path):
            self.open_folder_requested.emit(path)
        else:
            os.startfile(path)

    def _show_context_menu(self, btn: QPushButton, pos, path: str):
        menu = QMenu(self)
        unpin_action = QAction("Открепить с верхней полки", self)
        unpin_action.triggered.connect(lambda: self._unpin(path))
        menu.addAction(unpin_action)
        menu.exec(btn.mapToGlobal(pos))

    def _unpin(self, path: str):
        self.storage.remove_pinned_item(path)
        self.reload_items()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            local_path = url.toLocalFile()
            if local_path and os.path.exists(local_path):
                title = Path(local_path).stem or local_path
                self.storage.add_pinned_item(title, local_path)
        self.reload_items()


class CollapsibleSearchBar(QWidget):
    search_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_expanded = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Поиск...")
        self.input.setFixedHeight(34)
        self.input.setMaximumWidth(0)
        self.input.setObjectName("TopSearchInput")
        self.input.textChanged.connect(self.search_changed.emit)
        self.input.installEventFilter(self)

        self.btn = QPushButton()
        self.btn.setIcon(make_search_icon())
        self.btn.setIconSize(QSize(18, 18))
        self.btn.setObjectName("SearchToggleBtn")
        self.btn.setFixedSize(36, 34)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setToolTip("Поиск")
        self.btn.clicked.connect(self.toggle)

        layout.addWidget(self.input)
        layout.addWidget(self.btn)

        self.anim = QPropertyAnimation(self.input, b"maximumWidth")
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)

    def toggle(self):
        self.collapse() if self.is_expanded else self.expand()

    def expand(self):
        self.is_expanded = True
        self.anim.stop()
        self.anim.setStartValue(self.input.maximumWidth())
        self.anim.setEndValue(260)
        self.anim.start()
        self.input.setFocus()

    def collapse(self):
        self.is_expanded = False
        self.anim.stop()
        self.anim.setStartValue(self.input.maximumWidth())
        self.anim.setEndValue(0)
        self.anim.start()

    def eventFilter(self, obj, event):
        if obj is self.input:
            if event.type() == event.Type.KeyPress and event.key() == Qt.Key_Escape:
                self.input.clear()
                self.collapse()
                return True
            if event.type() == event.Type.FocusOut and not self.input.text().strip():
                self.collapse()
        return super().eventFilter(obj, event)


class CoreDeskMainWindow(QMainWindow):
    def __init__(self, storage: Storage, initial_path: str | None = None):
        super().__init__()
        self.storage = storage
        self.setWindowTitle("CoreDesk")
        self.resize(1280, 780)

        self._build_ui()
        self._setup_tray()
        self.apply_theme()
        self.update_tray_hint()

        self.watcher = BlackWindowWatcher(self.storage, self)
        self.watcher.window_caught.connect(lambda _: self.watcher_page.reload_all())
        self.watcher.start()

        self.exp_interceptor = ExplorerWindowInterceptor(self.storage, self)
        self.exp_interceptor.folder_intercepted.connect(self._on_explorer_intercepted)
        self.exp_interceptor.start()

        if initial_path and os.path.exists(initial_path):
            self.handle_external_open(initial_path)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(52)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(6, 0, 10, 0)
        top_layout.setSpacing(8)

        self.pinned_shelf = PinnedShelfWidget(self.storage)
        self.pinned_shelf.open_folder_requested.connect(self.open_path_in_explorer)

        self.search_bar = CollapsibleSearchBar()
        self.search_bar.search_changed.connect(self._on_global_search)

        top_layout.addWidget(self.pinned_shelf, stretch=1)
        top_layout.addWidget(self.search_bar)
        root_layout.addWidget(top_bar)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("LeftSidebar")
        self.sidebar.setFixedWidth(210)
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(10, 12, 10, 12)
        side_layout.setSpacing(4)

        sp = self.style().StandardPixmap
        self.nav_buttons: list[QPushButton] = []
        sections = [
            ("Проводник", sp.SP_DirIcon, 0),
            ("ОЗУ и Диск", sp.SP_ComputerIcon, 1),
            ("Под удаление", sp.SP_TrashIcon, 2),
            ("Чёрные окна", sp.SP_BrowserStop, 3),
            ("Стиль и Эмблемы", sp.SP_FileDialogDetailedView, 4),
        ]

        for text, icon_enum, idx in sections:
            btn = QPushButton(f"  {text}")
            btn.setIcon(self.style().standardIcon(icon_enum))
            btn.setIconSize(QSize(16, 16))
            btn.setObjectName("NavBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(40)
            btn.clicked.connect(lambda _=False, i=idx: self.switch_section(i))
            side_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        self.chaos_side_btn = QPushButton("  Разобрать хаос")
        self.chaos_side_btn.setIcon(self.style().standardIcon(sp.SP_FileDialogListView))
        self.chaos_side_btn.setIconSize(QSize(16, 16))
        self.chaos_side_btn.setObjectName("NavActionBtn")
        self.chaos_side_btn.setCursor(Qt.PointingHandCursor)
        self.chaos_side_btn.setFixedHeight(40)
        self.chaos_side_btn.clicked.connect(self._on_chaos_clicked)
        side_layout.addWidget(self.chaos_side_btn)

        side_layout.addStretch()

        self.tray_hint = QLabel("При закрытии: работа в фоне")
        self.tray_hint.setObjectName("MutedHintLabel")
        self.tray_hint.setStyleSheet("font-size: 11px; padding-left: 6px;")
        side_layout.addWidget(self.tray_hint)

        self.pages = QStackedWidget()
        self.pages.setObjectName("WorkspaceStack")

        self.explorer_page = ExplorerView(self.storage, self)
        self.monitor_page = MonitorView(self.storage, self)
        self.candidates_page = CandidatesView(self.storage, self)
        self.watcher_page = WatcherView(self.storage, self)
        self.style_page = StyleEditorView(self.storage, self)

        for page in (self.explorer_page, self.monitor_page, self.candidates_page, self.watcher_page, self.style_page):
            self.pages.addWidget(page)

        body_layout.addWidget(self.sidebar)
        body_layout.addWidget(self.pages, stretch=1)
        root_layout.addWidget(body, stretch=1)

        self.switch_section(0)

    def switch_section(self, index: int):
        self.pages.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)

    def _on_chaos_clicked(self):
        self.switch_section(0)
        self.explorer_page.open_chaos_menu()

    def open_path_in_explorer(self, path: str, new_tab: bool = False):
        self.switch_section(0)
        if new_tab:
            self.explorer_page.add_tab(path)
        else:
            self.explorer_page.open_path(path)

    def handle_external_open(self, payload: str):
        self.show_and_activate()
        if not payload or payload == "__SHOW__":
            return
        if payload == "__THIS_PC__" or os.path.isdir(payload):
            self.open_path_in_explorer(payload, new_tab=True)
        elif os.path.exists(payload):
            self.open_path_in_explorer(os.path.dirname(payload), new_tab=True)

    def _on_global_search(self, text: str):
        current = self.pages.currentWidget()
        if hasattr(current, "apply_search"):
            current.apply_search(text)

    def _setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))
        icon = create_app_icon(self.storage.get_setting("accent_color", "#3b82f6"))
        self.setWindowIcon(icon)
        QApplication.instance().setWindowIcon(icon)
        self.tray_icon.setIcon(icon)


        tray_menu = QMenu()
        open_act = QAction("Открыть", self)
        open_act.triggered.connect(self.show_and_activate)

        quit_act = QAction("Выйти полностью", self)
        quit_act.triggered.connect(self.quit_application)

        tray_menu.addAction(open_act)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_act)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.show_and_activate()

    def show_and_activate(self):
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def update_tray_hint(self):
        keep_bg = self.storage.get_setting("close_to_tray", "1") == "1"
        self.tray_hint.setText("При закрытии: работа в фоне" if keep_bg else "При закрытии: полный выход")

    def closeEvent(self, event):
        if self.storage.get_setting("close_to_tray", "1") == "1":
            event.ignore()
            self.hide()
            return
        event.accept()
        self.quit_application()

    def quit_application(self):
        if hasattr(self, "watcher"):
            self.watcher.stop()
        if hasattr(self, "exp_interceptor"):
            self.exp_interceptor.stop()
        if getattr(self.monitor_page, "worker", None) and self.monitor_page.worker.isRunning():
            self.monitor_page.worker.wait(800)
        self.tray_icon.hide()
        self.storage.close()
        QApplication.instance().quit()

    def _on_explorer_intercepted(self, folder_path: str):
        self.show_and_activate()
        self.open_path_in_explorer(folder_path, new_tab=True)

    def showEvent(self, event):
        super().showEvent(event)
        p = get_theme_palette(self.storage)
        apply_windows_titlebar_theme(int(self.winId()), p["bg_bar"], p["is_light"])

    def apply_theme(self):
        p = get_theme_palette(self.storage)
        icon = create_app_icon(p["accent"])
        self.setWindowIcon(icon)
        QApplication.instance().setWindowIcon(icon)
        if hasattr(self, "tray_icon"):
            self.tray_icon.setIcon(icon)
        ensure_ico_file(self.storage.data_dir / "app_icon.ico", p["accent"])
        apply_windows_titlebar_theme(int(self.winId()), p["bg_bar"], p["is_light"])

        self.search_bar.btn.setIcon(make_search_icon(p["text"]))
        self.setStyleSheet(build_app_stylesheet(p))
        if hasattr(self, "explorer_page"):
            self.explorer_page.refresh_theme_icons()
        if hasattr(self, "monitor_page"):
            self.monitor_page._render_table()
        if hasattr(self, "candidates_page"):
            self.candidates_page._render_table()
        if hasattr(self, "watcher_page"):
            self.watcher_page._render()
