from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from auth_manager import (
    BrowserLoginCompleteWorker,
    fetch_avatar_bytes,
    import_official_launcher_account,
    start_browser_login,
)
from game_runner import GameLaunchWorker
from mod_manager import (
    CombinedSearchWorker,
    IconBatchWorker,
    ModInstallWorker,
    ModpackInstallWorker,
)
from profile_store import ProfileStore
from theme import STYLESHEET


class ProjectCardWidget(QFrame):
    def __init__(
        self,
        hit: dict[str, Any],
        action_text: str,
        on_action: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ModItemCard")

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(12)

        self.icon_lbl = QLabel(self)
        self.icon_lbl.setFixedSize(48, 48)
        self.icon_lbl.setAlignment(Qt.AlignCenter)
        self.icon_lbl.setStyleSheet(
            "background-color: #181B20; border: 1px solid #2F3542; border-radius: 8px; font-weight: 800; color: #6EA4FF;"
        )
        self.icon_lbl.setText((hit.get("title") or "M")[:2].upper())
        row.addWidget(self.icon_lbl)

        info = QVBoxLayout()
        info.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(hit.get("title", "Unknown"), self)
        title.setStyleSheet("font-size: 14px; font-weight: 700; color: #F3F6FB;")

        author = QLabel(f"by {hit.get('author', 'Unknown')}", self)
        author.setStyleSheet("font-size: 11px; color: #9CA7B8;")

        src_pill = QLabel(hit.get("source", "Modrinth"), self)
        src_pill.setObjectName("PillTag")

        dl_pill = QLabel(f"{hit.get('downloads', 0):,}", self)
        dl_pill.setObjectName("PillTag")

        top.addWidget(title)
        top.addWidget(author)
        top.addStretch()
        top.addWidget(src_pill)
        top.addWidget(dl_pill)

        desc = QLabel(hit.get("description", "No description."), self)
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 12px; color: #A6B1C2;")

        info.addLayout(top)
        info.addWidget(desc)
        row.addLayout(info, stretch=1)

        self.btn = QPushButton(action_text, self)
        self.btn.setObjectName("PrimarySmall")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(lambda: on_action(hit, self.btn))
        row.addWidget(self.btn)

    def set_icon(self, img_bytes: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(img_bytes):
            self.icon_lbl.setText("")
            self.icon_lbl.setPixmap(
                pix.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )


class LauncherWindow(QMainWindow):
    VERSIONS = [
        "1.21.4", "1.21.1", "1.21",
        "1.20.6", "1.20.4", "1.20.1", "1.19.4", "1.19.2",
        "1.18.2", "1.16.5", "1.12.2", "1.8.9", "1.8",
    ]
    LOADERS = ["Fabric", "Forge", "NeoForge"]

    def __init__(self, store: ProfileStore | None = None) -> None:
        super().__init__()
        self.store = store or ProfileStore()
        self.data = self.store.load()
        self._drag_offset: QPoint | None = None

        self._mod_cards: dict[str, ProjectCardWidget] = {}
        self._pack_cards: dict[str, ProjectCardWidget] = {}

        self._login_worker: BrowserLoginCompleteWorker | None = None
        self._launch_worker: GameLaunchWorker | None = None
        self._search_worker: CombinedSearchWorker | None = None
        self._pack_search_worker: CombinedSearchWorker | None = None
        self._icon_worker: IconBatchWorker | None = None
        self._pack_icon_worker: IconBatchWorker | None = None
        self._install_worker: ModInstallWorker | None = None
        self._pack_install_worker: ModpackInstallWorker | None = None

        self._page_fade_anim: QPropertyAnimation | None = None
        self._page_slide_anim: QPropertyAnimation | None = None
        self._progress_anim: QPropertyAnimation | None = None

        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(STYLESHEET)
        self.resize(980, 620)
        self.setMinimumSize(880, 560)

        self._build_ui()
        self._refresh_account_ui()
        self._populate_profiles()
        self._load_active_profile()
        self._refresh_installed_mods()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)

        self.shell = QFrame(central)
        self.shell.setObjectName("WindowShell")
        outer.addWidget(self.shell)

        root = QHBoxLayout(self.shell)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self._build_top_bar())

        self.pages = QStackedWidget(self.shell)
        self._page_opacity = QGraphicsOpacityEffect(self.pages)
        self._page_opacity.setOpacity(1.0)
        self.pages.setGraphicsEffect(self._page_opacity)

        self.pages.addWidget(self._build_play_page())
        self.pages.addWidget(self._build_mods_page())
        self.pages.addWidget(self._build_modpacks_page())
        self.pages.addWidget(self._build_profiles_share_page())

        right.addWidget(self.pages, stretch=1)
        root.addLayout(right, stretch=1)

    def _build_sidebar(self) -> QFrame:
        side = QFrame(self.shell)
        side.setObjectName("Sidebar")
        side.setFixedWidth(205)

        box = QVBoxLayout(side)
        box.setContentsMargins(14, 18, 14, 16)
        box.setSpacing(8)

        brand = QLabel("SINGULARITY", side)
        brand.setObjectName("BrandTitle")
        box.addWidget(brand)
        box.addSpacing(10)

        self.nav_buttons: list[QPushButton] = []
        for idx, name in enumerate(["Play", "Mods", "Modpacks", "Profiles & Share"]):
            btn = QPushButton(name, side)
            btn.setObjectName("SideNavBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _chk, i=idx: self._switch_page(i))
            box.addWidget(btn)
            self.nav_buttons.append(btn)

        self.nav_buttons[0].setChecked(True)
        box.addStretch()

        acct_card = QFrame(side)
        acct_card.setObjectName("SurfaceCard")
        a_box = QVBoxLayout(acct_card)
        a_box.setContentsMargins(10, 10, 10, 10)
        a_box.setSpacing(8)

        u_row = QHBoxLayout()
        u_row.setSpacing(8)
        self.avatar_lbl = QLabel(acct_card)
        self.avatar_lbl.setFixedSize(32, 32)
        self.avatar_lbl.setAlignment(Qt.AlignCenter)
        self.avatar_lbl.setStyleSheet(
            "background-color: #1E6BFF; border-radius: 6px; font-weight: 800; color: #FFFFFF;"
        )
        self.avatar_lbl.setText("MC")

        n_col = QVBoxLayout()
        n_col.setSpacing(1)
        self.acct_name_lbl = QLabel("Offline", acct_card)
        self.acct_name_lbl.setStyleSheet("font-weight: 700; font-size: 12px;")
        self.acct_sub_lbl = QLabel("Not signed in", acct_card)
        self.acct_sub_lbl.setStyleSheet("font-size: 10px; color: #9CA7B8;")
        n_col.addWidget(self.acct_name_lbl)
        n_col.addWidget(self.acct_sub_lbl)

        u_row.addWidget(self.avatar_lbl)
        u_row.addLayout(n_col, stretch=1)
        a_box.addLayout(u_row)

        self.signin_btn = QPushButton("Microsoft Sign In", acct_card)
        self.signin_btn.setObjectName("PrimarySmall")
        self.signin_btn.setCursor(Qt.PointingHandCursor)
        self.signin_btn.clicked.connect(self._handle_signin)
        a_box.addWidget(self.signin_btn)

        self.official_btn = QPushButton("Use Official Launcher Login", acct_card)
        self.official_btn.setObjectName("GhostButton")
        self.official_btn.setCursor(Qt.PointingHandCursor)
        self.official_btn.clicked.connect(self._handle_official_login)
        a_box.addWidget(self.official_btn)

        box.addWidget(acct_card)
        return side

    def _build_top_bar(self) -> QFrame:
        bar = QFrame(self.shell)
        bar.setObjectName("TopHeader")
        bar.setFixedHeight(52)

        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 0, 14, 0)

        self.page_title_lbl = QLabel("Play", bar)
        self.page_title_lbl.setObjectName("PageTitle")
        row.addWidget(self.page_title_lbl)
        row.addStretch()

        min_btn = QPushButton("—", bar)
        min_btn.setObjectName("WindowControl")
        min_btn.clicked.connect(self.showMinimized)

        close_btn = QPushButton("✕", bar)
        close_btn.setObjectName("WindowControl")
        close_btn.clicked.connect(self.close)

        row.addWidget(min_btn)
        row.addWidget(close_btn)
        return bar

    def _build_play_page(self) -> QWidget:
        page = QWidget(self.shell)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(14)

        cfg_card = QFrame(page)
        cfg_card.setObjectName("SurfaceCard")
        grid = QGridLayout(cfg_card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        for col, h in enumerate(["Profile", "Version", "Mode", "Loader"]):
            lbl = QLabel(h, cfg_card)
            lbl.setObjectName("SectionLabel")
            grid.addWidget(lbl, 0, col)

        self.profile_combo = QComboBox(cfg_card)
        self.profile_combo.currentTextChanged.connect(self._on_profile_changed)

        self.version_combo = QComboBox(cfg_card)
        self.version_combo.addItems(self.VERSIONS)
        self.version_combo.currentTextChanged.connect(self._persist_current_profile)

        self.mode_combo = QComboBox(cfg_card)
        self.mode_combo.addItems(["Modded", "Not Modded"])
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)

        self.loader_combo = QComboBox(cfg_card)
        self.loader_combo.addItems(self.LOADERS)
        self.loader_combo.currentTextChanged.connect(self._persist_current_profile)

        grid.addWidget(self.profile_combo, 1, 0)
        grid.addWidget(self.version_combo, 1, 1)
        grid.addWidget(self.mode_combo, 1, 2)
        grid.addWidget(self.loader_combo, 1, 3)
        layout.addWidget(cfg_card)

        ram_card = QFrame(page)
        ram_card.setObjectName("SurfaceCard")
        r_box = QVBoxLayout(ram_card)
        r_box.setContentsMargins(16, 14, 16, 14)
        r_box.setSpacing(8)

        r_hdr = QHBoxLayout()
        r_lbl = QLabel("RAM Allocation", ram_card)
        r_lbl.setObjectName("SectionLabel")
        self.ram_val_lbl = QLabel("4.0 GB (4096 MB)", ram_card)
        self.ram_val_lbl.setObjectName("ValueReadout")

        folder_btn = QPushButton("Open Folder", ram_card)
        folder_btn.setObjectName("GhostButton")
        folder_btn.clicked.connect(self._open_game_folder)

        r_hdr.addWidget(r_lbl)
        r_hdr.addStretch()
        r_hdr.addWidget(self.ram_val_lbl)
        r_hdr.addSpacing(10)
        r_hdr.addWidget(folder_btn)

        self.ram_slider = QSlider(Qt.Horizontal, ram_card)
        self.ram_slider.setRange(2048, 16384)
        self.ram_slider.setSingleStep(512)
        self.ram_slider.setPageStep(1024)
        self.ram_slider.valueChanged.connect(self._on_ram_changed)

        r_box.addLayout(r_hdr)
        r_box.addWidget(self.ram_slider)
        layout.addWidget(ram_card)

        mods_card = QFrame(page)
        mods_card.setObjectName("SurfaceCard")
        m_box = QVBoxLayout(mods_card)
        m_box.setContentsMargins(16, 12, 16, 12)
        m_box.setSpacing(8)

        m_hdr = QHBoxLayout()
        m_lbl = QLabel("Installed Mods", mods_card)
        m_lbl.setObjectName("SectionLabel")
        rm_btn = QPushButton("Remove Selected", mods_card)
        rm_btn.setObjectName("GhostButton")
        rm_btn.clicked.connect(self._remove_selected_mod)
        m_hdr.addWidget(m_lbl)
        m_hdr.addStretch()
        m_hdr.addWidget(rm_btn)

        self.installed_list = QListWidget(mods_card)
        self.installed_list.setStyleSheet(
            "QListWidget { background-color: #181B20; border: 1px solid #2F3542; border-radius: 8px; padding: 4px; }"
            "QListWidget::item { padding: 6px 8px; border-radius: 5px; }"
            "QListWidget::item:selected { background-color: rgba(30,107,255,0.22); }"
        )
        m_box.addLayout(m_hdr)
        m_box.addWidget(self.installed_list, stretch=1)
        layout.addWidget(mods_card, stretch=1)

        play_card = QFrame(page)
        play_card.setObjectName("SurfaceCard")
        p_row = QHBoxLayout(play_card)
        p_row.setContentsMargins(16, 12, 16, 12)
        p_row.setSpacing(16)

        st_col = QVBoxLayout()
        st_col.setSpacing(6)
        self.status_lbl = QLabel("Ready", play_card)
        self.status_lbl.setObjectName("StatusText")
        self.progress_bar = QProgressBar(play_card)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        st_col.addWidget(self.status_lbl)
        st_col.addWidget(self.progress_bar)

        self.play_btn = QPushButton("PLAY", play_card)
        self.play_btn.setObjectName("LaunchButton")
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.setMinimumWidth(160)
        self.play_btn.clicked.connect(self._start_launch)

        p_row.addLayout(st_col, stretch=1)
        p_row.addWidget(self.play_btn)
        layout.addWidget(play_card)
        return page

    def _build_mods_page(self) -> QWidget:
        page = QWidget(self.shell)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)

        bar = QFrame(page)
        bar.setObjectName("SurfaceCard")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(10)

        self.mod_search_input = QLineEdit(bar)
        self.mod_search_input.setPlaceholderText("Search Modrinth & Forge mods (Sodium, JEI, Create, Iris)...")
        self.mod_search_input.returnPressed.connect(self._search_mods)

        btn = QPushButton("Search", bar)
        btn.setObjectName("PrimarySmall")
        btn.clicked.connect(self._search_mods)

        self.mod_pill = QLabel("1.21.4 • Fabric", bar)
        self.mod_pill.setObjectName("PillTag")

        row.addWidget(self.mod_search_input, stretch=1)
        row.addWidget(btn)
        row.addWidget(self.mod_pill)
        layout.addWidget(bar)

        self.mods_scroll = QScrollArea(page)
        self.mods_scroll.setWidgetResizable(True)
        self.mods_wrap = QWidget()
        self.mods_box = QVBoxLayout(self.mods_wrap)
        self.mods_box.setContentsMargins(0, 0, 4, 0)
        self.mods_box.setSpacing(8)
        self.mods_box.addStretch()
        self.mods_scroll.setWidget(self.mods_wrap)
        layout.addWidget(self.mods_scroll, stretch=1)

        self.mod_status_lbl = QLabel("Search and install mods with automatic dependency resolution.", page)
        self.mod_status_lbl.setObjectName("StatusText")
        layout.addWidget(self.mod_status_lbl)
        return page

    def _build_modpacks_page(self) -> QWidget:
        page = QWidget(self.shell)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)

        bar = QFrame(page)
        bar.setObjectName("SurfaceCard")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(10)

        self.pack_search_input = QLineEdit(bar)
        self.pack_search_input.setPlaceholderText("Search Modrinth & Forge modpacks...")
        self.pack_search_input.returnPressed.connect(self._search_packs)

        s_btn = QPushButton("Search", bar)
        s_btn.setObjectName("PrimarySmall")
        s_btn.clicked.connect(self._search_packs)

        imp_btn = QPushButton("Import .mrpack / Forge .zip", bar)
        imp_btn.setObjectName("GhostButton")
        imp_btn.clicked.connect(self._import_pack_file)

        row.addWidget(self.pack_search_input, stretch=1)
        row.addWidget(s_btn)
        row.addWidget(imp_btn)
        layout.addWidget(bar)

        self.packs_scroll = QScrollArea(page)
        self.packs_scroll.setWidgetResizable(True)
        self.packs_wrap = QWidget()
        self.packs_box = QVBoxLayout(self.packs_wrap)
        self.packs_box.setContentsMargins(0, 0, 4, 0)
        self.packs_box.setSpacing(8)
        self.packs_box.addStretch()
        self.packs_scroll.setWidget(self.packs_wrap)
        layout.addWidget(self.packs_scroll, stretch=1)

        self.pack_status_lbl = QLabel("Download modpacks or import local .mrpack / Forge .zip files.", page)
        self.pack_status_lbl.setObjectName("StatusText")
        layout.addWidget(self.pack_status_lbl)
        return page

    def _build_profiles_share_page(self) -> QWidget:
        page = QWidget(self.shell)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(14)

        create_card = QFrame(page)
        create_card.setObjectName("SurfaceCard")
        c_box = QVBoxLayout(create_card)
        c_box.setContentsMargins(16, 14, 16, 14)
        c_box.setSpacing(10)
        c_lbl = QLabel("New Profile", create_card)
        c_lbl.setObjectName("SectionLabel")
        c_row = QHBoxLayout()
        self.new_prof_input = QLineEdit(create_card)
        self.new_prof_input.setPlaceholderText("Profile name...")
        c_btn = QPushButton("Create", create_card)
        c_btn.setObjectName("PrimarySmall")
        c_btn.clicked.connect(self._create_profile)
        c_row.addWidget(self.new_prof_input, stretch=1)
        c_row.addWidget(c_btn)
        c_box.addWidget(c_lbl)
        c_box.addLayout(c_row)
        layout.addWidget(create_card)

        share_card = QFrame(page)
        share_card.setObjectName("SurfaceCard")
        s_box = QVBoxLayout(share_card)
        s_box.setContentsMargins(16, 14, 16, 14)
        s_box.setSpacing(10)
        s_lbl = QLabel("Share / Import Profile Code", share_card)
        s_lbl.setObjectName("SectionLabel")

        ex_row = QHBoxLayout()
        self.share_out = QLineEdit(share_card)
        self.share_out.setReadOnly(True)
        self.share_out.setPlaceholderText("Generated SING-... code appears here")
        gen_btn = QPushButton("Copy Share Code", share_card)
        gen_btn.setObjectName("PrimarySmall")
        gen_btn.clicked.connect(self._copy_share_code)
        ex_row.addWidget(self.share_out, stretch=1)
        ex_row.addWidget(gen_btn)

        im_row = QHBoxLayout()
        self.share_in = QLineEdit(share_card)
        self.share_in.setPlaceholderText("Paste SING-... code to import profile")
        im_btn = QPushButton("Import Code", share_card)
        im_btn.setObjectName("GhostButton")
        im_btn.clicked.connect(self._import_share_code)
        im_row.addWidget(self.share_in, stretch=1)
        im_row.addWidget(im_btn)

        s_box.addWidget(s_lbl)
        s_box.addLayout(ex_row)
        s_box.addLayout(im_row)
        layout.addWidget(share_card)
        layout.addStretch()
        return page

    def _switch_page(self, idx: int) -> None:
        titles = ["Play", "Mods", "Modpacks", "Profiles & Share"]
        self.page_title_lbl.setText(titles[idx])
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == idx)

        self.pages.setCurrentIndex(idx)
        cur_widget = self.pages.currentWidget()

        self._page_opacity.setOpacity(0.0)
        self._page_fade_anim = QPropertyAnimation(self._page_opacity, b"opacity", self)
        self._page_fade_anim.setDuration(240)
        self._page_fade_anim.setStartValue(0.0)
        self._page_fade_anim.setEndValue(1.0)
        self._page_fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._page_fade_anim.start()

        if cur_widget is not None:
            end_pos = cur_widget.pos()
            start_pos = QPoint(end_pos.x() + 18, end_pos.y())
            cur_widget.move(start_pos)
            self._page_slide_anim = QPropertyAnimation(cur_widget, b"pos", self)
            self._page_slide_anim.setDuration(240)
            self._page_slide_anim.setStartValue(start_pos)
            self._page_slide_anim.setEndValue(end_pos)
            self._page_slide_anim.setEasingCurve(QEasingCurve.OutCubic)
            self._page_slide_anim.start()

        if idx == 1:
            self._update_pill()
            if not self._mod_cards:
                self._search_mods()
        elif idx == 2 and not self._pack_cards:
            self._search_packs()

    def _animate_progress(self, target: int) -> None:
        self._progress_anim = QPropertyAnimation(self.progress_bar, b"value", self)
        self._progress_anim.setDuration(240)
        self._progress_anim.setStartValue(self.progress_bar.value())
        self._progress_anim.setEndValue(target)
        self._progress_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._progress_anim.start()

    def _populate_profiles(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        names = [p["name"] for p in self.data["profiles"]]
        self.profile_combo.addItems(names)
        active = self.data.get("active_profile")
        if active in names:
            self.profile_combo.setCurrentText(active)
        self.profile_combo.blockSignals(False)

    def _current_profile(self) -> dict[str, Any]:
        name = self.profile_combo.currentText()
        for p in self.data["profiles"]:
            if p["name"] == name:
                return p
        return self.data["profiles"][0]

    def _load_active_profile(self) -> None:
        p = self._current_profile()
        self.version_combo.blockSignals(True)
        self.mode_combo.blockSignals(True)
        self.loader_combo.blockSignals(True)
        self.ram_slider.blockSignals(True)

        ver = p.get("version", "1.21.4")
        if self.version_combo.findText(ver) == -1:
            self.version_combo.insertItem(0, ver)
        self.version_combo.setCurrentText(ver)

        is_modded = bool(p.get("modded", True))
        self.mode_combo.setCurrentText("Modded" if is_modded else "Not Modded")
        self.loader_combo.setEnabled(is_modded)

        loader = p.get("loader", "Fabric")
        if self.loader_combo.findText(loader) == -1:
            loader = "Fabric"
        self.loader_combo.setCurrentText(loader)

        ram = int(p.get("ram_mb", 4096))
        self.ram_slider.setValue(ram)
        self.ram_val_lbl.setText(f"{ram / 1024:.1f} GB ({ram} MB)")

        self.version_combo.blockSignals(False)
        self.mode_combo.blockSignals(False)
        self.loader_combo.blockSignals(False)
        self.ram_slider.blockSignals(False)

        self.data["active_profile"] = p["name"]
        self.store.save(self.data)
        self._update_pill()

    def _on_mode_changed(self, mode_text: str) -> None:
        self.loader_combo.setEnabled(mode_text == "Modded")
        self._persist_current_profile()

    def _on_profile_changed(self, _name: str) -> None:
        self._load_active_profile()

    def _on_ram_changed(self, val: int) -> None:
        snapped = round(val / 512) * 512
        if snapped != val:
            self.ram_slider.blockSignals(True)
            self.ram_slider.setValue(snapped)
            self.ram_slider.blockSignals(False)
        self.ram_val_lbl.setText(f"{snapped / 1024:.1f} GB ({snapped} MB)")
        self._persist_current_profile()

    def _persist_current_profile(self) -> None:
        p = self._current_profile()
        p["version"] = self.version_combo.currentText()
        p["modded"] = self.mode_combo.currentText() == "Modded"
        p["loader"] = self.loader_combo.currentText()
        p["ram_mb"] = int(self.ram_slider.value())
        self.data["active_profile"] = p["name"]
        self.store.save(self.data)
        self._update_pill()

    def _update_pill(self) -> None:
        p = self._current_profile()
        loader_tag = p.get("loader", "Fabric") if p.get("modded", True) else "Vanilla"
        self.mod_pill.setText(f"{p.get('version')} • {loader_tag}")

    def _refresh_account_ui(self) -> None:
        acct = self.data.get("account", {})
        if acct.get("signed_in") and acct.get("access_token"):
            name = acct.get("name", "Player")
            self.acct_name_lbl.setText(name)
            self.acct_sub_lbl.setText("Servers Enabled")
            self.signin_btn.setText("Sign Out")
            self.official_btn.setVisible(False)
            raw = fetch_avatar_bytes(acct.get("uuid") or name)
            if raw:
                pix = QPixmap()
                if pix.loadFromData(raw):
                    self.avatar_lbl.setText("")
                    self.avatar_lbl.setPixmap(
                        pix.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    )
        else:
            self.acct_name_lbl.setText("Offline")
            self.acct_sub_lbl.setText("Sign in for servers")
            self.signin_btn.setText("Microsoft Sign In")
            self.official_btn.setVisible(True)
            self.avatar_lbl.clear()
            self.avatar_lbl.setText("MC")

    def _handle_signin(self) -> None:
        if self.data.get("account", {}).get("signed_in"):
            self.data["account"] = {
                "signed_in": False,
                "name": "OfflinePlayer",
                "uuid": "",
                "access_token": "",
                "refresh_token": "",
                "source": "Offline",
            }
            self.store.save(self.data)
            self._refresh_account_ui()
            self.status_lbl.setText("Signed out.")
            return

        if self._login_worker and self._login_worker.isRunning():
            return

        try:
            _login_url, state, verifier = start_browser_login()
        except Exception as exc:
            self.status_lbl.setText(f"Browser login error: {exc}")
            QMessageBox.warning(self, "Sign In Error", str(exc))
            return

        redirected_url, ok = QInputDialog.getText(
            self,
            "Complete Browser Sign In",
            "Sign in at the browser window that opened, then paste the full URL from your address bar here:",
        )
        if not ok or not redirected_url.strip():
            self.status_lbl.setText("Sign in cancelled.")
            return

        self.signin_btn.setEnabled(False)
        self.signin_btn.setText("Signing In...")
        self._login_worker = BrowserLoginCompleteWorker(redirected_url, state, verifier)
        self._login_worker.status_update.connect(self.status_lbl.setText)
        self._login_worker.login_success.connect(self._on_login_success)
        self._login_worker.login_failed.connect(self._on_login_failed)
        self._login_worker.start()

    def _handle_official_login(self) -> None:
        try:
            account = import_official_launcher_account()
        except Exception as exc:
            self.status_lbl.setText(f"Official login error: {exc}")
            QMessageBox.warning(self, "Official Launcher Login", str(exc))
            return
        self._on_login_success(account)

    def _on_login_success(self, account: dict[str, Any]) -> None:
        self.data["account"] = account
        self.store.save(self.data)
        self._refresh_account_ui()
        self.signin_btn.setEnabled(True)
        self.status_lbl.setText(f"Signed in as {account['name']} — Multiplayer servers ready!")

    def _on_login_failed(self, err: str) -> None:
        self.signin_btn.setEnabled(True)
        self._refresh_account_ui()
        self.status_lbl.setText(f"Sign-in failed: {err}")
        QMessageBox.warning(self, "Microsoft Sign-In", err)

    def _mods_dir(self) -> Path:
        return Path(self.data["minecraft_dir"]) / "mods"

    def _clear_cards(self, box: QVBoxLayout) -> None:
        while box.count() > 1:
            item = box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _search_mods(self) -> None:
        p = self._current_profile()
        loader = p.get("loader", "Fabric") if p.get("modded", True) else "fabric"
        self.mod_status_lbl.setText("Searching Modrinth & Forge...")
        self._search_worker = CombinedSearchWorker(
            query=self.mod_search_input.text(),
            mc_version=p.get("version", "1.21.4"),
            loader=loader,
            project_type="mod",
        )
        self._search_worker.results_ready.connect(self._render_mods)
        self._search_worker.error_occurred.connect(
            lambda e: self.mod_status_lbl.setText(f"Search error: {e}")
        )
        self._search_worker.start()

    def _render_mods(self, hits: list[dict[str, Any]]) -> None:
        self._clear_cards(self.mods_box)
        self._mod_cards.clear()
        icons: list[tuple[str, str]] = []

        for hit in hits:
            card = ProjectCardWidget(hit, "Install", self._install_mod, self.mods_wrap)
            self.mods_box.insertWidget(self.mods_box.count() - 1, card)
            key = f"{hit.get('source')}:{hit.get('project_id')}"
            self._mod_cards[key] = card
            if hit.get("icon_url"):
                icons.append((key, hit["icon_url"]))

        self.mod_status_lbl.setText(f"Found {len(hits)} mods.")
        self._icon_worker = IconBatchWorker(icons)
        self._icon_worker.icon_loaded.connect(self._set_mod_icon)
        self._icon_worker.start()

    def _set_mod_icon(self, key: str, data: bytes) -> None:
        if key in self._mod_cards:
            self._mod_cards[key].set_icon(data)

    def _install_mod(self, hit: dict[str, Any], btn: QPushButton) -> None:
        p = self._current_profile()
        if not p.get("modded", True):
            p["modded"] = True
            self.mode_combo.setCurrentText("Modded")
            self._persist_current_profile()

        btn.setEnabled(False)
        btn.setText("Installing...")
        self._install_worker = ModInstallWorker(
            item=hit,
            mc_version=p.get("version", "1.21.4"),
            loader=p.get("loader", "Fabric"),
            mods_dir=self._mods_dir(),
        )
        self._install_worker.progress.connect(self.mod_status_lbl.setText)
        self._install_worker.finished_install.connect(lambda files, b=btn: self._on_mod_done(files, b))
        self._install_worker.error_occurred.connect(lambda err, b=btn: self._on_mod_err(err, b))
        self._install_worker.start()

    def _on_mod_done(self, files: list[str], btn: QPushButton) -> None:
        btn.setText("Installed")
        self._refresh_installed_mods()
        self.mod_status_lbl.setText(f"Installed: {', '.join(files)}")

    def _on_mod_err(self, err: str, btn: QPushButton) -> None:
        btn.setEnabled(True)
        btn.setText("Install")
        self.mod_status_lbl.setText(f"Error: {err}")
        QMessageBox.warning(self, "Install Failed", err)

    def _search_packs(self) -> None:
        self.pack_status_lbl.setText("Searching modpacks...")
        self._pack_search_worker = CombinedSearchWorker(
            query=self.pack_search_input.text(),
            mc_version="",
            loader="",
            project_type="modpack",
        )
        self._pack_search_worker.results_ready.connect(self._render_packs)
        self._pack_search_worker.error_occurred.connect(
            lambda e: self.pack_status_lbl.setText(f"Search error: {e}")
        )
        self._pack_search_worker.start()

    def _render_packs(self, hits: list[dict[str, Any]]) -> None:
        self._clear_cards(self.packs_box)
        self._pack_cards.clear()
        icons: list[tuple[str, str]] = []

        for hit in hits:
            card = ProjectCardWidget(hit, "Install Pack", self._install_pack, self.packs_wrap)
            self.packs_box.insertWidget(self.packs_box.count() - 1, card)
            key = f"{hit.get('source')}:{hit.get('project_id')}"
            self._pack_cards[key] = card
            if hit.get("icon_url"):
                icons.append((key, hit["icon_url"]))

        self.pack_status_lbl.setText(f"Found {len(hits)} modpacks.")
        self._pack_icon_worker = IconBatchWorker(icons)
        self._pack_icon_worker.icon_loaded.connect(self._set_pack_icon)
        self._pack_icon_worker.start()

    def _set_pack_icon(self, key: str, data: bytes) -> None:
        if key in self._pack_cards:
            self._pack_cards[key].set_icon(data)

    def _install_pack(self, hit: dict[str, Any], btn: QPushButton) -> None:
        btn.setEnabled(False)
        btn.setText("Installing...")
        self._pack_install_worker = ModpackInstallWorker(
            mc_dir=self.data["minecraft_dir"],
            project_id=hit["project_id"],
            pack_title=hit["title"],
        )
        self._pack_install_worker.progress.connect(self.pack_status_lbl.setText)
        self._pack_install_worker.finished_pack.connect(lambda prof, b=btn: self._on_pack_done(prof, b))
        self._pack_install_worker.error_occurred.connect(lambda err, b=btn: self._on_pack_err(err, b))
        self._pack_install_worker.start()

    def _import_pack_file(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Select Modpack Archive",
            str(Path.home() / "Downloads"),
            "Modpacks (*.mrpack *.zip)",
        )
        if not path_str:
            return
        self.pack_status_lbl.setText("Importing modpack archive...")
        self._pack_install_worker = ModpackInstallWorker(
            mc_dir=self.data["minecraft_dir"],
            local_archive_path=Path(path_str),
        )
        self._pack_install_worker.progress.connect(self.pack_status_lbl.setText)
        self._pack_install_worker.finished_pack.connect(lambda prof: self._on_pack_done(prof, None))
        self._pack_install_worker.error_occurred.connect(lambda err: self._on_pack_err(err, None))
        self._pack_install_worker.start()

    def _on_pack_done(self, prof: dict[str, Any], btn: QPushButton | None) -> None:
        if btn:
            btn.setText("Installed")
        self.data["profiles"] = [x for x in self.data["profiles"] if x["name"] != prof["name"]]
        self.data["profiles"].append(prof)
        self.data["active_profile"] = prof["name"]
        self.store.save(self.data)
        self._populate_profiles()
        self._load_active_profile()
        self._refresh_installed_mods()
        self.pack_status_lbl.setText(f"Installed '{prof['name']}' ({prof['version']} • {prof['loader']}).")

    def _on_pack_err(self, err: str, btn: QPushButton | None) -> None:
        if btn:
            btn.setEnabled(True)
            btn.setText("Install Pack")
        self.pack_status_lbl.setText(f"Error: {err}")
        QMessageBox.warning(self, "Modpack Error", err)

    def _refresh_installed_mods(self) -> None:
        self.installed_list.clear()
        mods_dir = self._mods_dir()
        if mods_dir.exists():
            for jar in sorted(mods_dir.glob("*.jar")):
                self.installed_list.addItem(jar.name)

    def _remove_selected_mod(self) -> None:
        item = self.installed_list.currentItem()
        if not item:
            return
        target = self._mods_dir() / item.text()
        if target.exists():
            target.unlink()
        self._refresh_installed_mods()
        self.status_lbl.setText(f"Removed {item.text()}")

    def _create_profile(self) -> None:
        name = self.new_prof_input.text().strip()
        if not name:
            return
        prof = {
            "name": name,
            "version": "1.21.4",
            "modded": True,
            "loader": "Fabric",
            "ram_mb": 4096,
        }
        self.data["profiles"] = [x for x in self.data["profiles"] if x["name"] != name]
        self.data["profiles"].append(prof)
        self.data["active_profile"] = name
        self.store.save(self.data)
        self._populate_profiles()
        self._load_active_profile()
        self.new_prof_input.clear()
        self._switch_page(0)

    def _copy_share_code(self) -> None:
        code = self.store.export_share_code(self._current_profile())
        self.share_out.setText(code)
        QApplication.clipboard().setText(code)
        self.status_lbl.setText("Share code copied.")

    def _import_share_code(self) -> None:
        raw = self.share_in.text().strip()
        if not raw:
            return
        try:
            prof = self.store.decode_share_code(raw)
            self.data["profiles"] = [x for x in self.data["profiles"] if x["name"] != prof["name"]]
            self.data["profiles"].append(prof)
            self.data["active_profile"] = prof["name"]
            self.store.save(self.data)
            self._populate_profiles()
            self._load_active_profile()
            self.share_in.clear()
            self._switch_page(0)
            self.status_lbl.setText(f"Imported '{prof['name']}'.")
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Code", str(exc))

    def _start_launch(self) -> None:
        self._persist_current_profile()
        p = self._current_profile()

        if not self.data.get("account", {}).get("signed_in"):
            reply = QMessageBox.question(
                self,
                "Offline Mode",
                "You are not signed in. Online servers will reject Offline Mode.\n\nLaunch anyway?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        self.play_btn.setEnabled(False)
        self._animate_progress(15)

        self._launch_worker = GameLaunchWorker(
            profile=p,
            account=self.data["account"],
            mc_dir=self.data["minecraft_dir"],
        )
        self._launch_worker.status_update.connect(self.status_lbl.setText)
        self._launch_worker.progress_update.connect(self._on_progress)
        self._launch_worker.account_refreshed.connect(self._on_account_refreshed)
        self._launch_worker.launched.connect(self._on_launch_done)
        self._launch_worker.failed.connect(self._on_launch_err)
        self._launch_worker.start()

    def _on_account_refreshed(self, acct: dict[str, Any]) -> None:
        self.data["account"] = acct
        self.store.save(self.data)
        self._refresh_account_ui()

    def _on_progress(self, cur: int, mx: int) -> None:
        self.progress_bar.setRange(0, max(1, mx))
        self._animate_progress(cur)

    def _on_launch_done(self, msg: str) -> None:
        self.play_btn.setEnabled(True)
        self.status_lbl.setText(msg)

    def _on_launch_err(self, err: str) -> None:
        self.play_btn.setEnabled(True)
        self._animate_progress(0)
        self.status_lbl.setText(f"Launch error: {err}")
        QMessageBox.critical(self, "Launch Failed", err)

    def _open_game_folder(self) -> None:
        path = Path(self.data["minecraft_dir"])
        path.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(path))

    def closeEvent(self, event: Any) -> None:
        workers = [
            self._login_worker,
            self._launch_worker,
            self._search_worker,
            self._pack_search_worker,
            self._icon_worker,
            self._pack_icon_worker,
            self._install_worker,
            self._pack_install_worker,
        ]
        for w in workers:
            if w is not None and w.isRunning():
                w.requestInterruption()
                w.quit()
                w.wait(1200)
        super().closeEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and event.position().y() <= 52:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)