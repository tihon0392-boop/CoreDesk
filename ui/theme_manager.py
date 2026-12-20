from database.storage import Storage

def get_theme_palette(storage: Storage) -> dict:
    theme = storage.get_setting("theme", "dark")
    accent = storage.get_setting("accent_color", "#3b82f6")
    if accent == "#89b4fa":
        accent = "#3b82f6"
    font_family = storage.get_setting("global_font_family", "Segoe UI")
    font_size = storage.get_setting("global_font_size", "10")

    palettes = {
        "dark": {
            "bg_main": "#141414", "bg_bar": "#1c1c1c", "bg_side": "#191919",
            "bg_card": "#1c1c1c", "bg_btn": "#242424", "bg_hover": "#2e2e2e",
            "bg_sel": "#27272a", "bg_hdr": "#171717", "border": "#2b2b2b",
            "text": "#e4e4e7", "text_strong": "#ffffff", "text_muted": "#a1a1aa",
            "status_ok": "#22c55e", "status_warn": "#fbbf24", "status_err": "#f87171",
            "is_light": False,
        },
        "oled": {
            "bg_main": "#000000", "bg_bar": "#0a0a0a", "bg_side": "#050505",
            "bg_card": "#0a0a0a", "bg_btn": "#141414", "bg_hover": "#1f1f1f",
            "bg_sel": "#1f1f22", "bg_hdr": "#080808", "border": "#1f1f1f",
            "text": "#f4f4f5", "text_strong": "#ffffff", "text_muted": "#a1a1aa",
            "status_ok": "#22c55e", "status_warn": "#fbbf24", "status_err": "#f87171",
            "is_light": False,
        },
        "light": {
            "bg_main": "#f4f4f5", "bg_bar": "#ffffff", "bg_side": "#fafafa",
            "bg_card": "#ffffff", "bg_btn": "#e4e4e7", "bg_hover": "#d4d4d8",
            "bg_sel": "#e4e4e7", "bg_hdr": "#f4f4f5", "border": "#d4d4d8",
            "text": "#18181b", "text_strong": "#09090b", "text_muted": "#52525b",
            "status_ok": "#16a34a", "status_warn": "#d97706", "status_err": "#dc2626",
            "is_light": True,
        },
    }
    p = dict(palettes.get(theme, palettes["dark"]))
    p["accent"] = accent
    p["font_family"] = font_family
    p["font_size"] = font_size
    return p

