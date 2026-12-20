import os
import subprocess
from pathlib import Path
from PySide6.QtCore import Qt, QSize, Signal, QFileInfo, QAbstractTableModel, QModelIndex, QPointF, QMimeData, QUrl
from PySide6.QtGui import QIcon, QAction, QFont, QColor, QKeySequence, QShortcut, QPixmap, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QLabel, QFrame, QTableView, QHeaderView, QGridLayout,
    QScrollArea, QProgressBar, QFileIconProvider, QMenu, QStackedWidget,
    QMessageBox, QFileDialog, QInputDialog, QFontDialog, QColorDialog,
    QSplitter, QAbstractItemView, QTabBar
)

from backend.file_engine import (
    list_directory, get_available_drives, format_bytes,
    preview_chaos_sort, execute_chaos_sort, undo_chaos_sort,
    find_folder_duplicates, move_to_trash
)
from database.storage import Storage
from ui.dialogs import PinCheckDialog, ChaosPreviewDialog, DuplicatesDialog
from ui.theme_manager import get_theme_palette

HOME_TOKEN = "__THIS_PC__"

def make_nav_icon(kind: str, color_hex: str = "#d4d4d8") -> QIcon:
    pix = QPixmap(18, 18)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color_hex), 1.7)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)

    if kind == "back":
        p.drawLine(14, 9, 4, 9)
        p.drawPolyline(QPolygonF([QPointF(8, 5), QPointF(4, 9), QPointF(8, 13)]))
    elif kind == "forward":
        p.drawLine(4, 9, 14, 9)
        p.drawPolyline(QPolygonF([QPointF(10, 5), QPointF(14, 9), QPointF(10, 13)]))
    elif kind == "up":
        p.drawLine(9, 14, 9, 4)
        p.drawPolyline(QPolygonF([QPointF(5, 8), QPointF(9, 4), QPointF(13, 8)]))
    elif kind == "refresh":
        p.drawArc(3, 3, 12, 12, 40 * 16, 290 * 16)
        p.drawPolyline(QPolygonF([QPointF(12, 3), QPointF(15, 5), QPointF(12, 7)]))
    elif kind == "more":
        p.setBrush(QColor(color_hex))
        for x in (4, 9, 14):
            p.drawEllipse(QPointF(x, 9), 1.2, 1.2)
    p.end()
    return QIcon(pix)

