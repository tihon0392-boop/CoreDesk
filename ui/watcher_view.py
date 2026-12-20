import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMenu, QMessageBox, QSplitter
)

from backend.process_watcher import read_startup_entries
from database.storage import Storage
from ui.theme_manager import get_theme_palette

class WatcherView(QWidget):
    def __init__(self, storage: Storage, main_window=None):
        super().__init__(main_window)
        self.storage = storage
        self.main_window = main_window
        self.search_query = ""
        self.logs_cache: list[dict] = []
        self.startup_cache: list[dict] = []

        self._build_ui()
        self.reload_all()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("WatcherTopBar")
        top_bar.setFixedHeight(46)
        bar_lay = QHBoxLayout(top_bar)
        bar_lay.setContentsMargins(12, 6, 12, 6)
        bar_lay.setSpacing(8)

        status_lbl = QLabel("Перехватчик всплывающих консольных окон (cmd / powershell / скрипты) работает в фоне")
        status_lbl.setObjectName("WatcherStatusLabel")

        ref_btn = QPushButton("Обновить")
        ref_btn.setObjectName("ActionChipBtn")
        ref_btn.setFixedHeight(30)
        ref_btn.setCursor(Qt.PointingHandCursor)
        ref_btn.clicked.connect(self.reload_all)

        clear_btn = QPushButton("Очистить журнал")
        clear_btn.setObjectName("ActionChipBtn")
        clear_btn.setFixedHeight(30)
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._clear_logs)

        bar_lay.addWidget(status_lbl)
        bar_lay.addStretch()
        bar_lay.addWidget(ref_btn)
        bar_lay.addWidget(clear_btn)
        layout.addWidget(top_bar)

        splitter = QSplitter(Qt.Vertical)

        logs_box = QWidget()
        logs_lay = QVBoxLayout(logs_box)
        logs_lay.setContentsMargins(0, 6, 0, 0)
        logs_lay.setSpacing(4)

        lbl1 = QLabel("  Зафиксированные всплывающие окна (виновники попадают в «Под удаление»)")
        lbl1.setObjectName("MutedLabel")
        lbl1.setStyleSheet("font-weight: 600; font-size: 9.5pt;")
        logs_lay.addWidget(lbl1)

        self.logs_table = QTableWidget(0, 5)
        self.logs_table.setObjectName("WatcherTable")
        self.logs_table.setHorizontalHeaderLabels(["Время", "Окно", "Кто запустил (виновник)", "Команда запуска", "Путь к виновнику"])
        h1 = self.logs_table.horizontalHeader()
        h1.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h1.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h1.setSectionResizeMode(2, QHeaderView.Interactive)
        h1.setSectionResizeMode(3, QHeaderView.Stretch)
        h1.setSectionResizeMode(4, QHeaderView.Interactive)
        self.logs_table.setColumnWidth(2, 180)
        self.logs_table.setColumnWidth(4, 220)
        self._setup_table_common(self.logs_table)
        self.logs_table.customContextMenuRequested.connect(self._show_log_menu)
        logs_lay.addWidget(self.logs_table)

        start_box = QWidget()
        start_lay = QVBoxLayout(start_box)
        start_lay.setContentsMargins(0, 6, 0, 0)
        start_lay.setSpacing(4)

        lbl2 = QLabel("  Программы в автозагрузке Windows (запускаются при включении ПК)")
        lbl2.setObjectName("MutedLabel")
        lbl2.setStyleSheet("font-weight: 600; font-size: 9.5pt;")
        start_lay.addWidget(lbl2)

        self.startup_table = QTableWidget(0, 3)
        self.startup_table.setObjectName("WatcherTable")
        self.startup_table.setHorizontalHeaderLabels(["Программа", "Откуда запускается", "Команда / Путь"])
        h2 = self.startup_table.horizontalHeader()
        h2.setSectionResizeMode(0, QHeaderView.Interactive)
        h2.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h2.setSectionResizeMode(2, QHeaderView.Stretch)
        self.startup_table.setColumnWidth(0, 220)
        self._setup_table_common(self.startup_table)
        self.startup_table.customContextMenuRequested.connect(self._show_startup_menu)
        start_lay.addWidget(self.startup_table)

        splitter.addWidget(logs_box)
        splitter.addWidget(start_box)
        splitter.setSizes([380, 280])
        layout.addWidget(splitter, stretch=1)

    def _setup_table_common(self, tbl: QTableWidget):
        tbl.verticalHeader().setVisible(False)
        tbl.verticalHeader().setDefaultSectionSize(28)
        tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        tbl.setSelectionMode(QAbstractItemView.SingleSelection)
        tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tbl.setShowGrid(False)
        tbl.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        tbl.setContextMenuPolicy(Qt.CustomContextMenu)

    def reload_all(self):
        self.logs_cache = self.storage.get_watcher_logs(200)
        self.startup_cache = read_startup_entries()
        self._render()

    def apply_search(self, query: str):
        self.search_query = query.strip().lower()
        self._render()

    def _render(self):
        p = get_theme_palette(self.storage)
        muted_color = QColor(p["text_muted"])
        err_color = QColor(p["status_err"])
        q = self.search_query

        f_logs = [
            r for r in self.logs_cache
            if not q or q in r["process_name"].lower() or q in (r["parent_name"] or "").lower() or q in (r["command_line"] or "").lower()
        ]
        self.logs_table.setRowCount(len(f_logs))
        for row, item in enumerate(f_logs):
            t_it = QTableWidgetItem(item["timestamp"])
            t_it.setData(Qt.UserRole, item)
            t_it.setForeground(muted_color)

            p_it = QTableWidgetItem(item["process_name"])
            par_it = QTableWidgetItem(item["parent_name"] or "Неизвестно")
            par_it.setForeground(err_color)

            cmd_it = QTableWidgetItem(item["command_line"] or "—")
            cmd_it.setToolTip(item["command_line"] or "")
            path_it = QTableWidgetItem(item["parent_path"] or "—")
            path_it.setForeground(muted_color)

            self.logs_table.setItem(row, 0, t_it)
            self.logs_table.setItem(row, 1, p_it)
            self.logs_table.setItem(row, 2, par_it)
            self.logs_table.setItem(row, 3, cmd_it)
            self.logs_table.setItem(row, 4, path_it)

        f_start = [
            s for s in self.startup_cache
            if not q or q in s["name"].lower() or q in s["command"].lower()
        ]
        self.startup_table.setRowCount(len(f_start))
        for row, item in enumerate(f_start):
            n_it = QTableWidgetItem(item["name"])
            n_it.setData(Qt.UserRole, item)
            src_it = QTableWidgetItem(item["source"])
            src_it.setForeground(muted_color)
            c_it = QTableWidgetItem(item["command"])
            c_it.setToolTip(item["command"])

            self.startup_table.setItem(row, 0, n_it)
            self.startup_table.setItem(row, 1, src_it)
            self.startup_table.setItem(row, 2, c_it)

    def _show_log_menu(self, pos):
        clicked = self.logs_table.itemAt(pos)
        if clicked:
            self.logs_table.selectRow(clicked.row())
        rows = self.logs_table.selectionModel().selectedRows()
        if not rows:
            return
        item = self.logs_table.item(rows[0].row(), 0).data(Qt.UserRole)
        menu = QMenu(self)

        parent_path = item.get("parent_path") or ""
        if parent_path and os.path.exists(parent_path) and self.main_window and hasattr(self.main_window, "open_path_in_explorer"):
            open_act = QAction("Открыть папку виновника в Проводнике", self)
            open_act.triggered.connect(lambda: self.main_window.open_path_in_explorer(os.path.dirname(parent_path)))
            menu.addAction(open_act)

        parent_name = item.get("parent_name") or ""
        if parent_name and parent_name != "Неизвестно":
            excl_act = QAction(f"Добавить «{parent_name}» в исключения", self)
            excl_act.triggered.connect(lambda: self._add_excl(parent_name, parent_name))
            menu.addAction(excl_act)

        menu.exec(self.logs_table.viewport().mapToGlobal(pos))

    def _show_startup_menu(self, pos):
        clicked = self.startup_table.itemAt(pos)
        if clicked:
            self.startup_table.selectRow(clicked.row())
        rows = self.startup_table.selectionModel().selectedRows()
        if not rows:
            return
        item = self.startup_table.item(rows[0].row(), 0).data(Qt.UserRole)
        menu = QMenu(self)
        excl_act = QAction(f"Добавить «{item['name']}» в исключения", self)
        excl_act.triggered.connect(lambda: self._add_excl(item["name"], item["name"]))
        menu.addAction(excl_act)
        menu.exec(self.startup_table.viewport().mapToGlobal(pos))

    def _add_excl(self, ident: str, display: str):
        self.storage.add_exclusion(ident, display)
        QMessageBox.information(self, "Добавлено", f"«{display}» добавлена в белый список исключений.")

    def _clear_logs(self):
        self.storage.clear_watcher_logs()
        self.reload_all()