def build_app_stylesheet(p: dict) -> str:
    accent = p["accent"]
    scroll_handle = "#a1a1aa" if p["is_light"] else "#52525b"
    return (
        f'QWidget {{ font-family: "{p["font_family"]}"; font-size: {p["font_size"]}pt; color: {p["text"]}; }}'
        f'QMainWindow, #WorkspaceStack, #ExplorerPane, #FileTable, #MonitorTable, #CandTable, #WatcherTable, #HomeScroll, #HomeContainer, #StyleScroll, #StyleContainer {{ background-color: {p["bg_main"]}; border: none; }}'
        f'#TopBar {{ background-color: {p["bg_bar"]}; border-bottom: 1px solid {p["border"]}; }}'
        f'#StyleCard {{ background-color: {p["bg_card"]}; border: 1px solid {p["border"]}; border-radius: 10px; }}'
        f'#LeftSidebar {{ background-color: {p["bg_side"]}; border-right: 1px solid {p["border"]}; }}'
        f'#TabStrip, #PaneNavBar, #MonitorTopBar, #CandTopBar, #WatcherTopBar {{ background-color: {p["bg_side"]}; border-bottom: 1px solid {p["border"]}; }}'
        f'#PaneStatusBar {{ background-color: {p["bg_side"]}; border-top: 1px solid {p["border"]}; }}'
        f'#MutedHintLabel, #MutedLabel {{ color: {p["text_muted"]}; }}'
        f'#SectionTitle {{ font-size: 11pt; font-weight: 600; color: {p["text_strong"]}; }}'
        f'#WatcherStatusLabel {{ color: {p["status_ok"]}; font-weight: 500; }}'
        f'#NavBtn, #NavActionBtn {{ background-color: transparent; border: none; border-radius: 6px; text-align: left; padding-left: 12px; font-weight: 500; color: {p["text_muted"]}; }}'
        f'#NavBtn:hover, #NavActionBtn:hover {{ background-color: {p["bg_hover"]}; color: {p["text_strong"]}; }}'
        f'#NavBtn:checked {{ background-color: {p["bg_btn"]}; color: {p["text_strong"]}; border-left: 3px solid {accent}; }}'
        f'#PinnedBtn, #ActionChipBtn {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 4px 12px; color: {p["text"]}; }}'
        f'#PinnedBtn:hover, #ActionChipBtn:hover {{ border-color: {accent}; background-color: {p["bg_hover"]}; }}'
        f'#ActionChipBtn:checked, #PrimaryChipBtn {{ background-color: {accent}; border: none; border-radius: 6px; padding: 4px 14px; color: #ffffff; font-weight: 600; }}'
        f'#SearchToggleBtn {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; }}'
        f'#SearchToggleBtn:hover {{ border-color: {accent}; background-color: {p["bg_hover"]}; }}'
        f'#TopSearchInput, #PathEditInput, #StyleInput, #StyleCombo, #NumSpin {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 4px 10px; color: {p["text"]}; }}'
        f'#TopSearchInput, #PathEditInput:focus, #StyleInput:focus, #StyleCombo:focus {{ border-color: {accent}; }}'
        f'QComboBox::drop-down {{ border: none; width: 22px; }}'
        f'QComboBox QAbstractItemView {{ background-color: {p["bg_bar"]}; color: {p["text"]}; border: 1px solid {p["border"]}; selection-background-color: {p["bg_hover"]}; selection-color: {p["text_strong"]}; outline: none; }}'
        f'QCheckBox {{ spacing: 8px; color: {p["text"]}; }}'
        f'QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {p["border"]}; background-color: {p["bg_btn"]}; }}'
        f'QCheckBox::indicator:hover {{ border-color: {accent}; }}'
        f'QCheckBox::indicator:checked {{ background-color: {accent}; border-color: {accent}; }}'
        f'QTabBar::tab {{ background-color: transparent; color: {p["text_muted"]}; padding: 6px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}'
        f'QTabBar::tab:hover {{ background-color: {p["bg_btn"]}; color: {p["text"]}; }}'
        f'QTabBar::tab:selected {{ background-color: {p["bg_main"]}; color: {p["text_strong"]}; font-weight: 600; border-top: 2px solid {accent}; }}'
        f'#TabAddBtn, #NavIconBtn {{ background-color: transparent; border: none; border-radius: 5px; color: {p["text_muted"]}; font-weight: bold; }}'
        f'#TabAddBtn:hover, #NavIconBtn:hover {{ background-color: {p["bg_hover"]}; color: {p["text_strong"]}; }}'
        f'#NavIconBtn:disabled {{ opacity: 0.35; }}'
        f'#PathBadgeBtn {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 0 10px; font-weight: 500; color: {p["text"]}; }}'
        f'#PathBadgeBtn:hover {{ border-color: {accent}; background-color: {p["bg_hover"]}; }}'
        f'#QuickFolderCard, #DriveCard {{ background-color: {p["bg_card"]}; border: 1px solid {p["border"]}; border-radius: 8px; text-align: left; padding: 0 14px; color: {p["text"]}; }}'
        f'#QuickFolderCard:hover, #DriveCard:hover {{ background-color: {p["bg_hover"]}; border-color: {accent}; }}'
        f'#DriveBar {{ background-color: {p["bg_btn"]}; border: none; border-radius: 3px; }}'
        f'#DriveBar::chunk {{ background-color: {accent}; border-radius: 3px; }}'
        f'#FileTable, #MonitorTable, #CandTable, #WatcherTable {{ selection-background-color: {p["bg_sel"]}; selection-color: {p["text_strong"]}; }}'
        f'#FileTable::item:hover, #MonitorTable::item:hover, #CandTable::item:hover, #WatcherTable::item:hover {{ background-color: {p["bg_hover"]}; }}'
        f'QHeaderView::section {{ background-color: {p["bg_hdr"]}; color: {p["text_muted"]}; border: none; border-bottom: 1px solid {p["border"]}; padding: 6px 8px; font-weight: 500; }}'
        f'QSplitter::handle {{ background-color: {p["border"]}; }}'
        f'QMenu {{ background-color: {p["bg_bar"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 4px; color: {p["text"]}; }}'
        f'QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; color: {p["text"]}; }}'
        f'QMenu::item:selected {{ background-color: {p["bg_hover"]}; }}'
        f'QMenu::item:disabled {{ color: {p["text_muted"]}; }}'
        f'QMenu::separator {{ height: 1px; background: {p["border"]}; margin: 4px 8px; }}'
        f'QDialog, QMessageBox, QColorDialog, QFontDialog {{ background-color: {p["bg_side"]}; color: {p["text"]}; }}'
        f'QDialog QLineEdit, QColorDialog QLineEdit, QFontDialog QLineEdit, QColorDialog QSpinBox, QFontDialog QListView {{ background-color: {p["bg_btn"]}; color: {p["text"]}; border: 1px solid {p["border"]}; border-radius: 4px; selection-background-color: {accent}; selection-color: #ffffff; }}'
        f'QDialog QPushButton, QMessageBox QPushButton, QColorDialog QPushButton, QFontDialog QPushButton {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 5px 14px; color: {p["text"]}; }}'
        f'QDialog QPushButton:hover, QMessageBox QPushButton:hover, QColorDialog QPushButton:hover, QFontDialog QPushButton:hover {{ background-color: {p["bg_hover"]}; border-color: {accent}; }}'
        'QScrollBar:vertical { background: transparent; width: 7px; margin: 2px 0; }'
        f'QScrollBar::handle:vertical {{ background: {scroll_handle}; min-height: 28px; border-radius: 3px; }}'
        'QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { height: 0px; background: none; }'
        'QScrollBar:horizontal { background: transparent; height: 7px; margin: 0 2px; }'
        f'QScrollBar::handle:horizontal {{ background: {scroll_handle}; min-width: 28px; border-radius: 3px; }}'
        'QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal, QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { width: 0px; background: none; }'
    )