class FileTableModel(QAbstractTableModel):
    HEADERS = ["Имя", "Дата изменения", "Тип", "Размер"]

    def __init__(self, storage: Storage, parent=None):
        super().__init__(parent)
        self.storage = storage
        self.icon_provider = QFileIconProvider()
        self.pixmap_cache: dict[str, QIcon] = {}
        self.custom_icons_map: dict[str, str] = {}
        self.items: list[dict] = []
        self.custom_font: QFont | None = None
        self.custom_color: QColor | None = None

    def _reload_custom_icons_cache(self):
        with self.storage.lock:
            rows = self.storage.conn.execute("SELECT target_path, icon_path FROM custom_icons").fetchall()
        self.custom_icons_map = {
            os.path.normpath(r["target_path"]).lower(): r["icon_path"]
            for r in rows
            if r["icon_path"] and os.path.exists(r["icon_path"])
        }

    def set_data(self, items: list[dict], style_cfg: dict):
        self.beginResetModel()
        self._reload_custom_icons_cache()
        self.items = items
        self.custom_font = None
        if style_cfg.get("font_family") or style_cfg.get("font_size"):
            fam = style_cfg.get("font_family") or self.storage.get_setting("global_font_family", "Segoe UI")
            sz = int(style_cfg.get("font_size") or self.storage.get_setting("global_font_size", "10"))
            self.custom_font = QFont(fam, sz)
        self.custom_color = QColor(style_cfg["font_color"]) if style_cfg.get("font_color") else None
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return len(self.items)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 4

    def flags(self, index: QModelIndex):
        base = super().flags(index)
        if index.isValid():
            return base | Qt.ItemIsDragEnabled
        return base

    def mimeTypes(self) -> list[str]:
        return ["text/uri-list"]

    def mimeData(self, indexes: list[QModelIndex]) -> QMimeData:
        mime = QMimeData()
        urls = []
        seen_rows = set()
        for idx in indexes:
            if idx.isValid() and idx.row() not in seen_rows:
                seen_rows.add(idx.row())
                urls.append(QUrl.fromLocalFile(self.items[idx.row()]["path"]))
        mime.setUrls(urls)
        return mime

    def headerData(self, section: int, orientation: Qt.Orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEADERS[section]
        return None

    def get_static_icon(self, item: dict) -> QIcon:
        path = item["path"]
        norm_key = os.path.normpath(path).lower()
        custom = self.custom_icons_map.get(norm_key)
        if custom:
            key = f"custom:{custom}"
            if key not in self.pixmap_cache:
                self.pixmap_cache[key] = QIcon(QIcon(custom).pixmap(20, 20))
            return self.pixmap_cache[key]

        if item["is_dir"]:
            if "dir" not in self.pixmap_cache:
                self.pixmap_cache["dir"] = QIcon(self.icon_provider.icon(QFileIconProvider.Folder).pixmap(20, 20))
            return self.pixmap_cache["dir"]

        ext = Path(path).suffix.lower() or "file"
        key = f"path:{norm_key}" if ext in (".exe", ".lnk", ".ico") else f"ext:{ext}"
        if key not in self.pixmap_cache:
            self.pixmap_cache[key] = QIcon(self.icon_provider.icon(QFileInfo(path)).pixmap(20, 20))
        return self.pixmap_cache[key]

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        item = self.items[index.row()]
        col = index.column()
        if role == Qt.DisplayRole:
            return (item["name"], item["mtime"], item["type"], item["size_str"])[col]
        if role == Qt.DecorationRole and col == 0:
            return self.get_static_icon(item)
        if role == Qt.TextAlignmentRole and col == 3:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if role == Qt.FontRole and col == 0 and self.custom_font:
            return self.custom_font
        if role == Qt.ForegroundRole and col == 0 and self.custom_color:
            return self.custom_color
        if role == Qt.UserRole:
            return item
        return None

def rowCount(self, parent=QModelIndex()) -> int:
    return len(self.items)

def columnCount(self, parent=QModelIndex()) -> int:
    return 4

def flags(self, index: QModelIndex):
    base = super().flags(index)
    if index.isValid():
        return base | Qt.ItemIsDragEnabled
    return base

def mimeTypes(self) -> list[str]:
    return ["text/uri-list"]

def mimeData(self, indexes: list[QModelIndex]) -> QMimeData:
    mime = QMimeData()
    urls = []
    seen_rows = set()
    for idx in indexes:
        if idx.isValid() and idx.row() not in seen_rows:
            seen_rows.add(idx.row())
            urls.append(QUrl.fromLocalFile(self.items[idx.row()]["path"]))
    mime.setUrls(urls)
    return mime

def headerData(self, section: int, orientation: Qt.Orientation, role=Qt.DisplayRole):
    if orientation == Qt.Horizontal and role == Qt.DisplayRole:
        return self.HEADERS[section]
    return None

def get_static_icon(self, item: dict) -> QIcon:
    path = item["path"]
    custom = self.storage.get_custom_icon(path)
    if custom and os.path.exists(custom):
        key = f"custom:{custom}"
        if key not in self.pixmap_cache:
            self.pixmap_cache[key] = QIcon(QIcon(custom).pixmap(20, 20))
        return self.pixmap_cache[key]

    if item["is_dir"]:
        if "dir" not in self.pixmap_cache:
            self.pixmap_cache["dir"] = QIcon(self.icon_provider.icon(QFileIconProvider.Folder).pixmap(20, 20))
        return self.pixmap_cache["dir"]

    ext = Path(path).suffix.lower() or "file"
    key = f"ext:{ext}"
    if key not in self.pixmap_cache:
        self.pixmap_cache[key] = QIcon(self.icon_provider.icon(QFileInfo(path)).pixmap(20, 20))
    return self.pixmap_cache[key]

def data(self, index: QModelIndex, role=Qt.DisplayRole):
    if not index.isValid():
        return None
    item = self.items[index.row()]
    col = index.column()
    if role == Qt.DisplayRole:
        return (item["name"], item["mtime"], item["type"], item["size_str"])[col]
    if role == Qt.DecorationRole and col == 0:
        return self.get_static_icon(item)
    if role == Qt.TextAlignmentRole and col == 3:
        return int(Qt.AlignRight | Qt.AlignVCenter)
    if role == Qt.FontRole and col == 0 and self.custom_font:
        return self.custom_font
    if role == Qt.ForegroundRole and col == 0 and self.custom_color:
        return self.custom_color
    if role == Qt.UserRole:
        return item
    return None

class CollapsiblePathBar(QWidget):
    path_submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.full_path = HOME_TOKEN
        self.setFixedHeight(34)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 3, 10, 3)
        layout.setSpacing(6)

        self.badge_btn = QPushButton("Этот компьютер")
        self.badge_btn.setObjectName("PathBadgeBtn")
        self.badge_btn.setCursor(Qt.PointingHandCursor)
        self.badge_btn.setFixedHeight(26)
        self.badge_btn.setToolTip("Нажмите, чтобы ввести или скопировать полный путь")
        self.badge_btn.clicked.connect(self.expand_editor)

        self.path_edit = QLineEdit()
        self.path_edit.setObjectName("PathEditInput")
        self.path_edit.setFixedHeight(26)
        self.path_edit.hide()
        self.path_edit.returnPressed.connect(self._on_submit)
        self.path_edit.installEventFilter(self)

        layout.addWidget(self.badge_btn, stretch=1)
        layout.addWidget(self.path_edit, stretch=1)

    def set_path(self, path: str):
        self.full_path = path
        if path == HOME_TOKEN:
            self.badge_btn.setText("Этот компьютер")
            self.path_edit.setText("")
        else:
            folder_name = Path(path).name or path
            self.badge_btn.setText(folder_name)
            self.path_edit.setText(path)
        self.collapse_editor()

    def expand_editor(self):
        self.badge_btn.hide()
        self.path_edit.show()
        self.path_edit.setFocus()
        self.path_edit.selectAll()

    def collapse_editor(self):
        self.path_edit.hide()
        self.badge_btn.show()

    def _on_submit(self):
        raw = self.path_edit.text().strip()
        self.collapse_editor()
        if raw:
            self.path_submitted.emit(raw)

    def eventFilter(self, obj, event):
        if obj is self.path_edit:
            if event.type() == event.Type.KeyPress and event.key() == Qt.Key_Escape:
                self.collapse_editor()
                return True
            if event.type() == event.Type.FocusOut:
                self.collapse_editor()
        return super().eventFilter(obj, event)

