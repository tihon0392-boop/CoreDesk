import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QCheckBox, QWidget, QMessageBox
)

from database.storage import Storage
from ui.theme_manager import get_theme_palette, build_dialog_stylesheet

def apply_dialog_theme(dialog: QDialog, storage: Storage | None = None):
    if storage is None and dialog.parent() and hasattr(dialog.parent(), "storage"):
        storage = dialog.parent().storage
    if storage is not None:
        dialog.setStyleSheet(build_dialog_stylesheet(get_theme_palette(storage)))

class PinCheckDialog(QDialog):
    def __init__(self, storage: Storage, action_description: str, items_preview: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.storage = storage
        self.setWindowTitle("Подтверждение защиты")
        self.setMinimumWidth(420)
        apply_dialog_theme(self, storage)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel(action_description)
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 11pt; font-weight: 600;")
        layout.addWidget(title)

        if items_preview:
            preview_text = "\n".join(items_preview[:8])
            if len(items_preview) > 8:
                preview_text += f"\n... и ещё {len(items_preview) - 8} шт."
            list_lbl = QLabel(preview_text)
            list_lbl.setObjectName("DialogPreviewBox")
            layout.addWidget(list_lbl)

        hint = QLabel("Введите PIN-код для подтверждения (по умолчанию: 1234):")
        hint.setObjectName("DialogMutedLabel")
        layout.addWidget(hint)

        self.pin_input = QLineEdit()
        self.pin_input.setEchoMode(QLineEdit.Password)
        self.pin_input.setPlaceholderText("PIN-код")
        self.pin_input.returnPressed.connect(self._verify)
        layout.addWidget(self.pin_input)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("Подтвердить")
        ok_btn.setObjectName("DangerBtn")
        ok_btn.clicked.connect(self._verify)

        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        layout.addLayout(btns)

    def _verify(self):
        expected = self.storage.get_setting("pin_code", "1234")
        if self.pin_input.text().strip() == expected:
            self.accept()
        else:
            QMessageBox.warning(self, "Неверный PIN-код", "Введён неправильный PIN-код. Операция отменена.")
            self.pin_input.clear()
            self.pin_input.setFocus()

class ChaosPreviewDialog(QDialog):
    def __init__(self, plan: list[dict], parent=None):
        super().__init__(parent)
        self.plan = plan
        self.approved_moves: list[dict] = []
        self.setWindowTitle("Предварительная проверка: Разобрать хаос")
        self.resize(680, 440)
        apply_dialog_theme(self)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        info = QLabel("Проверьте список файлов перед сортировкой. Снимите галочки с тех, которые нужно оставить на месте:")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table = QTableWidget(len(plan), 3)
        self.table.setHorizontalHeaderLabels(["Включить", "Файл", "Папка назначения"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)

        self.checks: list[QCheckBox] = []
        for row, item in enumerate(plan):
            cb = QCheckBox()
            cb.setChecked(True)
            wrap = QWidget()
            w_lay = QHBoxLayout(wrap)
            w_lay.setContentsMargins(0, 0, 0, 0)
            w_lay.setAlignment(Qt.AlignCenter)
            w_lay.addWidget(cb)
            self.table.setCellWidget(row, 0, wrap)
            self.checks.append(cb)

            f_item = QTableWidgetItem(item["filename"])
            f_item.setFlags(f_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 1, f_item)

            c_item = QTableWidgetItem(item["category"])
            c_item.setFlags(c_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 2, c_item)

        layout.addWidget(self.table)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)

        apply_btn = QPushButton("Закрепить и разложить")
        apply_btn.setObjectName("PrimaryBtn")
        apply_btn.clicked.connect(self._confirm)

        btns.addWidget(cancel_btn)
        btns.addWidget(apply_btn)
        layout.addLayout(btns)

    def _confirm(self):
        self.approved_moves = [self.plan[i] for i, cb in enumerate(self.checks) if cb.isChecked()]
        self.accept()

class DuplicatesDialog(QDialog):
    def __init__(self, groups: list[list[str]], parent=None):
        super().__init__(parent)
        self.selected_paths: list[str] = []
        self.setWindowTitle("Найденные дубликаты в папке")
        self.resize(680, 420)
        apply_dialog_theme(self)

        layout = QVBoxLayout(self)
        info = QLabel("Оригинал оставлен без галочки, копии отмечены для перемещения в Корзину:")
        layout.addWidget(info)

        flat_rows = []
        for idx, grp in enumerate(groups, 1):
            for pos, path in enumerate(grp):
                flat_rows.append((idx, pos > 0, path))

        self.table = QTableWidget(len(flat_rows), 3)
        self.table.setHorizontalHeaderLabels(["Удалить", "Группа", "Файл"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)

        self.row_checks: list[tuple[QCheckBox, str]] = []
        for row, (grp_id, is_copy, path) in enumerate(flat_rows):
            cb = QCheckBox()
            cb.setChecked(is_copy)
            wrap = QWidget()
            w_lay = QHBoxLayout(wrap)
            w_lay.setContentsMargins(0, 0, 0, 0)
            w_lay.setAlignment(Qt.AlignCenter)
            w_lay.addWidget(cb)
            self.table.setCellWidget(row, 0, wrap)
            self.row_checks.append((cb, path))

            self.table.setItem(row, 1, QTableWidgetItem(f"Копия #{grp_id}"))
            self.table.setItem(row, 2, QTableWidgetItem(os.path.basename(path)))

        layout.addWidget(self.table)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)

        del_btn = QPushButton("Удалить выбранные")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self._confirm)

        btns.addWidget(cancel_btn)
        btns.addWidget(del_btn)
        layout.addLayout(btns)

    def _confirm(self):
        self.selected_paths = [path for cb, path in self.row_checks if cb.isChecked()]
        self.accept()