def build_dialog_stylesheet(p: dict) -> str:
    accent = p["accent"]
    return (
        f'QDialog {{ background-color: {p["bg_side"]}; color: {p["text"]}; font-family: "{p["font_family"]}"; font-size: {p["font_size"]}pt; }}'
        f'QLabel {{ color: {p["text"]}; }}'
        f'#DialogPreviewBox {{ background-color: {p["bg_main"]}; padding: 8px; border-radius: 6px; color: {p["text_muted"]}; font-size: 9pt; }}'
        f'#DialogMutedLabel {{ color: {p["text_muted"]}; }}'
        f'QLineEdit {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 6px 10px; color: {p["text"]}; }}'
        f'QLineEdit:focus {{ border-color: {accent}; }}'
        f'QTableWidget {{ background-color: {p["bg_main"]}; border: 1px solid {p["border"]}; gridline-color: {p["border"]}; color: {p["text"]}; }}'
        f'QHeaderView::section {{ background-color: {p["bg_hdr"]}; color: {p["text_muted"]}; border: none; border-bottom: 1px solid {p["border"]}; padding: 6px; }}'
        f'QPushButton {{ background-color: {p["bg_btn"]}; border: 1px solid {p["border"]}; border-radius: 6px; padding: 7px 14px; color: {p["text"]}; font-weight: 500; }}'
        f'QPushButton:hover {{ background-color: {p["bg_hover"]}; }}'
        f'QPushButton#PrimaryBtn {{ background-color: {accent}; border: none; color: #ffffff; font-weight: 600; }}'
        'QPushButton#DangerBtn { background-color: #dc2626; border: none; color: #ffffff; font-weight: 600; }'
        'QPushButton#DangerBtn:hover { background-color: #b91c1c; }'
    )
