import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMenu, QMessageBox, QSpinBox, QCheckBox, QDialog
)

from backend.file_engine import move_to_trash
from backend.safe_deleter import (
    find_revo_uninstaller, launch_revo_uninstaller,
    run_standard_uninstaller, clean_app_subcategories
)
from backend.system_monitor import SystemMonitorEngine
from database.storage import Storage
from ui.dialogs import PinCheckDialog, apply_dialog_theme
from ui.theme_manager import get_theme_palette

class ExclusionsDialog(QDialog):
    def __init__(self, storage: Storage, parent=None):
        super().__init__(parent)
        self.storage = storage
        self.setWindowTitle("Белый список исключений")
        self.resize(560, 360)
        apply_dialog_theme(self, storage)

        layout = QVBoxLayout(self)
        info = QLabel("Эти объекты защищены и никогда не попадут в список «Под удаление»:")
        layout.addWidget(info)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Объект", "Добавлен", "Действие"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignRight)

        self._reload()

    def _reload(self):
        rows = self.storage.get_exclusions()
        self.table.setRowCount(len(rows))
        for r, item in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(item["display_name"] or item["identifier"]))
            self.table.setItem(r, 1, QTableWidgetItem(item["added_at"] or "—"))

            btn = QPushButton("Убрать из списка")
            btn.setCursor(Qt.PointingHandCursor)
            ident = item["identifier"]
            btn.clicked.connect(lambda _=False, i=ident: self._remove(i))
            self.table.setCellWidget(r, 2, btn)

    def _remove(self, identifier: str):
        self.storage.remove_exclusion(identifier)
        self._reload()