class ThisPCWidget(QScrollArea):
    navigate_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setObjectName("HomeScroll")
        self.icon_provider = QFileIconProvider()
        self._build()

    def _build(self):
        container = QWidget()
        container.setObjectName("HomeContainer")
        main_lay = QVBoxLayout(container)
        main_lay.setContentsMargins(24, 20, 24, 24)
        main_lay.setSpacing(18)

        lbl_quick = QLabel("Быстрый доступ")
        lbl_quick.setObjectName("SectionTitle")
        main_lay.addWidget(lbl_quick)

        quick_grid = QGridLayout()
        quick_grid.setSpacing(10)
        home = Path.home()
        quick_folders = [
            ("Рабочий стол", home / "Desktop"),
            ("Загрузки", home / "Downloads"),
            ("Документы", home / "Documents"),
            ("Изображения", home / "Pictures"),
            ("Музыка", home / "Music"),
            ("Видео", home / "Videos"),
        ]

        for idx, (title, fpath) in enumerate(quick_folders):
            btn = QPushButton(f"  {title}")
            btn.setObjectName("QuickFolderCard")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(44)
            btn.setIcon(self.icon_provider.icon(QFileIconProvider.Folder))
            btn.setIconSize(QSize(20, 20))
            target = str(fpath)
            btn.clicked.connect(lambda _=False, p=target: self.navigate_requested.emit(p))
            quick_grid.addWidget(btn, idx // 3, idx % 3)

        main_lay.addLayout(quick_grid)

        lbl_drives = QLabel("Устройства и диски")
        lbl_drives.setObjectName("SectionTitle")
        main_lay.addWidget(lbl_drives)

        drives_grid = QGridLayout()
        drives_grid.setSpacing(12)

        for idx, d in enumerate(get_available_drives()):
            card = QFrame()
            card.setObjectName("DriveCard")
            card.setCursor(Qt.PointingHandCursor)
            card.setFixedHeight(74)
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(14, 10, 14, 10)
            c_lay.setSpacing(6)

            top_row = QHBoxLayout()
            icon_lbl = QLabel()
            icon_lbl.setPixmap(self.icon_provider.icon(QFileIconProvider.Drive).pixmap(22, 22))
            name_lbl = QLabel(f"{d['label']} ({d['letter']})")
            name_lbl.setStyleSheet("font-weight: 600;")
            top_row.addWidget(icon_lbl)
            top_row.addWidget(name_lbl)
            top_row.addStretch()

            bar = QProgressBar()
            bar.setObjectName("DriveBar")
            bar.setRange(0, 100)
            bar.setValue(d["percent"])
            bar.setTextVisible(False)
            bar.setFixedHeight(6)

            info_lbl = QLabel(f"Свободно {format_bytes(d['free'])} из {format_bytes(d['total'])}")
            info_lbl.setObjectName("MutedLabel")
            info_lbl.setStyleSheet("font-size: 11px;")

            c_lay.addLayout(top_row)
            c_lay.addWidget(bar)
            c_lay.addWidget(info_lbl)

            mount = d["mountpoint"]
            card.mousePressEvent = lambda e, m=mount: self.navigate_requested.emit(m) if e.button() == Qt.LeftButton else None
            drives_grid.addWidget(card, idx // 3, idx % 3)

        main_lay.addLayout(drives_grid)
        main_lay.addStretch()
        self.setWidget(container)


class ExplorerPane(QFrame):
    path_changed = Signal(str)
    activated = Signal(object)

    def __init__(self, storage: Storage, initial_path: str = HOME_TOKEN, parent=None):
        super().__init__(parent)
        self.storage = storage
        self.setObjectName("ExplorerPane")
        self.history: list[str] = []
        self.hist_index = -1
        self.current_path = initial_path
        self.all_items: list[dict] = []
        self.search_query = ""
        self.is_active_pane = True

        self._build_ui()
        self.refresh_icons()
        self.navigate(initial_path, record_history=True)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        nav_bar = QFrame()
        nav_bar.setObjectName("PaneNavBar")
        nav_bar.setFixedHeight(40)
        nav_lay = QHBoxLayout(nav_bar)
        nav_lay.setContentsMargins(8, 4, 8, 4)
        nav_lay.setSpacing(4)

        self.back_btn = QPushButton()
        self.fwd_btn = QPushButton()
        self.up_btn = QPushButton()
        self.ref_btn = QPushButton()
        for btn, tip in [
            (self.back_btn, "Назад (Alt+Стрелка влево)"),
            (self.fwd_btn, "Вперёд (Alt+Стрелка вправо)"),
            (self.up_btn, "На уровень вверх"),
            (self.ref_btn, "Обновить (F5)"),
        ]:
            btn.setObjectName("NavIconBtn")
            btn.setFixedSize(28, 28)
            btn.setIconSize(QSize(16, 16))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tip)

        self.back_btn.clicked.connect(self.go_back)
        self.fwd_btn.clicked.connect(self.go_forward)
        self.up_btn.clicked.connect(self.go_up)
        self.ref_btn.clicked.connect(self.reload)

        self.dual_btn = QPushButton("Две панели")
        self.dual_btn.setObjectName("ActionChipBtn")
        self.dual_btn.setCheckable(True)
        self.dual_btn.setFixedHeight(28)
        self.dual_btn.setCursor(Qt.PointingHandCursor)

        self.more_btn = QPushButton()
        self.more_btn.setObjectName("NavIconBtn")
        self.more_btn.setFixedSize(28, 28)
        self.more_btn.setIconSize(QSize(16, 16))
        self.more_btn.setCursor(Qt.PointingHandCursor)
        self.more_btn.setToolTip("Действия с папкой")
        self.more_btn.clicked.connect(self._show_folder_actions)

        nav_lay.addWidget(self.back_btn)
        nav_lay.addWidget(self.fwd_btn)
        nav_lay.addWidget(self.up_btn)
        nav_lay.addWidget(self.ref_btn)
        nav_lay.addStretch()
        nav_lay.addWidget(self.dual_btn)
        nav_lay.addWidget(self.more_btn)
        layout.addWidget(nav_bar)

        self.path_strip = QFrame()
        self.path_strip.setObjectName("PanePathStrip")
        strip_lay = QHBoxLayout(self.path_strip)
        strip_lay.setContentsMargins(0, 0, 0, 0)
        self.path_bar = CollapsiblePathBar()
        self.path_bar.path_submitted.connect(lambda p: self.navigate(p, record_history=True))
        strip_lay.addWidget(self.path_bar)
        layout.addWidget(self.path_strip)

        self.stack = QStackedWidget()
        self.home_widget = ThisPCWidget()
        self.home_widget.navigate_requested.connect(lambda p: self.navigate(p, record_history=True))

        self.model = FileTableModel(self.storage, self)
        self.table = QTableView()
        self.table.setObjectName("FileTable")
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(False)
        self.table.setDragEnabled(True)
        self.table.setDragDropMode(QAbstractItemView.DragOnly)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.table.setIconSize(QSize(20, 20))
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.Interactive)
        hdr.setSectionResizeMode(3, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 135)
        self.table.setColumnWidth(2, 130)
        self.table.setColumnWidth(3, 95)

        self.table.doubleClicked.connect(self._on_double_click)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.pressed.connect(lambda _: self.activated.emit(self))

        self.stack.addWidget(self.home_widget)
        self.stack.addWidget(self.table)
        layout.addWidget(self.stack, stretch=1)

        status_bar = QFrame()
        status_bar.setObjectName("PaneStatusBar")
        status_bar.setFixedHeight(24)
        st_lay = QHBoxLayout(status_bar)
        st_lay.setContentsMargins(10, 0, 10, 0)
        self.status_lbl = QLabel("Готово")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setStyleSheet("font-size: 11px;")
        st_lay.addWidget(self.status_lbl)
        layout.addWidget(status_bar)

    def refresh_icons(self):
        p = get_theme_palette(self.storage)
        color = p["text"]
        self.back_btn.setIcon(make_nav_icon("back", color))
        self.fwd_btn.setIcon(make_nav_icon("forward", color))
        self.up_btn.setIcon(make_nav_icon("up", color))
        self.ref_btn.setIcon(make_nav_icon("refresh", color))
        self.more_btn.setIcon(make_nav_icon("more", color))

    def set_active_visual(self, active: bool, show_indicator: bool):
        self.is_active_pane = active
        if not show_indicator:
            self.path_strip.setStyleSheet("")
            return
        accent = get_theme_palette(self.storage)["accent"]
        self.path_strip.setStyleSheet(f"border-top: 2px solid {accent};" if active else "")


    def navigate(self, path: str, record_history: bool = True):
        self.activated.emit(self)
        if path != HOME_TOKEN and not os.path.exists(path):
            QMessageBox.warning(self, "Путь недоступен", f"Не удалось открыть:\n{path}")
            return

        if record_history:
            self.history = self.history[:self.hist_index + 1]
            self.history.append(path)
            self.hist_index = len(self.history) - 1

        self.current_path = path
        self.path_bar.set_path(path)
        self._update_nav_buttons()

        if path == HOME_TOKEN:
            self.stack.setCurrentWidget(self.home_widget)
            self.status_lbl.setText("Этот компьютер")
            self.path_changed.emit("Этот компьютер")
        else:
            self.stack.setCurrentWidget(self.table)
            self.all_items = list_directory(path)
            self._apply_filter()
            title = Path(path).name or path
            self.path_changed.emit(title)

    def _apply_filter(self):
        if self.current_path == HOME_TOKEN:
            return
        if self.search_query:
            q = self.search_query.lower()
            filtered = [i for i in self.all_items if q in i["name"].lower()]
        else:
            filtered = self.all_items

        style_cfg = self.storage.get_folder_style(self.current_path)
        self.model.set_data(filtered, style_cfg)
        self.status_lbl.setText(f"Элементов: {len(filtered)}")

    def set_search_query(self, query: str):
        self.search_query = query.strip()
        self._apply_filter()

    def reload(self):
        self.navigate(self.current_path, record_history=False)

    def go_back(self):
        if self.hist_index > 0:
            self.hist_index -= 1
            self.navigate(self.history[self.hist_index], record_history=False)

    def go_forward(self):
        if self.hist_index < len(self.history) - 1:
            self.hist_index += 1
            self.navigate(self.history[self.hist_index], record_history=False)

    def go_up(self):
        if self.current_path == HOME_TOKEN:
            return
        parent = str(Path(self.current_path).parent)
        if os.path.normpath(parent) == os.path.normpath(self.current_path):
            self.navigate(HOME_TOKEN, record_history=True)
        else:
            self.navigate(parent, record_history=True)

    def _update_nav_buttons(self):
        self.back_btn.setEnabled(self.hist_index > 0)
        self.fwd_btn.setEnabled(self.hist_index < len(self.history) - 1)
        self.up_btn.setEnabled(self.current_path != HOME_TOKEN)

    def _on_double_click(self, index: QModelIndex):
        item = self.model.data(index, Qt.UserRole)
        if not item:
            return
        if item["is_dir"]:
            self.navigate(item["path"], record_history=True)
        else:
            os.startfile(item["path"])

    def _get_selected_items(self) -> list[dict]:
        rows = self.table.selectionModel().selectedRows()
        return [self.model.items[r.row()] for r in rows]

    def _show_context_menu(self, pos):
        self.activated.emit(self)
        menu = QMenu(self)
        selected = self._get_selected_items()

        if len(selected) == 1:
            target = selected[0]
            open_act = QAction("Открыть", self)
            open_act.triggered.connect(lambda: self._on_double_click(self.table.currentIndex()))
            menu.addAction(open_act)

            pin_act = QAction("Закрепить на полке «Моё всё»", self)
            pin_act.triggered.connect(lambda: self._pin_to_top(target))
            menu.addAction(pin_act)

            menu.addSeparator()
            emblem_act = QAction("Сменить эмблему файла / папки...", self)
            emblem_act.triggered.connect(lambda: self._change_emblem(target["path"]))
            menu.addAction(emblem_act)

            rename_act = QAction("Переименовать", self)
            rename_act.triggered.connect(lambda: self._rename_item(target["path"]))
            menu.addAction(rename_act)

        if selected:
            del_act = QAction(f"Удалить в Корзину ({len(selected)})", self)
            del_act.triggered.connect(lambda: self._delete_selected(selected))
            menu.addAction(del_act)
            menu.addSeparator()

        if self.current_path != HOME_TOKEN:
            new_dir_act = QAction("Создать папку...", self)
            new_dir_act.triggered.connect(self._create_folder)
            menu.addAction(new_dir_act)

            font_act = QAction("Настроить шрифт этой папки...", self)
            font_act.triggered.connect(self._customize_folder_font)
            menu.addAction(font_act)

            cmd_act = QAction("Открыть терминал здесь", self)
            cmd_act.triggered.connect(lambda: subprocess.Popen(["cmd.exe"], cwd=self.current_path))
            menu.addAction(cmd_act)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _pin_to_top(self, item: dict):
        self.storage.add_pinned_item(item["name"], item["path"])
        win = self.window()
        if hasattr(win, "pinned_shelf"):
            win.pinned_shelf.reload_items()

    def _change_emblem(self, target_path: str):
        img_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите изображение эмблемы", "", "Изображения (*.png *.ico *.jpg *.jpeg *.bmp *.svg)"
        )
        if img_path:
            self.storage.set_custom_icon(target_path, img_path)
            self.model.pixmap_cache.clear()
            self.reload()

    def _customize_folder_font(self):
        cur = self.storage.get_folder_style(self.current_path)
        init_font = QFont(cur["font_family"] or "Segoe UI", cur["font_size"] or 10)
        font, ok = QFontDialog.getFont(init_font, self, "Выберите шрифт для текущей папки")
        if ok:
            color = QColorDialog.getColor(QColor(cur["font_color"] or "#e4e4e7"), self, "Выберите цвет текста (Отмена — по умолчанию)")
            col_hex = color.name() if color.isValid() else cur["font_color"]
            self.storage.set_folder_style(self.current_path, cur["icon_only"], font.family(), font.pointSize(), col_hex)
            self.reload()

    def _rename_item(self, target_path: str):
        old_name = os.path.basename(target_path)
        new_name, ok = QInputDialog.getText(self, "Переименовать", "Новое имя:", text=old_name)
        if ok and new_name.strip() and new_name.strip() != old_name:
            new_path = os.path.join(os.path.dirname(target_path), new_name.strip())
            try:
                os.rename(target_path, new_path)
                self.reload()
            except OSError as err:
                QMessageBox.warning(self, "Ошибка переименования", str(err))

    def _delete_selected(self, items: list[dict]):
        paths = [x["path"] for x in items]
        names = [x["name"] for x in items]
        has_dirs = any(x["is_dir"] for x in items)
        if (len(paths) > 1 or has_dirs) and self.storage.get_setting("pin_enabled", "1") == "1":
            dlg = PinCheckDialog(self.storage, f"Переместить выбранные объекты ({len(paths)} шт.) в Корзину?", names, self)
            if dlg.exec() != PinCheckDialog.Accepted:
                return
        move_to_trash(paths)
        self.reload()

    def _create_folder(self):
        if self.current_path == HOME_TOKEN:
            return
        name, ok = QInputDialog.getText(self, "Новая папка", "Введите имя папки:")
        if ok and name.strip():
            try:
                os.makedirs(os.path.join(self.current_path, name.strip()), exist_ok=True)
                self.reload()
            except OSError as err:
                QMessageBox.warning(self, "Ошибка создания папки", str(err))

    def _show_folder_actions(self):
        self.activated.emit(self)
        menu = QMenu(self)
        in_dir = self.current_path != HOME_TOKEN and os.path.isdir(self.current_path)

        dup_act = QAction("Найти дубликаты в этой папке...", self)
        dup_act.setEnabled(in_dir)
        dup_act.triggered.connect(self._find_duplicates)
        menu.addAction(dup_act)

        font_act = QAction("Настроить шрифт этой папки...", self)
        font_act.setEnabled(in_dir)
        font_act.triggered.connect(self._customize_folder_font)
        menu.addAction(font_act)

        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def _find_duplicates(self):
        if self.current_path == HOME_TOKEN:
            return
        groups = find_folder_duplicates(self.current_path)
        if not groups:
            QMessageBox.information(self, "Дубликаты не найдены", "В текущей папке нет одинаковых файлов.")
            return
        dlg = DuplicatesDialog(groups, self)
        if dlg.exec() == DuplicatesDialog.Accepted and dlg.selected_paths:
            if self.storage.get_setting("pin_enabled", "1") == "1":
                names = [os.path.basename(p) for p in dlg.selected_paths]
                pin_dlg = PinCheckDialog(self.storage, "Удалить отмеченные дубликаты в Корзину?", names, self)
                if pin_dlg.exec() != PinCheckDialog.Accepted:
                    return
            move_to_trash(dlg.selected_paths)
            self.reload()


