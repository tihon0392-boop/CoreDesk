from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFrame, QScrollArea, QComboBox, QColorDialog, QFontDialog,
    QLineEdit, QCheckBox, QMessageBox
)

from database.storage import Storage
from backend.explorer_hook import set_default_explorer, set_silent_autostart

class StyleEditorView(QWidget):
    def __init__(self, storage: Storage, main_window=None):
        super().__init__(main_window)
        self.storage = storage
        self.main_window = main_window
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setObjectName("StyleScroll")

        container = QWidget()
        container.setObjectName("StyleContainer")
        self.lay = QVBoxLayout(container)
        self.lay.setContentsMargins(24, 20, 24, 24)
        self.lay.setSpacing(16)

        card_look = self._make_card("Оформление и шрифты интерфейса")
        look_lay = card_look.layout()

        row_theme = QHBoxLayout()
        row_theme.addWidget(QLabel("Цветовая схема окна:"))
        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("StyleCombo")
        self.theme_combo.addItem("Графика (по умолчанию)", "dark")
        self.theme_combo.addItem("Глубокий чёрный (OLED)", "oled")
        self.theme_combo.addItem("Светлый минимализм", "light")
        cur_theme = self.storage.get_setting("theme", "dark")
        idx = self.theme_combo.findData(cur_theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        row_theme.addStretch()
        row_theme.addWidget(self.theme_combo)
        look_lay.addLayout(row_theme)

        row_accent = QHBoxLayout()
        row_accent.addWidget(QLabel("Акцентный цвет кнопок и выделения:"))
        self.accent_btn = QPushButton("Выбрать цвет...")
        self.accent_btn.setObjectName("ActionChipBtn")
        self.accent_btn.setCursor(Qt.PointingHandCursor)
        self.accent_btn.clicked.connect(self._pick_accent_color)
        row_accent.addStretch()
        row_accent.addWidget(self.accent_btn)
        look_lay.addLayout(row_accent)

        row_font = QHBoxLayout()
        row_font.addWidget(QLabel("Основной шрифт программы:"))
        self.font_btn = QPushButton("Настроить шрифт...")
        self.font_btn.setObjectName("ActionChipBtn")
        self.font_btn.setCursor(Qt.PointingHandCursor)
        self.font_btn.clicked.connect(self._pick_global_font)
        row_font.addStretch()
        row_font.addWidget(self.font_btn)
        look_lay.addLayout(row_font)

        emblem_hint = QLabel("Подсказка: чтобы сменить эмблему или шрифт отдельной папки, нажмите правой кнопкой мыши по любому файлу в Проводнике.")
        emblem_hint.setObjectName("MutedLabel")
        emblem_hint.setWordWrap(True)
        emblem_hint.setStyleSheet("font-size: 9pt; margin-top: 4px;")
        look_lay.addWidget(emblem_hint)

        self.lay.addWidget(card_look)

        card_pin = self._make_card("Защита от случайного удаления (PIN-код)")
        pin_lay = card_pin.layout()

        self.pin_enabled_cb = QCheckBox("Запрашивать PIN-код при удалении программ, папок и дубликатов")
        self.pin_enabled_cb.setChecked(self.storage.get_setting("pin_enabled", "1") == "1")
        self.pin_enabled_cb.toggled.connect(lambda c: self.storage.set_setting("pin_enabled", "1" if c else "0"))
        pin_lay.addWidget(self.pin_enabled_cb)

        pin_row = QHBoxLayout()
        pin_row.addWidget(QLabel("Новый PIN-код:"))
        self.pin_edit = QLineEdit()
        self.pin_edit.setEchoMode(QLineEdit.Password)
        self.pin_edit.setPlaceholderText("Введите новый код")
        self.pin_edit.setFixedWidth(160)
        self.pin_edit.setObjectName("StyleInput")

        save_pin_btn = QPushButton("Сохранить PIN")
        save_pin_btn.setObjectName("ActionChipBtn")
        save_pin_btn.setCursor(Qt.PointingHandCursor)
        save_pin_btn.clicked.connect(self._save_pin)

        pin_row.addWidget(self.pin_edit)
        pin_row.addWidget(save_pin_btn)
        pin_row.addStretch()
        pin_lay.addLayout(pin_row)

        self.lay.addWidget(card_pin)

        card_sys = self._make_card("Интеграция с Windows и работа в фоне")
        sys_lay = card_sys.layout()

        self.close_to_tray_cb = QCheckBox("При нажатии на крестик оставлять CoreDesk в фоне (сворачивать в трей)")
        self.close_to_tray_cb.setChecked(self.storage.get_setting("close_to_tray", "1") == "1")
        self.close_to_tray_cb.toggled.connect(self._toggle_close_to_tray)
        sys_lay.addWidget(self.close_to_tray_cb)

        self.replace_exp_cb = QCheckBox(
            "Заменить стандартный Проводник на CoreDesk (папки и перехват окон explorer.exe)")
        self.replace_exp_cb.setChecked(self.storage.get_setting("replace_explorer", "0") == "1")
        self.replace_exp_cb.toggled.connect(self._toggle_explorer_replace)
        sys_lay.addWidget(self.replace_exp_cb)

        self.autostart_cb = QCheckBox("Тихий автозапуск при включении ПК с правами администратора (без окна UAC)")
        self.autostart_cb.setChecked(self.storage.get_setting("silent_autostart", "0") == "1")
        self.autostart_cb.toggled.connect(self._toggle_autostart)
        sys_lay.addWidget(self.autostart_cb)

        sys_hint = QLabel("Снять галочку можно в любой момент — стандартный Проводник Windows мгновенно вернётся.")
        sys_hint.setObjectName("MutedLabel")
        sys_hint.setStyleSheet("font-size: 9pt; margin-top: 4px;")
        sys_lay.addWidget(sys_hint)

        self.lay.addWidget(card_sys)
        self.lay.addStretch()

        scroll.setWidget(container)
        root.addWidget(scroll)

    def _make_card(self, title: str) -> QFrame:
        card = QFrame()
        card.setObjectName("StyleCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        hdr = QLabel(title)
        hdr.setObjectName("SectionTitle")
        lay.addWidget(hdr)
        return card

    def _on_theme_changed(self):
        theme_key = self.theme_combo.currentData()
        self.storage.set_setting("theme", theme_key)
        if self.main_window and hasattr(self.main_window, "apply_theme"):
            self.main_window.apply_theme()

    def _pick_accent_color(self):
        cur = QColor(self.storage.get_setting("accent_color", "#3b82f6"))
        color = QColorDialog.getColor(cur, self, "Выберите акцентный цвет")
        if color.isValid():
            self.storage.set_setting("accent_color", color.name())
            if self.main_window and hasattr(self.main_window, "apply_theme"):
                self.main_window.apply_theme()

    def _pick_global_font(self):
        cur_fam = self.storage.get_setting("global_font_family", "Segoe UI")
        cur_sz = int(self.storage.get_setting("global_font_size", "10"))
        font, ok = QFontDialog.getFont(QFont(cur_fam, cur_sz), self)
        if ok:
            self.storage.set_setting("global_font_family", font.family())
            self.storage.set_setting("global_font_size", str(font.pointSize()))
            if self.main_window and hasattr(self.main_window, "apply_theme"):
                self.main_window.apply_theme()

    def _save_pin(self):
        new_pin = self.pin_edit.text().strip()
        if len(new_pin) < 4:
            QMessageBox.warning(self, "Слишком короткий код", "Введите PIN-код минимум из 4 символов.")
            return
        self.storage.set_setting("pin_code", new_pin)
        self.pin_edit.clear()
        QMessageBox.information(self, "Сохранено", "Новый PIN-код защиты успешно установлен.")

    def _toggle_close_to_tray(self, checked: bool):
        self.storage.set_setting("close_to_tray", "1" if checked else "0")
        if self.main_window and hasattr(self.main_window, "update_tray_hint"):
            self.main_window.update_tray_hint()

    def _toggle_explorer_replace(self, checked: bool):
        ok, err = set_default_explorer(checked)
        if not ok:
            self.replace_exp_cb.blockSignals(True)
            self.replace_exp_cb.setChecked(not checked)
            self.replace_exp_cb.blockSignals(False)
            QMessageBox.warning(self, "Ошибка интеграции", err)
            return
        self.storage.set_setting("replace_explorer", "1" if checked else "0")

    def _toggle_autostart(self, checked: bool):
        ok, err = set_silent_autostart(checked)
        if not ok:
            self.autostart_cb.blockSignals(True)
            self.autostart_cb.setChecked(not checked)
            self.autostart_cb.blockSignals(False)
            QMessageBox.warning(self, "Требуются права администратора", err)
            return
        self.storage.set_setting("silent_autostart", "1" if checked else "0")

