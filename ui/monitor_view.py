import os
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMenu, QMessageBox
)

from database.storage import Storage
from backend.file_engine import format_bytes
from backend.system_monitor import SystemMonitorEngine
from backend.safe_deleter import (
    find_revo_uninstaller, launch_revo_uninstaller,
    run_standard_uninstaller, terminate_app_processes, clean_app_subcategories
)
from ui.dialogs import PinCheckDialog
from ui.theme_manager import get_theme_palette


class ScanWorker(QThread):
    finished_scan = Signal(list, int)

    def __init__(self, engine: SystemMonitorEngine, deep_scan: bool = False):
        super().__init__()
        self.engine = engine
        self.deep_scan = deep_scan

    def run(self):
        apps, total_ram = self.engine.get_snapshot(deep_scan=self.deep_scan)
        self.finished_scan.emit(apps, total_ram)

class MonitorView(QWidget):
    def __init__(self, storage: Storage, main_window=None):
        super().__init__(main_window)
        self.storage = storage
        self.main_window = main_window
        self.engine = SystemMonitorEngine(storage)
        self.all_apps: list[dict] = []
        self.only_running = False
        self.search_query = ""
        self.worker: ScanWorker | None = None

        self._build_ui()
        self.start_scan(deep_scan=False)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("MonitorTopBar")
        top_bar.setFixedHeight(46)
        bar_lay = QHBoxLayout(top_bar)
        bar_lay.setContentsMargins(12, 6, 12, 6)
        bar_lay.setSpacing(8)

        self.summary_lbl = QLabel("Сканирование процессов и программ...")
        self.summary_lbl.setObjectName("MonitorSummaryLabel")
        self.summary_lbl.setStyleSheet("font-weight: 600;")

        self.running_filter_btn = QPushButton("Только запущенные")
        self.running_filter_btn.setObjectName("ActionChipBtn")
        self.running_filter_btn.setCheckable(True)
        self.running_filter_btn.setFixedHeight(30)
        self.running_filter_btn.setCursor(Qt.PointingHandCursor)
        self.running_filter_btn.toggled.connect(self._toggle_running_only)

        self.refresh_btn = QPushButton("Обновить")
        self.refresh_btn.setObjectName("ActionChipBtn")
        self.refresh_btn.setFixedHeight(30)
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.clicked.connect(lambda: self.start_scan(deep_scan=False))

        self.deep_btn = QPushButton("Проанализировать систему")
        self.deep_btn.setObjectName("PrimaryChipBtn")
        self.deep_btn.setFixedHeight(30)
        self.deep_btn.setCursor(Qt.PointingHandCursor)
        self.deep_btn.setToolTip("Найти хвосты в AppData, проверить обновления winget и обновить список под удаление")
        self.deep_btn.clicked.connect(lambda: self.start_scan(deep_scan=True))

        bar_lay.addWidget(self.summary_lbl)
        bar_lay.addStretch()
        bar_lay.addWidget(self.running_filter_btn)
        bar_lay.addWidget(self.refresh_btn)
        bar_lay.addWidget(self.deep_btn)
        layout.addWidget(top_bar)

        self.table = QTableWidget(0, 5)
        self.table.setObjectName("MonitorTable")
        self.table.setHorizontalHeaderLabels(["Программа", "ОЗУ (сейчас)", "На диске", "Установлена", "Папка"])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.Interactive)
        hdr.setSectionResizeMode(3, QHeaderView.Interactive)
        hdr.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 240)
        self.table.setColumnWidth(1, 115)
        self.table.setColumnWidth(2, 115)
        self.table.setColumnWidth(3, 105)

        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.itemDoubleClicked.connect(self._on_double_click)

        layout.addWidget(self.table, stretch=1)

    def start_scan(self, deep_scan: bool = False):
        if self.worker and self.worker.isRunning():
            return
        self.refresh_btn.setEnabled(False)
        self.deep_btn.setEnabled(False)
        self.summary_lbl.setText("Глубокий анализ системы..." if deep_scan else "Обновление списка...")

        self.worker = ScanWorker(self.engine, deep_scan=deep_scan)
        self.worker.finished_scan.connect(self._on_scan_finished)
        self.worker.start()

    def _on_scan_finished(self, apps: list[dict], total_ram: int):
        self.all_apps = apps
        self.refresh_btn.setEnabled(True)
        self.deep_btn.setEnabled(True)

        running_cnt = sum(1 for a in apps if a["is_running"])
        self.summary_lbl.setText(
            f"Всего программ: {len(apps)}  |  Активных: {running_cnt}  |  Занято ОЗУ: {format_bytes(total_ram)}"
        )
        self._render_table()

        if self.main_window and hasattr(self.main_window, "candidates_page"):
            cand_page = self.main_window.candidates_page
            if hasattr(cand_page, "update_from_monitor"):
                cand_page.update_from_monitor(self.engine, apps)

    def _toggle_running_only(self, checked: bool):
        self.only_running = checked
        self._render_table()

    def apply_search(self, query: str):
        self.search_query = query.strip().lower()
        self._render_table()


    def _get_selected_app(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.UserRole) if item else None

    def _on_double_click(self, item: QTableWidgetItem):
        app = self._get_selected_app()
        if app and app["folder"] and os.path.isdir(app["folder"]):
            if self.main_window and hasattr(self.main_window, "open_path_in_explorer"):
                self.main_window.open_path_in_explorer(app["folder"])

    def _show_context_menu(self, pos):
        clicked_item = self.table.itemAt(pos)
        if clicked_item:
            self.table.selectRow(clicked_item.row())
        app = self._get_selected_app()
        if not app:
            return
        menu = QMenu(self)

        if app["folder"] and os.path.isdir(app["folder"]):
            open_dir = QAction("Открыть папку в Проводнике CoreDesk", self)
            open_dir.triggered.connect(lambda: self.main_window.open_path_in_explorer(app["folder"]))
            menu.addAction(open_dir)

        if app["is_running"] and app["pids"]:
            kill_act = QAction("Завершить процесс", self)
            kill_act.triggered.connect(lambda: self._kill_app(app))
            menu.addAction(kill_act)

        menu.addSeparator()

        revo_path = find_revo_uninstaller()
        if revo_path:
            revo_act = QAction("Удалить через Revo Uninstaller", self)
            revo_act.triggered.connect(lambda: self._run_revo(revo_path, app["name"]))
            menu.addAction(revo_act)

        if app["uninstall_string"]:
            std_act = QAction("Запустить штатный деинсталлятор", self)
            std_act.triggered.connect(lambda: self._run_std(app["uninstall_string"]))
            menu.addAction(std_act)

        sub_act = QAction("Удалить папку и хвосты (подкатегории)...", self)
        sub_act.triggered.connect(lambda: self._delete_with_subcategories(app))
        menu.addAction(sub_act)

        menu.addSeparator()
        excl_act = QAction("Добавить в исключения (не предлагать к удалению)", self)
        excl_act.triggered.connect(lambda: self._add_exclusion(app))
        menu.addAction(excl_act)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _run_revo(self, revo_path: str, app_name: str):
        ok, err = launch_revo_uninstaller(revo_path, app_name)
        if not ok:
            QMessageBox.warning(self, "Не удалось запустить Revo Uninstaller", err)

    def _run_std(self, uninstall_str: str):
        ok, err = run_standard_uninstaller(uninstall_str)
        if not ok:
            QMessageBox.warning(self, "Ошибка деинсталлятора", err)

    def _kill_app(self, app: dict):
        terminate_app_processes(app["pids"])
        self.start_scan(deep_scan=False)

    def _delete_with_subcategories(self, app: dict):
        targets = []
        if app["folder"]:
            targets.append(app["folder"])
        targets.extend(app.get("tails", []))
        if not targets:
            QMessageBox.information(self, "Нет папок", "Для этой программы не найдено локальных папок на диске.")
            return

        if self.storage.get_setting("pin_enabled", "1") == "1":
            dlg = PinCheckDialog(
                self.storage,
                f"Удалить «{app['name']}» и все связанные подкатегории в Корзину?",
                targets,
                self,
            )
            if dlg.exec() != PinCheckDialog.Accepted:
                return

        removed, errors = clean_app_subcategories(app["folder"], app.get("tails", []), app["pids"], to_trash=True)
        if errors:
            QMessageBox.warning(
                self,
                "Удаление выполнено не полностью" if removed > 0 else "Не удалось удалить",
                "Причина:\n\n" + "\n".join(errors),
            )
        elif removed > 0:
            QMessageBox.information(self, "Очищено", f"Перемещено в Корзину разделов: {removed}")
        self.start_scan(deep_scan=False)

    def _add_exclusion(self, app: dict):
        ident = app["folder"] or app["name"]
        self.storage.add_exclusion(ident, app["name"])
        QMessageBox.information(self, "В исключениях", f"«{app['name']}» добавлена в белый список.")

    def _render_table(self):
        p = get_theme_palette(self.storage)
        ok_color = QColor(p["status_ok"])
        muted_color = QColor(p["text_muted"])

        filtered = []
        for app in self.all_apps:
            if self.only_running and not app["is_running"]:
                continue
            if self.search_query and self.search_query not in app["name"].lower() and self.search_query not in app["folder"].lower():
                continue
            filtered.append(app)

        filtered.sort(key=lambda x: (x["is_running"], x["ram"], x["disk"]), reverse=True)

        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(filtered))
        for row, app in enumerate(filtered):
            name_item = QTableWidgetItem(app["name"])
            name_item.setData(Qt.UserRole, app)
            if app["is_running"]:
                name_item.setForeground(ok_color)

            ram_item = QTableWidgetItem(app["ram_str"])
            ram_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            disk_item = QTableWidgetItem(app["disk_str"])
            disk_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            date_item = QTableWidgetItem(app["install_date"])
            date_item.setTextAlignment(Qt.AlignCenter)

            path_item = QTableWidgetItem(app["folder"] or "Системный процесс")
            path_item.setForeground(muted_color)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, ram_item)
            self.table.setItem(row, 2, disk_item)
            self.table.setItem(row, 3, date_item)
            self.table.setItem(row, 4, path_item)
        self.table.setUpdatesEnabled(True)