class CandidatesView(QWidget):
    def __init__(self, storage: Storage, main_window=None):
        super().__init__(main_window)
        self.storage = storage
        self.main_window = main_window
        self.engine: SystemMonitorEngine | None = None
        self.cached_apps: list[dict] = []
        self.candidates: list[dict] = []
        self.search_query = ""

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        cfg_bar = QFrame()
        cfg_bar.setObjectName("CandTopBar")
        cfg_lay = QHBoxLayout(cfg_bar)
        cfg_lay.setContentsMargins(12, 8, 12, 8)
        cfg_lay.setSpacing(10)

        cfg_lay.addWidget(QLabel("Не открывалась от (дн.):"))
        self.days_spin = QSpinBox()
        self.days_spin.setRange(1, 3650)
        self.days_spin.setValue(int(self.storage.get_setting("cand_unused_days", "60")))
        self.days_spin.setObjectName("NumSpin")
        cfg_lay.addWidget(self.days_spin)

        cfg_lay.addWidget(QLabel("Вес от (МБ):"))
        self.size_spin = QSpinBox()
        self.size_spin.setRange(10, 500000)
        self.size_spin.setSingleStep(100)
        self.size_spin.setValue(int(self.storage.get_setting("cand_min_size_mb", "500")))
        self.size_spin.setObjectName("NumSpin")
        cfg_lay.addWidget(self.size_spin)

        self.upd_cb = QCheckBox("Устаревшая версия")
        self.upd_cb.setChecked(self.storage.get_setting("cand_check_updates", "1") == "1")
        cfg_lay.addWidget(self.upd_cb)

        self.bw_cb = QCheckBox("Чёрные окна")
        self.bw_cb.setChecked(self.storage.get_setting("cand_check_black_windows", "1") == "1")
        cfg_lay.addWidget(self.bw_cb)

        self.apply_btn = QPushButton("Применить")
        self.apply_btn.setObjectName("PrimaryChipBtn")
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        self.apply_btn.clicked.connect(self._save_and_recalc)
        cfg_lay.addWidget(self.apply_btn)

        cfg_lay.addStretch()

        self.excl_btn = QPushButton("Исключения")
        self.excl_btn.setObjectName("ActionChipBtn")
        self.excl_btn.setCursor(Qt.PointingHandCursor)
        self.excl_btn.clicked.connect(self._open_exclusions)
        cfg_lay.addWidget(self.excl_btn)

        layout.addWidget(cfg_bar)

        self.table = QTableWidget(0, 5)
        self.table.setObjectName("CandTable")
        self.table.setHorizontalHeaderLabels(["Объект", "Тип", "Причина попадания в список", "Размер", "Расположение"])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.Interactive)
        hdr.setSectionResizeMode(3, QHeaderView.Interactive)
        hdr.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 200)
        self.table.setColumnWidth(1, 105)
        self.table.setColumnWidth(2, 340)
        self.table.setColumnWidth(3, 95)

        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)

        layout.addWidget(self.table, stretch=1)
        self.status_lbl = QLabel("Нажмите «Проанализировать систему» во вкладке «ОЗУ и Диск» или «Применить» для оценки")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setStyleSheet("font-size: 11px; padding: 5px 12px;")
        layout.addWidget(self.status_lbl)

    def update_from_monitor(self, engine: SystemMonitorEngine, apps: list[dict]):
        self.engine = engine
        self.cached_apps = apps
        self._recalculate()

    def _save_and_recalc(self):
        self.storage.set_setting("cand_unused_days", str(self.days_spin.value()))
        self.storage.set_setting("cand_min_size_mb", str(self.size_spin.value()))
        self.storage.set_setting("cand_check_updates", "1" if self.upd_cb.isChecked() else "0")
        self.storage.set_setting("cand_check_black_windows", "1" if self.bw_cb.isChecked() else "0")
        self._recalculate()

    def _recalculate(self):
        if not self.engine:
            self.engine = SystemMonitorEngine(self.storage)
        if not self.cached_apps:
            self.cached_apps, _ = self.engine.get_snapshot(deep_scan=False)

        self.candidates = self.engine.evaluate_candidates(self.cached_apps)
        self._render_table()

    def apply_search(self, query: str):
        self.search_query = query.strip().lower()
        self._render_table()

    def _render_table(self):
        p = get_theme_palette(self.storage)
        muted_color = QColor(p["text_muted"])
        warn_color = QColor(p["status_warn"])

        filtered = [
            c for c in self.candidates
            if not self.search_query
            or self.search_query in c["name"].lower()
            or self.search_query in c["reasons"].lower()
        ]

        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(filtered))
        for row, item in enumerate(filtered):
            name_item = QTableWidgetItem(item["name"])
            name_item.setData(Qt.UserRole, item)

            type_item = QTableWidgetItem(item.get("type_label", "Программа"))
            type_item.setForeground(muted_color)

            reason_item = QTableWidgetItem(item["reasons"])
            reason_item.setForeground(warn_color)
            reason_item.setToolTip(item["reasons"])

            disk_item = QTableWidgetItem(item["disk_str"])
            disk_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            path_item = QTableWidgetItem(item["folder"] or "—")
            path_item.setForeground(muted_color)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, type_item)
            self.table.setItem(row, 2, reason_item)
            self.table.setItem(row, 3, disk_item)
            self.table.setItem(row, 4, path_item)
        self.table.setUpdatesEnabled(True)

        self.status_lbl.setText(f"Найдено объектов под удаление: {len(filtered)}")

    def _get_selected_app(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.UserRole) if item else None

    def _show_context_menu(self, pos):
        clicked = self.table.itemAt(pos)
        if clicked:
            self.table.selectRow(clicked.row())
        item = self._get_selected_app()
        if not item:
            return

        menu = QMenu(self)
        kind = item.get("kind", "app")

        if kind in ("file", "folder"):
            trash_act = QAction("Удалить в Корзину", self)
            trash_act.triggered.connect(lambda: self._delete_file_candidate(item))
            menu.addAction(trash_act)

            parent_dir = os.path.dirname(item["folder"])
            if os.path.isdir(parent_dir) and self.main_window and hasattr(self.main_window, "open_path_in_explorer"):
                open_act = QAction("Показать в Проводнике CoreDesk", self)
                open_act.triggered.connect(lambda: self.main_window.open_path_in_explorer(parent_dir))
                menu.addAction(open_act)
        else:
            revo_path = find_revo_uninstaller()
            if revo_path:
                revo_act = QAction("Удалить через Revo Uninstaller", self)
                revo_act.triggered.connect(lambda: self._run_revo(revo_path, item["name"]))
                menu.addAction(revo_act)

            if item["uninstall_string"]:
                std_act = QAction("Запустить штатный деинсталлятор", self)
                std_act.triggered.connect(lambda: self._run_std_uninstall(item["uninstall_string"]))
                menu.addAction(std_act)

            sub_act = QAction("Удалить папку и хвосты (подкатегории)...", self)
            sub_act.triggered.connect(lambda: self._delete_subcategories(item))
            menu.addAction(sub_act)

            if item["folder"] and os.path.isdir(item["folder"]) and self.main_window and hasattr(self.main_window, "open_path_in_explorer"):
                menu.addSeparator()
                open_act = QAction("Открыть папку в Проводнике CoreDesk", self)
                open_act.triggered.connect(lambda: self.main_window.open_path_in_explorer(item["folder"]))
                menu.addAction(open_act)

        menu.addSeparator()
        excl_act = QAction("Добавить в исключения (убрать из списка)", self)
        excl_act.triggered.connect(lambda: self._exclude_app(item))
        menu.addAction(excl_act)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _delete_file_candidate(self, item: dict):
        if self.storage.get_setting("pin_enabled", "1") == "1":
            dlg = PinCheckDialog(self.storage, f"Удалить «{item['name']}» в Корзину?", [item["folder"]], self)
            if dlg.exec() != PinCheckDialog.Accepted:
                return
        move_to_trash([item["folder"]])
        self.candidates = [c for c in self.candidates if c["folder"] != item["folder"]]
        self._render_table()

    def _run_revo(self, revo_path: str, app_name: str):
        ok, err = launch_revo_uninstaller(revo_path, app_name)
        if not ok:
            QMessageBox.warning(self, "Не удалось запустить Revo Uninstaller", err)

    def _run_std_uninstall(self, uninstall_str: str):
        ok, err = run_standard_uninstaller(uninstall_str)
        if not ok:
            QMessageBox.warning(self, "Ошибка деинсталлятора", err)

    def _delete_subcategories(self, app: dict):
        targets = []
        if app["folder"]:
            targets.append(app["folder"])
        targets.extend(app.get("tails", []))
        if not targets:
            QMessageBox.information(self, "Нет папок", "Не найдено локальных папок для удаления.")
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
        if removed > 0:
            if not errors:
                QMessageBox.information(self, "Очищено", f"Перемещено в Корзину разделов: {removed}")
            self.cached_apps = [a for a in self.cached_apps if a["name"] != app["name"]]
            self._recalculate()

    def _exclude_app(self, app: dict):
        ident = app["folder"] or app["name"]
        self.storage.add_exclusion(ident, app["name"])
        self._recalculate()

    def _open_exclusions(self):
        dlg = ExclusionsDialog(self.storage, self)
        dlg.exec()
        self._recalculate()