class ExplorerTabPage(QWidget):
    title_changed = Signal(str)

    def __init__(self, storage: Storage, initial_path: str = HOME_TOKEN, parent=None):
        super().__init__(parent)
        self.storage = storage
        self.dual_mode = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.splitter = QSplitter(Qt.Horizontal)
        self.left_pane = ExplorerPane(storage, initial_path, self)
        self.right_pane = ExplorerPane(storage, HOME_TOKEN, self)
        self.right_pane.dual_btn.hide()
        self.right_pane.hide()

        self.active_pane = self.left_pane

        self.left_pane.dual_btn.toggled.connect(self.set_dual_mode)
        self.left_pane.activated.connect(self._on_pane_activated)
        self.right_pane.activated.connect(self._on_pane_activated)
        self.left_pane.path_changed.connect(self._sync_title)
        self.right_pane.path_changed.connect(self._sync_title)

        self.splitter.addWidget(self.left_pane)
        self.splitter.addWidget(self.right_pane)
        layout.addWidget(self.splitter)

    def set_dual_mode(self, enabled: bool):
        self.dual_mode = enabled
        self.right_pane.setVisible(enabled)
        if enabled:
            half = max(300, self.width() // 2)
            self.splitter.setSizes([half, half])
        else:
            self.active_pane = self.left_pane
        self._update_active_indicators()
        self._sync_title()

    def _on_pane_activated(self, pane: ExplorerPane):
        self.active_pane = pane
        self._update_active_indicators()
        self._sync_title()

    def _update_active_indicators(self):
        self.left_pane.set_active_visual(self.active_pane is self.left_pane, self.dual_mode)
        self.right_pane.set_active_visual(self.active_pane is self.right_pane, self.dual_mode)

    def _sync_title(self, _title: str = ""):
        cur = self.active_pane.current_path
        title = "Этот компьютер" if cur == HOME_TOKEN else (Path(cur).name or cur)
        self.title_changed.emit(title)

    def refresh_icons(self):
        self.left_pane.refresh_icons()
        self.right_pane.refresh_icons()
        self._update_active_indicators()


class ExplorerView(QWidget):
    def __init__(self, storage: Storage, main_window=None):
        super().__init__(main_window)
        self.storage = storage
        self.main_window = main_window
        self._build_ui()
        self._bind_shortcuts()
        self.add_tab(HOME_TOKEN)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        tab_strip = QFrame()
        tab_strip.setObjectName("TabStrip")
        tab_strip.setFixedHeight(36)
        strip_lay = QHBoxLayout(tab_strip)
        strip_lay.setContentsMargins(8, 4, 8, 0)
        strip_lay.setSpacing(4)

        self.tab_bar = QTabBar()
        self.tab_bar.setObjectName("ExplorerTabBar")
        self.tab_bar.setTabsClosable(True)
        self.tab_bar.setMovable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.currentChanged.connect(self._on_tab_changed)
        self.tab_bar.tabCloseRequested.connect(self.close_tab)

        self.add_tab_btn = QPushButton("+")
        self.add_tab_btn.setObjectName("TabAddBtn")
        self.add_tab_btn.setFixedSize(26, 26)
        self.add_tab_btn.setCursor(Qt.PointingHandCursor)
        self.add_tab_btn.setToolTip("Новая вкладка (Ctrl+T)")
        self.add_tab_btn.clicked.connect(lambda: self.add_tab(HOME_TOKEN))

        strip_lay.addWidget(self.tab_bar)
        strip_lay.addWidget(self.add_tab_btn)
        strip_lay.addStretch()
        layout.addWidget(tab_strip)

        self.tab_stack = QStackedWidget()
        layout.addWidget(self.tab_stack, stretch=1)

    def _bind_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+T"), self, activated=lambda: self.add_tab(HOME_TOKEN))
        QShortcut(QKeySequence("Ctrl+W"), self, activated=lambda: self.close_tab(self.tab_bar.currentIndex()))
        QShortcut(QKeySequence("Alt+Left"), self, activated=lambda: self.current_pane().go_back())
        QShortcut(QKeySequence("Alt+Right"), self, activated=lambda: self.current_pane().go_forward())
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.current_pane().reload())

    def add_tab(self, initial_path: str = HOME_TOKEN):
        page = ExplorerTabPage(self.storage, initial_path, self)
        title = "Этот компьютер" if initial_path == HOME_TOKEN else (Path(initial_path).name or initial_path)
        idx = self.tab_stack.addWidget(page)
        self.tab_bar.addTab(title)
        page.title_changed.connect(lambda t, p=page: self._update_tab_title(p, t))
        self.tab_bar.setCurrentIndex(idx)
        self.tab_stack.setCurrentIndex(idx)

    def _update_tab_title(self, page: ExplorerTabPage, title: str):
        idx = self.tab_stack.indexOf(page)
        if idx >= 0:
            self.tab_bar.setTabText(idx, title)

    def _on_tab_changed(self, index: int):
        if 0 <= index < self.tab_stack.count():
            self.tab_stack.setCurrentIndex(index)

    def close_tab(self, index: int):
        if self.tab_bar.count() <= 1:
            self.current_pane().navigate(HOME_TOKEN, record_history=True)
            return
        widget = self.tab_stack.widget(index)
        self.tab_stack.removeWidget(widget)
        self.tab_bar.removeTab(index)
        if widget:
            widget.deleteLater()

    def current_tab_page(self) -> ExplorerTabPage:
        return self.tab_stack.currentWidget()

    def current_pane(self) -> ExplorerPane:
        return self.current_tab_page().active_pane

    def open_path(self, path: str):
        self.current_pane().navigate(path, record_history=True)

    def refresh_theme_icons(self):
        for idx in range(self.tab_stack.count()):
            page = self.tab_stack.widget(idx)
            if isinstance(page, ExplorerTabPage):
                page.refresh_icons()

    def apply_search(self, query: str):
        pane = self.current_pane()
        if pane:
            pane.set_search_query(query)

    def open_chaos_menu(self):
        pane = self.current_pane()
        cur = pane.current_path if pane else HOME_TOKEN
        menu = QMenu(self)

        if cur != HOME_TOKEN and os.path.isdir(cur):
            here_act = QAction(f"Разобрать текущую папку ({Path(cur).name})", self)
            here_act.triggered.connect(lambda: self._run_chaos_on_folder(cur))
            menu.addAction(here_act)

        pick_act = QAction("Выбрать любую папку для разбора...", self)
        pick_act.triggered.connect(self._pick_and_run_chaos)
        menu.addAction(pick_act)

        if cur != HOME_TOKEN and os.path.isdir(cur):
            menu.addSeparator()
            undo_act = QAction("Откатить последний разбор в текущей папке", self)
            undo_act.triggered.connect(lambda: self._undo_chaos_in_folder(cur))
            menu.addAction(undo_act)

        win = self.window()
        anchor = getattr(win, "chaos_side_btn", self)
        menu.exec(anchor.mapToGlobal(anchor.rect().topRight()))

    def _pick_and_run_chaos(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку для разбора хаоса")
        if folder:
            self._run_chaos_on_folder(folder)

    def _run_chaos_on_folder(self, folder_path: str):
        plan = preview_chaos_sort(folder_path)
        if not plan:
            QMessageBox.information(self, "Всё чисто", "В этой папке нет неразобранных файлов.")
            return
        dlg = ChaosPreviewDialog(plan, self)
        if dlg.exec() == ChaosPreviewDialog.Accepted and dlg.approved_moves:
            done = execute_chaos_sort(folder_path, dlg.approved_moves, self.storage)
            QMessageBox.information(self, "Готово", f"Разложено по категориям файлов: {done}")
            if self.current_pane().current_path == folder_path:
                self.current_pane().reload()

    def _undo_chaos_in_folder(self, folder_path: str):
        restored = undo_chaos_sort(folder_path, self.storage)
        if restored == 0:
            QMessageBox.information(self, "Нечего откатывать", "Для этой папки нет сохранённой истории разбора.")
            return
        QMessageBox.information(self, "Откат выполнен", f"Возвращено на место файлов: {restored}")
        if self.current_pane().current_path == folder_path:
            self.current_pane().reload()
