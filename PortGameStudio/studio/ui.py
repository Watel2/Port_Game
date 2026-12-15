import json
import os
import subprocess
import threading
import time
import traceback
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal, QEvent, QSize
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame, QGraphicsDropShadowEffect,
    QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizeGrip,
    QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QSizePolicy,
)

from . import VERSION, core
from .profiles import BY_ID, PROFILES, Profile, download_filename
from .storage import Store


STYLE = """
QWidget { color: #202a3b; font-family: 'Segoe UI'; font-size: 14px; }
QFrame#Shell { background: #f8f9fc; border: 1px solid #dce1e9; border-radius: 16px; }
QFrame#Sidebar { background: #edf0f6; border-top-left-radius: 16px; border-bottom-left-radius: 16px; }
QFrame#Topbar { background: transparent; border-bottom: 1px solid #e6e9ef; }
QLabel#Muted { color: #6f7c91; font-size: 13px; }
QLabel#Tiny { color: #7f8da3; font-size: 11px; font-weight: 600; }
QLabel#PageTitle { color: #1b273a; font-size: 27px; font-weight: 700; }
QLabel#Section { color: #29364b; font-size: 15px; font-weight: 600; }
QLabel#Brand { color: #22324c; font-size: 19px; font-weight: 700; }
QLabel#Badge { background: #e8f5ed; color: #3d8259; border-radius: 8px; padding: 4px 9px; font-size: 11px; }
QFrame#Card { background: white; border: 1px solid #e6eaf1; border-radius: 15px; }
QFrame#Hero { border-radius: 18px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #243c67,stop:.6 #31578b,stop:1 #508d9c); }
QLabel#HeroTitle { color: white; font-size: 25px; font-weight: 700; }
QLabel#HeroText { color: #dae6f7; font-size: 13px; }
QLabel#HeroPill { color: #e6f3ff; background: #42638d; border-radius: 8px; padding: 4px 10px; font-size: 10px; font-weight: 600; }
QPushButton { background: white; border: 1px solid #dce2eb; border-radius: 8px; padding: 8px 13px; font-weight: 600; }
QPushButton:hover { background: #f1f5fb; border-color: #b7c9e4; }
QPushButton:pressed { background: #e5edf9; }
QPushButton:disabled { color: #a6afbd; background: #f1f3f7; border-color: #e5e9f0; }
QPushButton#Primary { color: white; background: #3878e9; border: 1px solid #3372de; }
QPushButton#Primary:hover { background: #2d6cda; }
QPushButton#Primary:disabled { background: #b7ccef; border-color: #b7ccef; color: #f3f6fd; }
QPushButton#HeroButton { color: #2e4f7d; background: white; border: none; padding: 9px 18px; }
QPushButton#Nav { text-align: left; border: none; background: transparent; color: #68758b; padding: 11px 15px; font-weight: 500; }
QPushButton#Nav:hover { background: #e4e9f2; }
QPushButton#Nav:checked { color: #2f6ad0; background: #dce7fa; font-weight: 600; }
QPushButton#Link { color: #3978d9; border: none; background: transparent; padding: 4px 0px; text-align: left; }
QPushButton#Traffic { border: none; border-radius: 6px; padding: 0px; min-width: 12px; max-width: 12px; min-height: 12px; max-height: 12px; }
QLineEdit, QComboBox { background: white; border: 1px solid #dce2ec; border-radius: 8px; padding: 8px 10px; selection-background-color: #d8e7ff; }
QLineEdit:focus, QComboBox:focus { border-color: #77a1ed; }
QComboBox::drop-down { border: none; width: 24px; }
QTableWidget { background: white; border: 1px solid #e4e8ef; border-radius: 10px; gridline-color: #edf0f5; selection-background-color: #e8f0ff; selection-color: #253a59; }
QTableWidget::item { padding: 5px 8px; }
QHeaderView::section { background: #f4f6fa; color: #7a879b; border: none; border-bottom: 1px solid #e3e8f0; padding: 9px; font-size: 11px; font-weight: 600; }
QTableCornerButton::section { background: #f4f6fa; border: none; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 7px; margin: 2px; }
QScrollBar::handle:vertical { background: #cbd3e0; border-radius: 3px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QProgressBar { background: #e6ebf3; border: none; border-radius: 3px; height: 6px; text-align: center; }
QProgressBar::chunk { background: #4d88ed; border-radius: 3px; }
QPlainTextEdit { background: white; border: 1px solid #e2e7ef; border-radius: 10px; padding: 10px; }
QPlainTextEdit#Console { background: #192437; color: #cbd7e8; border: none; font-family: 'Cascadia Code', 'Consolas'; font-size: 11px; }
QToolTip { background: #26364e; color: white; border: none; padding: 7px; }
"""


def label(text, name=None, wrap=False):
    item = QLabel(text)
    if name:
        item.setObjectName(name)
    item.setWordWrap(wrap)
    return item


def button(text, callback=None, primary=False):
    item = QPushButton(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        item.setObjectName("Primary")
    if callback:
        item.clicked.connect(callback)
    return item


def box(name="Card", margins=20):
    item = QFrame()
    item.setObjectName(name)
    layout = QVBoxLayout(item)
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.setSpacing(12)
    return item, layout


def hrow(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(10)
    for w in widgets:
        if w is None:
            layout.addStretch()
        elif isinstance(w, QWidget):
            layout.addWidget(w)
        else:
            layout.addLayout(w)
    return layout


def table(headers):
    item = QTableWidget(0, len(headers))
    item.setHorizontalHeaderLabels(headers)
    item.verticalHeader().hide()
    item.verticalHeader().setDefaultSectionSize(37)
    item.setShowGrid(False)
    item.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    item.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    item.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    item.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    item.horizontalHeader().setStretchLastSection(True)
    return item


def app_icon():
    pix = QPixmap(128, 128)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#3e78d8"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(3, 3, 122, 122, 29, 29)
    p.setPen(QPen(QColor("#ffffff"), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for y in (38, 57, 76):
        path = QPainterPath()
        path.moveTo(31, y + 4)
        path.lineTo(64, y + 21)
        path.lineTo(97, y + 4)
        p.drawPath(path)
    p.end()
    return QIcon(pix)


def nav_icon(index):
    pix = QPixmap(40, 40)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#637c9d"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if index == 0:
        for x in (6, 23):
            for y in (6, 23):
                painter.drawRoundedRect(x, y, 11, 11, 2, 2)
    elif index == 1:
        painter.drawRoundedRect(7, 5, 22, 26, 3, 3)
        painter.drawLine(13, 13, 23, 13)
        painter.drawLine(13, 20, 23, 20)
        painter.drawLine(15, 35, 34, 35)
        painter.drawLine(34, 35, 34, 12)
    elif index == 2:
        painter.drawLine(8, 30, 30, 8)
        painter.drawLine(16, 8, 30, 8)
        painter.drawLine(30, 8, 30, 22)
        painter.drawLine(8, 12, 8, 33)
        painter.drawLine(8, 33, 29, 33)
    elif index == 3:
        painter.drawRoundedRect(7, 5, 26, 30, 3, 3)
        for y in (13, 20, 27):
            painter.drawLine(13, y, 27, y)
    else:
        painter.drawEllipse(11, 11, 18, 18)
        painter.drawEllipse(17, 17, 6, 6)
        for x1, y1, x2, y2 in ((20, 5, 20, 10), (20, 30, 20, 35), (5, 20, 10, 20), (30, 20, 35, 20),
                                (9, 9, 12, 12), (28, 28, 31, 31), (9, 31, 12, 28), (28, 12, 31, 9)):
            painter.drawLine(x1, y1, x2, y2)
    painter.end()
    return QIcon(pix)


class Signals(QObject):
    log = Signal(str)
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(str, bool)


class Worker(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = Signals()
        self.cancel = threading.Event()

    def run(self):
        ctx = core.Context(self.signals.log.emit, self.signals.progress.emit, self.cancel)
        try:
            self.signals.finished.emit(self.fn(ctx))
        except Exception as error:
            self.signals.log.emit(core.redact(traceback.format_exc()))
            self.signals.failed.emit(core.redact(str(error)), isinstance(error, core.Cancelled))


class GameCard(QFrame):
    selected = Signal(str)

    def __init__(self, project, profile=None):
        super().__init__()
        self.setObjectName("Card")
        self.setMinimumHeight(185)
        self.project = project
        profile = profile or BY_ID.get(project["title_id"])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 19, 20, 17)
        layout.setSpacing(13)
        art = label(profile.initials if profile else "+")
        art.setFixedSize(57, 57)
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        color = profile.color if profile else "#929eb0"
        art.setStyleSheet(f"background: {color}; color:white; border-radius:14px; font-size:23px; font-weight:700;")
        info = QVBoxLayout()
        info.setSpacing(5)
        title = label(profile.short if profile else project["name"], "Section", True)
        title.setMinimumWidth(0)
        info.addWidget(title)
        info.addWidget(label(("Version " + profile.version + "  ·  iOS port") if profile else "ยังไม่มีโปรไฟล์ Build", "Muted"))
        top = QHBoxLayout()
        top.setSpacing(15)
        top.addWidget(art)
        top.addLayout(info, 1)
        layout.addLayout(top)
        badge = label("●  มีโปรไฟล์ Build" if profile else "○  ต้องเตรียมโปรไฟล์เพิ่ม")
        badge.setStyleSheet("color: #4d8765; font-size: 11px;" if profile else "color:#9b8053;font-size:11px;")
        layout.addWidget(badge)
        ident = label(project["title_id"] or "ตรวจ metadata เพื่อระบุ Title ID", "Tiny")
        open_button = button("เปิดโปรเจกต์  →", lambda: self.selected.emit(project["id"]))
        open_button.setObjectName("Link")
        layout.addLayout(hrow(ident, None, open_button))


class MainWindow(QMainWindow):
    def __init__(self, store=None, offline=False):
        super().__init__()
        self.store = store or Store()
        self.offline = offline
        self.pool = QThreadPool.globalInstance()
        self.worker = None
        self.busy_kind = ""
        self.current_job = None
        self.current_project = None
        self.current_records = []
        self.projects = []
        self.active_job_ids = []
        self.setWindowTitle("Port Game Studio")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        width = min(1680, area.width() - 40) if area else 1680
        height = min(1040, area.height() - 40) if area else 1040
        self.setMinimumSize(min(1100, width), min(760, height))
        self.resize(width, height)
        self.setStyleSheet(STYLE)
        self.discover_projects()
        self.create_window()
        self.refresh_library()
        self.refresh_jobs()
        default = next((p["id"] for p in self.projects if p["title_id"] == PROFILES[0].id), self.projects[0]["id"] if self.projects else None)
        previous = self.store.get("last_project", default)
        self.choose_project(previous if any(p["id"] == previous for p in self.projects) else default, navigate=False)
        self.timer = QTimer(self)
        self.timer.setInterval(25000)
        self.timer.timeout.connect(self.poll_active)
        self.timer.start()
        if not offline:
            QTimer.singleShot(1500, lambda: self.connect_github(silent=True))

    def discover_projects(self):
        root = self.store.root / "Game"
        if root.is_dir():
            by_folder = {p.folder.casefold(): p for p in PROFILES}
            for folder in sorted(root.iterdir()):
                if folder.is_dir() and not folder.name.startswith(".") and not folder.name.lower().endswith(("-work", "_work")):
                    profile = by_folder.get(folder.name.casefold())
                    self.store.add_project(profile.short if profile else folder.name, folder, profile.id if profile else "")
        self.projects = self.store.projects()

    def create_window(self):
        outer = QWidget()
        outer_layout = QVBoxLayout(outer)
        outer_layout.setContentsMargins(10, 10, 10, 10)
        shell = QFrame()
        shell.setObjectName("Shell")
        shadow = QGraphicsDropShadowEffect(shell)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(20, 34, 56, 40))
        shell.setGraphicsEffect(shadow)
        outer_layout.addWidget(shell)
        split = QHBoxLayout(shell)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(225)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(18, 17, 18, 18)
        sl.setSpacing(10)
        traffic = QHBoxLayout()
        traffic.setContentsMargins(5, 1, 0, 15)
        traffic.setSpacing(8)
        for color, fn, tip in (("#ff6059", self.close, "ปิด"), ("#ffbd2e", self.showMinimized, "ย่อ"),
                               ("#28c840", self.toggle_max, "ขยาย")):
            b = button("", fn)
            b.setObjectName("Traffic")
            b.setStyleSheet(f"background: {color};")
            b.setToolTip(tip)
            traffic.addWidget(b)
        traffic.addStretch()
        sl.addLayout(traffic)
        brand_icon = label("")
        brand_icon.setPixmap(app_icon().pixmap(40, 40))
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.addWidget(label("Port Game", "Brand"))
        brand.addWidget(label("S T U D I O", "Tiny"))
        sl.addLayout(hrow(brand_icon, brand, None))
        sl.addSpacing(24)
        sl.addWidget(label("  WORKSPACE", "Tiny"))
        self.nav = []
        for index, text in enumerate((" คลังเกม", " เตรียมเกม", " Build และดาวน์โหลด", " รายงานผล", " ตั้งค่า")):
            b = button(text, lambda checked=False, n=index: self.navigate(n))
            b.setObjectName("Nav")
            b.setIcon(nav_icon(index))
            b.setIconSize(QSize(18, 18))
            b.setCheckable(True)
            sl.addWidget(b)
            self.nav.append(b)
        sl.addStretch()
        info, il = box(margins=13)
        il.setSpacing(7)
        il.addWidget(label("NORMAL BUILD", "Tiny"))
        il.addWidget(label("IPA แยก RomFS / DLC", wrap=True))
        il.addWidget(label("เตรียมไฟล์ในเครื่อง\nBuild บน macOS Runner", "Muted", True))
        sl.addWidget(info)
        sl.addSpacing(6)
        self.side_github = label("○  ยังไม่ได้ตรวจ GitHub", "Muted", True)
        sl.addWidget(self.side_github)
        sl.addWidget(label("Port Game Studio  " + VERSION, "Tiny"))
        split.addWidget(side)
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        top = QFrame()
        top.setObjectName("Topbar")
        top.setFixedHeight(67)
        top.installEventFilter(self)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(30, 12, 28, 12)
        self.breadcrumb = label("WORKSPACE  /  LIBRARY", "Tiny")
        tl.addWidget(self.breadcrumb)
        tl.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("ค้นหาเกมในคลัง…")
        self.search.setFixedWidth(230)
        self.search.textChanged.connect(self.refresh_library)
        tl.addWidget(self.search)
        tl.addSpacing(7)
        tl.addWidget(button("+  เพิ่มเกม", self.import_game, True))
        ml.addWidget(top)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.library_page())
        self.pages.addWidget(self.prepare_page())
        self.pages.addWidget(self.build_page())
        self.pages.addWidget(self.reports_page())
        self.pages.addWidget(self.settings_page())
        ml.addWidget(self.pages, 1)
        footer = QFrame()
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(28, 11, 12, 12)
        self.status = label("พร้อมเริ่มงาน • ไฟล์เกมและกุญแจอยู่ในเครื่อง", "Muted")
        self.status.setMinimumWidth(0)
        fl.addWidget(self.status, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(135)
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        fl.addWidget(self.progress)
        self.cancel_button = button("ยกเลิกงาน", self.cancel_local)
        self.cancel_button.setVisible(False)
        fl.addWidget(self.cancel_button)
        fl.addWidget(QSizeGrip(self))
        ml.addWidget(footer)
        split.addWidget(main, 1)
        self.setCentralWidget(outer)
        self.navigate(0)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()
        elif event.type() == QEvent.Type.MouseButtonDblClick:
            self.toggle_max()
        return super().eventFilter(obj, event)

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        for n, b in enumerate(self.nav):
            b.setChecked(n == index)
        self.breadcrumb.setText("WORKSPACE  /  " + ("LIBRARY", "PREPARATION", "BUILDS", "REPORTS", "SETTINGS")[index])
        self.search.setVisible(index == 0)
        if index in (2, 3):
            self.refresh_jobs()

    def page_layout(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(30, 25, 30, 12)
        layout.setSpacing(18)
        return widget, layout

    def library_page(self):
        page, layout = self.page_layout()
        layout.addWidget(label("Game Library", "PageTitle"))
        layout.addWidget(label("พื้นที่ทำงานสำหรับเตรียมเกมและสร้าง iOS port รุ่นปกติ", "Muted"))
        hero, hl = box("Hero", 24)
        hero.setMinimumHeight(157)
        hl.setSpacing(9)
        pill = label("WINDOWS WORKSPACE   →   macOS BUILD", "HeroPill")
        pill.setFixedWidth(300)
        hl.addWidget(pill)
        hl.addWidget(label("เริ่มพอร์ตเกม จากไฟล์ที่คุณมี", "HeroTitle"))
        hl.addLayout(hrow(label("Base + Update + DLC  •  แยกข้อมูลออกจาก IPA", "HeroText"), None,
                         self.hero_button()))
        layout.addWidget(hero)
        stats = QHBoxLayout()
        self.stats_values = []
        for title, caption in (("เกมในคลัง", "โครงการในเครื่อง"), ("โปรไฟล์ Build", "Workflow รุ่นปกติ"), ("พื้นที่ทำงาน", "เก็บ Data และกุญแจในคอม")):
            tile, tl = box(margins=16)
            tl.setSpacing(5)
            tl.addWidget(label(title, "Muted"))
            value = label("—", "Section")
            value.setStyleSheet("font-size:22px;font-weight:700;")
            self.stats_values.append(value)
            tl.addWidget(value)
            tl.addWidget(label(caption, "Tiny"))
            stats.addWidget(tile)
        layout.addLayout(stats)
        layout.addLayout(hrow(label("โปรเจกต์ของคุณ", "Section"), None,
                             button("อ่านโฟลเดอร์ใหม่", self.rediscover)))
        self.library_scroll = QScrollArea()
        self.library_scroll.setWidgetResizable(True)
        self.library_container = QWidget()
        self.library_container.setObjectName("LibraryContainer")
        self.library_container.setStyleSheet("QWidget#LibraryContainer { background:transparent; }")
        self.library_grid = QGridLayout(self.library_container)
        self.library_grid.setContentsMargins(0, 0, 3, 5)
        self.library_grid.setHorizontalSpacing(16)
        self.library_grid.setVerticalSpacing(14)
        self.library_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.library_scroll.setWidget(self.library_container)
        layout.addWidget(self.library_scroll, 1)
        return page

    def hero_button(self):
        b = button("เตรียมเกม  →", lambda: self.navigate(1))
        b.setObjectName("HeroButton")
        return b

    def refresh_library(self, *_):
        if not hasattr(self, "library_grid"):
            return
        while self.library_grid.count():
            item = self.library_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        query = self.search.text().casefold() if hasattr(self, "search") else ""
        visible = [p for p in self.projects if query in (p["name"] + p["title_id"]).casefold()]
        for i, project in enumerate(visible):
            card = GameCard(project, self.project_profile(project))
            card.selected.connect(self.choose_project)
            self.library_grid.addWidget(card, i // 2, i % 2)
        self.library_grid.setColumnStretch(0, 1)
        self.library_grid.setColumnStretch(1, 1)
        if not visible:
            self.library_grid.addWidget(label("ยังไม่พบเกม • กดเพิ่มเกมเพื่อเลือกโฟลเดอร์", "Muted"), 0, 0)
        self.stats_values[0].setText(f"{len(self.projects):02d}")
        self.stats_values[1].setText(f"{sum(self.project_profile(p) is not None for p in self.projects):02d}")
        self.stats_values[2].setText(self.store.root.name)
        self.stats_values[2].setToolTip(str(self.store.root))

    def rediscover(self):
        self.discover_projects()
        self.refresh_library()
        self.update_project_combo()
        self.status.setText("อ่านรายชื่อโฟลเดอร์ Game แล้ว")

    def import_game(self):
        folder = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์เกม", str(self.store.root / "Game"))
        if not folder:
            return
        existing = next((p for p in PROFILES if p.folder.casefold() == Path(folder).name.casefold()), None)
        ident = self.store.add_project(existing.short if existing else Path(folder).name, folder, existing.id if existing else "")
        self.projects = self.store.projects()
        self.refresh_library()
        self.update_project_combo()
        self.choose_project(ident)

    def prepare_page(self):
        page, layout = self.page_layout()
        layout.addWidget(label("Prepare Game", "PageTitle"))
        layout.addWidget(label("รองรับ NSP / XCI • ตรวจข้อมูลภายในไฟล์ แล้วเตรียม RomFS และ DLC แยก", "Muted"))
        card, cl = box(margins=18)
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(280)
        self.project_combo.currentIndexChanged.connect(self.combo_selected)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Title ID • 16 ตัวอักษร")
        self.title_edit.setMaximumWidth(220)
        self.title_edit.editingFinished.connect(self.save_title)
        cl.addLayout(hrow(self.project_combo, self.title_edit, button("เปิดโฟลเดอร์", self.open_game_folder), None))
        self.project_path = label("", "Muted", True)
        cl.addWidget(self.project_path)
        self.profile_note = label("", "Muted", True)
        cl.addWidget(self.profile_note)
        layout.addWidget(card)
        self.files = table(["ใช้", "ประเภท", "Title ID / package", "ขนาด", "ชื่อไฟล์"])
        self.files.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.files, 1)
        self.inventory_summary = label("กดสแกนไฟล์เพื่ออ่านรายการแพ็กเกจ • ยังไม่ได้ตรวจ metadata", "Muted", True)
        layout.addWidget(self.inventory_summary)
        self.base_combo = QComboBox()
        self.base_combo.setMinimumWidth(230)
        self.update_combo = QComboBox()
        self.update_combo.setMinimumWidth(230)
        for combo in (self.base_combo, self.update_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(18)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addLayout(hrow(label("Base", "Tiny"), self.base_combo, label("Update", "Tiny"), self.update_combo))
        self.scan_btn = button("1. สแกนไฟล์", self.scan_current)
        self.inspect_btn = button("2. ตรวจ metadata", self.inspect_current)
        self.verify_nsp_btn = button("ตรวจความสมบูรณ์ NSP", self.verify_nsp_current)
        self.prepare_btn = button("3. เตรียม RomFS / DLC", self.prepare_current, True)
        layout.addLayout(hrow(self.scan_btn, self.inspect_btn, self.verify_nsp_btn, None, self.prepare_btn))
        build_card, bl = box(margins=16)
        self.build_description = label("เลือกเกมเพื่อดูโปรไฟล์ Build", "Muted", True)
        self.backend_combo = QComboBox()
        self.backend_combo.addItem("GitHub Actions", "github")
        self.backend_combo.addItem("Build IPA macOS WSM (Experimental)", "wsm")
        self.backend_combo.addItem("NX2Apple — Windows Local Build (ทดลอง)", "nx2apple")
        self.backend_combo.setCurrentIndex(max(0, self.backend_combo.findData(self.store.get("build_backend", "github"))))
        self.backend_combo.currentIndexChanged.connect(self.backend_changed)
        self.wsm_check_button = button("ตรวจ WSM ก่อนส่งไฟล์", self.check_wsm_current)
        bl.addLayout(hrow(self.backend_combo, self.wsm_check_button))
        self.nx_tools = button("ตรวจ NX2Apple / พื้นที่ SSD", self.check_nx_current)
        self.nx_setup = button("เตรียมเครื่องมือ NX2Apple", lambda: self.check_nx_current(action='setup'))
        self.nx_metal = button("เลือก Metal / นำเข้า ZIP", self.import_nx_metal)
        self.nx_download = button("ดาวน์โหลด Metal จาก Apple", lambda: QDesktopServices.openUrl(QUrl('https://developer.apple.com/download/all/?q=metal%20developer%20tools')))
        bl.addLayout(hrow(self.nx_tools, self.nx_setup, self.nx_metal, self.nx_download))
        self.nx_updates = button('ตรวจอัปเดต GitHub', self.check_nx_updates)
        self.nx_apply_update = button('อัปเดต NX2Apple จาก main', lambda: self.check_nx_updates(apply=True))
        self.nx_version = label('', 'Tiny', True)
        bl.addLayout(hrow(self.nx_updates, self.nx_apply_update, self.nx_version))
        self.native_updates = button('ตรวจอัปเดต nxnative', self.check_native_updates)
        self.native_apply_update = button('อัปเดตซอร์ส nxnative main', lambda: self.check_native_updates(apply=True))
        self.native_version = label('ซอร์ส nxnative แยกสำหรับเตรียมอัปเกรดเอนจิน', 'Tiny', True)
        previous_native = self.store.get('native_updates')
        if previous_native:
            from .nx2apple import describe_native_update
            self.native_version.setText(describe_native_update(previous_native))
        self.native_apply_update.setToolTip('ดึงซอร์สหลักไว้ใน Tools/NxNative/source พร้อมสำรองรุ่น การกำหนดเอนจิน Build ของแต่ละระบบคงเดิม')
        bl.addLayout(hrow(self.native_updates, self.native_apply_update, self.native_version))
        self.wsm_check_button.setVisible(self.backend_combo.currentData() == 'wsm')
        for widget in (self.nx_tools, self.nx_setup, self.nx_metal, self.nx_download, self.nx_updates, self.nx_apply_update, self.nx_version):
            widget.setVisible(self.backend_combo.currentData() == 'nx2apple')
        bl.addWidget(self.build_description)
        self.build_btn = button("Build IPA รุ่นปกติ", self.build_current, True)
        self.backend_hint = label("ปุ่ม 3 จัดและส่งอินพุตให้เอง • แยก Data / DLC", "Tiny")
        bl.addLayout(hrow(self.backend_hint, None, self.build_btn))
        layout.addWidget(build_card)
        self.update_project_combo()
        return page

    def update_project_combo(self):
        if not hasattr(self, "project_combo"):
            return
        self.project_combo.blockSignals(True)
        selected = self.current_project["id"] if self.current_project else None
        self.project_combo.clear()
        for project in self.projects:
            self.project_combo.addItem(project["name"], project["id"])
        index = self.project_combo.findData(selected)
        if index >= 0:
            self.project_combo.setCurrentIndex(index)
        self.project_combo.blockSignals(False)

    def combo_selected(self, index):
        if index >= 0:
            self.choose_project(self.project_combo.itemData(index), navigate=False)

    def project_profile(self, project=None):
        project = project or self.current_project
        if not project:
            return None
        data = self.store.get('prepared:' + project['id'], {}).get('dynamic_profile')
        if data and data.get('id') == project['title_id']:
            return Profile(**data)
        return BY_ID.get(project['title_id'])

    def choose_project(self, ident, navigate=True):
        project = next((p for p in self.projects if p["id"] == ident), None)
        if not project:
            return
        self.current_project = project
        self.store.set("last_project", project["id"])
        self.current_records = self.store.get("inventory:" + ident, [])
        self.project_combo.blockSignals(True)
        self.project_combo.setCurrentIndex(self.project_combo.findData(ident))
        self.project_combo.blockSignals(False)
        self.title_edit.setText(project["title_id"])
        self.project_path.setText(project["folder"])
        profile = self.project_profile(project)
        self.profile_note.setText(profile.note or "ตรวจข้อมูลจากแพ็กเกจก่อนเตรียมไฟล์ • งานเตรียม Data ไม่เปลี่ยนอินพุตบน GitHub" if profile else
                                  "กด 3. เตรียม RomFS / DLC • โปรแกรมจะสร้างอินพุตและตั้งค่า Build ให้เกมนี้อัตโนมัติ")
        self.build_btn.setEnabled(profile is not None or (self.backend_combo.currentData() in {"wsm", "nx2apple"} and bool(self.store.get("prepared:" + ident, {}).get("complete"))))
        self.prepare_btn.setEnabled(not (profile and profile.multi_program))
        self.build_description.setText(f"{profile.short} {profile.version} • v{profile.package} • {profile.workflow}\n"
                                       "อินพุตพร้อมบนพื้นที่ส่วนตัว • กด Build เพื่อวิเคราะห์และคอมไพล์บน macOS" if profile else
                                       "เตรียม Data → จัดชุดและอัปโหลดอินพุตส่วนตัว → ตั้งค่า Build อัตโนมัติ ด้วยปุ่ม 3")
        if self.backend_combo.currentData() == 'wsm':
            self.build_description.setText("WSM: ส่งผ่าน SSH → Build Xcode 26.6 → ดึง IPA + Data/DLC → ตรวจ SHA256 ก่อนล้างงาน\nExperimental: ต้องทดสอบบนอุปกรณ์จริง • ไม่อัปโหลดเกมขึ้น GitHub")
        is_nx = self.backend_combo.currentData() == 'nx2apple'
        self.wsm_check_button.setVisible(self.backend_combo.currentData() == 'wsm')
        for widget in (self.nx_tools, self.nx_setup, self.nx_metal, self.nx_download, self.nx_updates, self.nx_apply_update, self.nx_version):
            widget.setVisible(is_nx)
        if is_nx:
            self.backend_hint.setText('ปุ่ม 3 เตรียมในเครื่อง • ตรวจเครื่องมือและพื้นที่ → Build ใน Windows')
            self.build_description.setText('NX2Apple: Build ใน Windows → ตรวจ IPA + RomFS/DLC → ล้างเฉพาะงานที่ส่งออกครบ\nทดลองด้วย Bundle ID แยก • ต้องตรวจเครื่องมือและพื้นที่ก่อน Build • ไม่เพิ่ม Mod/สูตร')
            checked = self.store.get('nx2apple_check:' + ident)
            if checked:
                from .nx2apple import describe
                self.build_description.setText(describe(checked))
                if not checked['ready']:
                    self.build_btn.setEnabled(False)
        else:
            self.backend_hint.setText('ปุ่ม 3 เตรียมอินพุตในเครื่อง • แยก Data / DLC' if self.backend_combo.currentData() == 'wsm' else
                                      'ปุ่ม 3 จัดและส่งอินพุตให้เอง • แยก Data / DLC')
        if self.backend_combo.currentData() == 'wsm':
            from .wsm import unsupported_reason
            reason = unsupported_reason(self.store.get('prepared:' + ident, {}))
            if reason:
                self.build_description.setText(reason)
                self.build_btn.setEnabled(False)
            elif self.store.get('prepared:'+ident,{}).get('wsm_preflight'):
                from .wsm_check import describe
                self.build_description.setText(describe(self.store.get('prepared:'+ident)['wsm_preflight']))
        self.render_files()
        if navigate:
            self.navigate(1)

    def save_title(self):
        if not self.current_project:
            return
        if self.worker:
            self.title_edit.setText(self.current_project["title_id"])
            self.status.setText("รองานในเครื่องจบก่อนเปลี่ยน Title ID")
            return
        title = self.title_edit.text().strip().upper()
        if title and not __import__("re").fullmatch(r"01[0-9A-F]{14}", title):
            self.status.setText("Title ID ต้องเป็นรหัส 16 ตัวอักษร เริ่มด้วย 01")
            return
        if title != self.current_project["title_id"]:
            self.store.set_title(self.current_project["id"], title)
            self.store.set("inventory:" + self.current_project["id"], [])
            self.projects = self.store.projects()
            self.choose_project(self.current_project["id"], navigate=False)
            self.refresh_library()

    def render_files(self):
        self.files.blockSignals(True)
        self.files.setRowCount(len(self.current_records))
        previous_base = self.base_combo.currentText()
        self.base_combo.clear()
        self.update_combo.clear()
        self.update_combo.addItem("ไม่ใช้ Update", None)
        bases, updates = [], []
        for i, row in enumerate(self.current_records):
            check = QTableWidgetItem("")
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | (Qt.ItemFlag.ItemIsUserCheckable if row["kind"] == "DLC" else Qt.ItemFlag.NoItemFlags))
            check.setCheckState(Qt.CheckState.Checked if row["kind"] == "DLC" else Qt.CheckState.Unchecked)
            self.files.setItem(i, 0, check)
            container = row.get("container") or Path(row["path"]).suffix[1:].upper()
            state = row["kind"] + " · " + container + ("  ✓" if row.get("verified") else "")
            for col, value in enumerate((state, (row["title_id"] or "ไม่พบในชื่อไฟล์") + (f" / v{row['package']}" if row['package'] is not None else ""), core.size_text(row["size"]), row["name"]), 1):
                item = QTableWidgetItem(value)
                item.setToolTip(row["path"])
                self.files.setItem(i, col, item)
            if row["kind"] == "Base":
                bases.append((row, i))
            elif row["kind"] == "Update":
                updates.append((row, i))
        if len(bases) > 1:
            self.base_combo.addItem("เลือก Base ที่ต้องการใช้ (พบหลายไฟล์)", None)
        for row, i in bases:
            self.base_combo.addItem(row["name"], i)
        previous_index = self.base_combo.findText(previous_base)
        if previous_index >= 0:
            self.base_combo.setCurrentIndex(previous_index)
        for row, i in sorted(updates, key=lambda x: x[0]["package"] or 0):
            self.update_combo.addItem(row["name"], i)
        if updates:
            self.update_combo.setCurrentIndex(self.update_combo.count() - 1)
        self.files.blockSignals(False)
        counts = {kind: sum(r["kind"] == kind for r in self.current_records) for kind in ("Base", "Update", "DLC", "Other", "Unknown")}
        checked = sum(bool(r.get("verified")) for r in self.current_records)
        self.inventory_summary.setText(f"Base {counts['Base']}  ·  Update {counts['Update']}  ·  DLC {counts['DLC']}  ·  อื่น/ยังไม่ระบุ {counts['Other'] + counts['Unknown']}"
                                       f"  |  ตรวจ metadata แล้ว {checked}/{len(self.current_records)} รายการ"
                                       f" จาก {len({r['path'] for r in self.current_records})} ไฟล์")

    def keys_path(self):
        return self.store.get("keys", str(self.store.root / "ProdKeys.-v22.5.0/prod.keys"))

    def save_inventory(self, project_id, rows):
        self.store.set("inventory:" + project_id, rows)
        project = next((p for p in self.projects if p["id"] == project_id), None)
        if project and not project["title_id"]:
            inferred = {r["title_id"] for r in rows if r["kind"] == "Base" and r["title_id"]}
            if len(inferred) == 1:
                self.store.set_title(project_id, inferred.pop())
                self.projects = self.store.projects()
                self.refresh_library()
                if self.current_project and self.current_project["id"] == project_id:
                    self.choose_project(project_id, navigate=False)
        if self.current_project and self.current_project["id"] == project_id:
            self.current_records = rows
            self.render_files()

    def scan_current(self):
        if not self.current_project:
            return self.status.setText("กรุณาเพิ่มเกมก่อน")
        p = dict(self.current_project)
        self.start("สแกนไฟล์", lambda ctx: core.scan_packages(p["folder"], p["title_id"], ctx),
                   lambda rows: self.save_inventory(p["id"], rows), project=p)

    def inspect_current(self):
        if not self.current_records:
            return self.status.setText("กรุณาสแกนไฟล์ก่อน")
        p = dict(self.current_project)
        records, root, keys = list(self.current_records), self.store.root, self.keys_path()
        self.start("ตรวจ metadata", lambda ctx: core.inspect_packages(root, keys, records, p["title_id"], ctx),
                   lambda rows: self.save_inventory(p["id"], rows), project=p)

    def verify_nsp_current(self):
        if not self.current_project or not self.current_records:
            return self.status.setText("กรุณาสแกนไฟล์ก่อน")
        row_idx = self.files.currentRow()
        if 0 <= row_idx < len(self.current_records):
            selected = [self.current_records[row_idx]]
        else:
            selected = list(self.current_records)
        seen = set()
        nsp_rows = []
        for row in selected:
            path = row["path"]
            if path in seen:
                continue
            seen.add(path)
            if Path(path).suffix.lower() == ".nsp":
                nsp_rows.append(row)
        if not nsp_rows:
            return self.status.setText("ตรวจความสมบูรณ์ SHA-256 รองรับเฉพาะไฟล์ .nsp แบบไม่บีบอัด (PFS0)")
        p = dict(self.current_project)
        targets = [r["path"] for r in nsp_rows]

        def run_checks(ctx):
            from . import integrity
            results = []
            for path in targets:
                res = integrity.check_nsp(path, ctx, path_adapter=core.io_path)
                results.append(res)
                ctx.log(f"{Path(path).name}: {'ผ่าน' if res['all_content_ids_match'] else 'พบแฮชไม่ตรง'} ({len(res['nca'])} NCA)")
            return dict(
                checked=len(results),
                matched=sum(1 for r in results if r["all_content_ids_match"]),
                all_content_ids_match=all(r["all_content_ids_match"] for r in results),
                files=results,
            )

        def done(result):
            if result["all_content_ids_match"]:
                self.status.setText(f"ตรวจ NSP ผ่านครบ {result['checked']} ไฟล์ (NCA SHA-256 ตรง content ID)")
            else:
                mismatched = result["checked"] - result["matched"]
                self.status.setText(f"พบ NCA แฮชไม่ตรง content ID ใน {mismatched}/{result['checked']} ไฟล์ • ดูรายละเอียดในหน้ารายงานผล")

        self.start("ตรวจความสมบูรณ์ NSP", run_checks, done, project=p)

    def prepare_current(self):
        if not self.current_project or not self.current_records or self.base_combo.currentData() is None:
            return self.status.setText("กรุณาสแกน ตรวจ metadata และเลือก Base ก่อน")
        p = dict(self.current_project)
        base = dict(self.current_records[self.base_combo.currentData()])
        idx = self.update_combo.currentData()
        update = dict(self.current_records[idx]) if idx is not None else None
        dlcs = [dict(r) for i, r in enumerate(self.current_records) if r["kind"] == "DLC" and self.files.item(i, 0).checkState() == Qt.CheckState.Checked]
        root, keys = self.store.root, self.keys_path()
        repo, storage = self.repo_values()
        from .build_inputs import prepare_automatic

        def prepared(report):
            self.store.set("prepared:" + p["id"], report)
            if self.current_project and self.current_project['id'] == p['id']:
                self.choose_project(p['id'], navigate=False)
            self.refresh_library()
            if report.get('wsm_preflight'):
                from .wsm_check import describe
                self.status.setText(describe(report['wsm_preflight']))
            else:
                self.status.setText('Data และอินพุตพร้อมแล้ว • กด Build IPA ได้')

        if self.backend_combo.currentData() == 'wsm':
            from .wsm import prepare
            return self.start("เตรียม RomFS / DLC", lambda ctx: prepare(root, keys, p['title_id'], base, update, dlcs, ctx), prepared, project=p)
        if self.backend_combo.currentData() == 'nx2apple':
            from .nx2apple import prepare
            return self.start("เตรียม RomFS / DLC", lambda ctx: prepare(root, keys, p['title_id'], base, update, dlcs, ctx), prepared, project=p)
        self.start("เตรียม RomFS / DLC", lambda ctx: prepare_automatic(root, keys, p["title_id"], base, update, dlcs,
                   repo, storage, p['name'], ctx), prepared, project=p)

    def check_wsm_current(self):
        if not self.current_project:
            return self.error("เลือกเกมก่อน")
        p=dict(self.current_project)
        report=self.store.get('prepared:'+p['id'])
        if not report or not report.get('complete'):
            return self.error("เตรียม RomFS / DLC ในเครื่องก่อน ตัวตรวจต้องอ่าน executable และ archive จริง")
        from .wsm_check import analyze,describe
        def done(result):
            self.store.set('prepared:'+p['id'],dict(report,wsm_preflight=result))
            if self.current_project and self.current_project['id']==p['id']:
                self.choose_project(p['id'],navigate=False)
            self.status.setText(describe(result))
        self.start("ตรวจ WSM ก่อนส่งไฟล์",lambda ctx: analyze(self.store.root,report,ctx,force=True),done,project=p)

    def backend_changed(self):
        self.store.set("build_backend", self.backend_combo.currentData())
        self.wsm_check_button.setVisible(self.backend_combo.currentData() == 'wsm')
        for widget in (self.nx_tools, self.nx_setup, self.nx_metal, self.nx_download, self.nx_updates, self.nx_apply_update, self.nx_version):
            widget.setVisible(self.backend_combo.currentData() == 'nx2apple')
        if self.current_project:
            self.choose_project(self.current_project['id'], navigate=False)

    def check_nx_current(self, action='check', request=None):
        if self.worker:
            return self.status.setText('รองานในเครื่องจบก่อน')
        p = dict(self.current_project) if self.current_project else None
        prepared = self.store.get('prepared:' + p['id']) if p else None
        from .nx2apple import check, describe
        def done(result):
            if p:
                self.store.set('nx2apple_check:' + p['id'], result)
                if self.current_project and self.current_project['id'] == p['id']:
                    self.choose_project(p['id'], navigate=False)
            self.status.setText(describe(result))
        self.start('ตรวจ NX2Apple / SSD', lambda ctx: check(self.store.root, prepared, ctx, action, request),
                   done, project=p)

    def import_nx_metal(self):
        path, _ = QFileDialog.getOpenFileName(self, 'เลือก bin/metal.exe ที่ติดตั้งแล้ว หรือ Metal ZIP จาก Apple',
                                             str(self.store.root), 'Metal tools (metal.exe *.zip)')
        if path:
            self.check_nx_current('import-metal', {'file': path})

    def check_nx_updates(self, apply=False):
        if self.worker:
            return self.status.setText('รองานในเครื่องจบก่อนอัปเดต')
        from .nx2apple import update, describe_update
        def done(result):
            text = describe_update(result)
            self.nx_version.setText(text)
            self.status.setText(text)
            if apply and self.current_project:
                # An engine change invalidates the previous toolchain result.
                self.store.set('nx2apple_check:' + self.current_project['id'], None)
            self.store.set('nx2apple_updates', result)
        self.start('อัปเดต NX2Apple' if apply else 'ตรวจอัปเดต NX2Apple',
                   lambda ctx: update(self.store.root, ctx, apply=apply), done)

    def check_native_updates(self, apply=False):
        if self.worker:
            return self.status.setText('รองานในเครื่องจบก่อนอัปเดต')
        from .nx2apple import update_native, describe_native_update
        def done(result):
            text = describe_native_update(result)
            self.native_version.setText(text)
            self.status.setText(text + ' • เอนจินของแต่ละระบบยังใช้รุ่นที่กำหนดไว้')
            self.store.set('native_updates', result)
        self.start('อัปเดตซอร์ส nxnative' if apply else 'ตรวจอัปเดต nxnative',
                   lambda ctx: update_native(self.store.root, ctx, apply=apply), done)

    def build_current(self):
        if not self.current_project:
            return
        p = dict(self.current_project)
        if self.backend_combo.currentData() == 'nx2apple':
            prepared = self.store.get('prepared:' + p['id'])
            if not prepared or not prepared.get('complete'):
                return self.error('กด 3. เตรียม RomFS / DLC ก่อน Build NX2Apple')
            from .nx2apple import build
            self.navigate(2)
            return self.start('Build NX2Apple', lambda ctx: build(self.store.root, prepared, p['name'], ctx),
                              lambda result: self.status.setText('NX2Apple: IPA + Data/DLC อยู่ที่ ' + result['output']),
                              project=p, payload={'backend': 'nx2apple', 'prepared_data': prepared})
        if self.backend_combo.currentData() == 'wsm':
            prepared = self.store.get("prepared:" + p['id'])
            if not prepared or not prepared.get('complete'):
                return self.error("กด 3. เตรียม RomFS / DLC สำหรับ WSM ก่อน")
            from .wsm import build
            self.navigate(2)
            return self.start("Build WSM", lambda ctx: build(self.store.root, prepared, p['name'], ctx),
                              lambda result: self.status.setText("WSM: IPA + Data/DLC พร้อมที่ " + result["output"]),
                              project=p, payload={'backend': 'wsm', 'prepared_data': prepared})
        profile = self.project_profile(p)
        if not profile:
            return
        prepared = self.store.get("prepared:" + p["id"])
        if prepared and ((prepared.get("package") != profile.package) or
                         (profile.build_id and prepared.get("build_id") != profile.build_id)):
            return self.error("Data ที่เตรียมไว้ไม่ตรงกับอินพุต Build ของโปรไฟล์นี้ ต้องเตรียมโปรไฟล์ Build สำหรับรุ่นนั้นก่อน")
        repo, storage = self.repo_values()
        active = next((j for j in self.store.jobs()
                       if j['project'] == p['id'] and j['kind'] == 'สั่ง Build'
                       and j['state'] in {'remote', 'needs_run_id'}
                       and j['payload'].get('repo') == repo
                       and j['payload'].get('profile_data') == asdict(profile)), None)
        if active:
            self.navigate(2)
            self.refresh_jobs()
            for index, job in enumerate(self.build_jobs):
                if job['id'] == active['id']:
                    self.build_table.selectRow(index)
                    break
            self.status.setText('มีงาน Build ชุดนี้แล้ว • ติดตามหรืออัปเดตสถานะงานเดิมก่อน')
            return
        records = list(self.current_records) if any(r.get("verified") for r in self.current_records) else None
        self.navigate(2)
        self.start("สั่ง Build", lambda ctx: core.dispatch(repo, storage, profile, ctx, records),
                   lambda result: self.status.setText("ส่ง Build แล้ว • ติดตามงานเดิมได้จากตาราง"), project=p,
                   payload={"profile": profile.id, "profile_data": asdict(profile), "prepared_data": prepared, "repo": repo, "storage": storage, "url": f"https://github.com/{repo}/actions/workflows/{profile.workflow}"})

    def finish_wsm(self):
        if not self.current_project:
            return self.error("เลือกเกมในหน้าเตรียมเกมก่อน")
        from .wsm import finish_latest
        p = dict(self.current_project)
        self.start("ดึงผล WSM", lambda ctx: finish_latest(self.store.root, p["title_id"], ctx),
                   lambda result: self.status.setText("WSM: " + result['output']), project=p, payload={'backend': 'wsm'})

    def open_build_output(self):
        job = self.selected_build()
        if job and job['payload'].get('output'):
            self.open_path(job['payload']['output'])
        else:
            self.status.setText("เลือกงานที่ส่งออกสำเร็จก่อน")

    def build_page(self):
        page, layout = self.page_layout()
        layout.addWidget(label("Build & Download", "PageTitle"))
        layout.addWidget(label("เลือก WSM / GitHub ในหน้าเตรียมเกม • WSM ดึง IPA + Data/DLC กลับอัตโนมัติ", "Muted"))
        hint, hl = box(margins=16)
        hl.addLayout(hrow(label("●  WSM / GitHub Actions", "Section"), None, button("ตรวจการเชื่อมต่อ", self.connect_github)))
        hl.addWidget(label("สถานะด้านล่างอิงข้อมูลจริงจาก GitHub • ไม่แสดงเปอร์เซ็นต์คอมไพล์ที่ยังดึงข้อมูลไม่ได้", "Muted", True))
        hl.addLayout(hrow(button("ดึงผล WSM ล่าสุดของเกมที่เลือก / ลองส่งซ้ำ", self.finish_wsm),
                           button("เปิดโฟลเดอร์ IPA + Data/DLC", self.open_build_output), None))
        hl.addWidget(label("WSM: เก็บไฟล์เมื่อ Build ล้มเหลวหรือส่งไม่ครบ • ดึงผลซ้ำได้เมื่อ Build เสร็จแล้ว", "Tiny", True))
        layout.addWidget(hint)
        self.build_table = table(["เวลา", "เกม / งาน", "สถานะ", "Run ID"])
        self.build_table.itemSelectionChanged.connect(self.select_build_job)
        layout.addWidget(self.build_table, 1)
        self.run_detail = label("เลือกงานเพื่อดูรายละเอียด", "Muted", True)
        layout.addWidget(self.run_detail)
        layout.addLayout(hrow(button("อัปเดตสถานะ", self.refresh_selected_run), button("เชื่อม Run ID", self.attach_run),
                             button("เปิด GitHub", self.open_run), button("เลือกที่เก็บ…", lambda: self.download_selected(choose_folder=True)),
                             None, button("ดาวน์โหลด IPA", self.download_selected, True)))
        self.console = QPlainTextEdit()
        self.console.setObjectName("Console")
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(5000)
        self.console.setMinimumHeight(135)
        self.console.setMaximumHeight(210)
        self.console.setPlaceholderText("บันทึกการทำงานจะแสดงที่นี่")
        layout.addWidget(self.console)
        return page

    def reports_page(self):
        page, layout = self.page_layout()
        layout.addWidget(label("Activity & Reports", "PageTitle"))
        layout.addWidget(label("ประวัติการเตรียมไฟล์ การ Build และผลตรวจ IPA • แยกจากผลทดสอบบนอุปกรณ์จริง", "Muted"))
        self.report_table = table(["เวลา", "งาน", "เกม", "ผล"])
        self.report_table.itemSelectionChanged.connect(self.select_report)
        layout.addWidget(self.report_table, 1)
        self.report_text = QPlainTextEdit()
        self.report_text.setReadOnly(True)
        self.report_text.setMaximumHeight(235)
        layout.addWidget(self.report_text)
        layout.addLayout(hrow(button("เปิดโฟลเดอร์ผลลัพธ์", self.open_report_output), button("เปิด Log", self.open_report_log),
                             None, button("ส่งออกรายงาน JSON", self.export_report)))
        return page

    def settings_page(self):
        page, layout = self.page_layout()
        layout.addWidget(label("Settings", "PageTitle"))
        layout.addWidget(label("เชื่อมกับพื้นที่ทำงานและ GitHub ที่เตรียม Workflow ไว้แล้ว", "Muted"))
        card, cl = box(margins=22)
        self.root_edit = QLineEdit(str(self.store.root))
        self.keys_edit = QLineEdit(self.keys_path())
        self.repo_edit = QLineEdit(self.store.get("repo", "Watel2/Port_Game"))
        self.storage_edit = QLineEdit(self.store.get("storage", "Watel2/Port_Game-build-private"))
        for title, field, chooser in (("WORKSPACE", self.root_edit, self.choose_root), ("PROD.KEYS • LOCAL ONLY", self.keys_edit, self.choose_keys),
                                       ("BUILD REPOSITORY", self.repo_edit, None), ("PRIVATE BUILD STORAGE", self.storage_edit, None)):
            cl.addWidget(label(title, "Tiny"))
            row = hrow(field)
            if chooser:
                row.addWidget(button("เลือก…", chooser))
            cl.addLayout(row)
        cl.addWidget(label("โปรแกรมเก็บเฉพาะพาธของกุญแจ ไม่อ่านค่าออกมาแสดง และไม่อัปโหลดกุญแจ\n"
                           "ปุ่มเตรียมข้อมูลจะจัดอินพุตและตั้งค่า Workflow กลางให้อัตโนมัติใน Private Repository", "Muted", True))
        cl.addLayout(hrow(button("บันทึกการตั้งค่า", self.save_settings, True), None))
        layout.addWidget(card)
        github, gl = box(margins=20)
        gl.addWidget(label("GitHub connection", "Section"))
        self.github_label = label("ยังไม่ได้ตรวจการเชื่อมต่อ", "Muted", True)
        gl.addWidget(self.github_label)
        gl.addLayout(hrow(button("เข้าสู่ระบบ GitHub…", self.login_github), button("ตรวจการเชื่อมต่อ", self.connect_github), None))
        gl.addWidget(label("ใช้บัญชีที่ล็อกอินผ่าน GitHub CLI • การเข้าสู่ระบบจะเปิดหน้าต่างคำสั่งและเบราว์เซอร์", "Tiny", True))
        layout.addWidget(github)
        storage_card, st_l = box(margins=20)
        st_l.addWidget(label("Storage & Cache", "Section"))
        self.last_storage_report = None
        self.storage_summary = label("กดสแกนพื้นที่เพื่อตรวจ build เก่าและไฟล์ชั่วคราว (ไม่แตะไฟล์เกมและ prod.keys)", "Muted", True)
        st_l.addWidget(self.storage_summary)
        self.scan_storage_btn = button("สแกนพื้นที่ดิสก์", self.scan_storage_current)
        self.clean_storage_btn = button("ล้าง build เก่าและไฟล์ชั่วคราว…", self.clean_storage_current)
        st_l.addLayout(hrow(self.scan_storage_btn, self.clean_storage_btn, None))
        layout.addWidget(storage_card)
        self.tool_status = label("", "Muted", True)
        layout.addWidget(self.tool_status)
        layout.addStretch()
        self.refresh_tools()
        return page

    def repo_values(self):
        return self.store.get("repo", "Watel2/Port_Game"), self.store.get("storage", "Watel2/Port_Game-build-private")

    def refresh_tools(self):
        try:
            gh = core.gh_path()
        except RuntimeError:
            gh = "ยังไม่พบ GitHub CLI"
        ext = self.store.root / "Workspace/nxnative-win/nx_extract.exe"
        self.tool_status.setText(f"GitHub CLI: {gh}\nnx_extract: {'พร้อมใช้' if ext.is_file() else 'ไม่พบ — ต้องอยู่ใน Workspace/nxnative-win'}\n"
                                 f"ประวัติและ Log: {self.store.home}")

    def choose_root(self):
        path = QFileDialog.getExistingDirectory(self, "เลือก Workspace", self.root_edit.text())
        if path:
            self.root_edit.setText(path)

    def choose_keys(self):
        path, _ = QFileDialog.getOpenFileName(self, "เลือก prod.keys", str(self.store.root), "Key file (prod.keys)")
        if path:
            self.keys_edit.setText(path)

    def save_settings(self):
        if self.worker:
            return self.status.setText("รองานในเครื่องจบก่อนเปลี่ยนการตั้งค่า")
        try:
            core.validate_repo(self.repo_edit.text().strip())
            core.validate_repo(self.storage_edit.text().strip())
            root = Path(self.root_edit.text()).resolve()
            if not root.is_dir():
                raise ValueError("ไม่พบโฟลเดอร์ Workspace")
            for key, value in (("root", str(root)), ("keys", self.keys_edit.text().strip()),
                               ("repo", self.repo_edit.text().strip()), ("storage", self.storage_edit.text().strip())):
                self.store.set(key, value)
            self.rediscover()
            self.refresh_tools()
            self.status.setText("บันทึกการตั้งค่าแล้ว • ยังไม่ได้เปลี่ยน Repository หรือไฟล์บน GitHub")
        except Exception as e:
            self.error(str(e))

    def login_github(self):
        try:
            subprocess.Popen([core.gh_path(), "auth", "login", "--hostname", "github.com", "--web", "--git-protocol", "https"],
                             creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0)
            self.status.setText("ทำตามหน้าต่างล็อกอิน แล้วกดตรวจการเชื่อมต่อ")
        except Exception as e:
            self.error(str(e))

    def connect_github(self, checked=False, silent=False):
        if self.worker:
            return
        repo, storage = self.repo_values()

        def done(result):
            text = f"●  {result['login']} • เชื่อมต่อแล้ว"
            self.side_github.setText(text)
            self.github_label.setText(text + f"\nBuild: {result['repo']}\nPrivate storage: {result['storage']}")

        self.start("ตรวจ GitHub", lambda ctx: core.github_status(repo, storage, ctx), done, record=not silent, quiet=silent)

    def _format_storage_summary(self, report):
        reclaimable = [c for c in report["candidates"] if c["reclaimable"]]
        by_cat = {}
        for item in reclaimable:
            by_cat[item["category"]] = by_cat.get(item["category"], 0) + 1
        cat_text = ", ".join(f"{k}: {v}" for k, v in sorted(by_cat.items())) or "ไม่มี"
        free_text = core.size_text(report["drive"]["free_bytes"])
        reclaim_text = core.size_text(report["reclaimable_bytes"])
        return f"พื้นที่ว่างไดรฟ์: {free_text} • ล้างได้ปลอดภัย: {reclaim_text} ({len(reclaimable)} รายการ: {cat_text})"

    def scan_storage_current(self):
        if self.worker:
            return self.status.setText("รองานในเครื่องจบก่อน")
        from . import disk_manager
        root = self.store.root

        def done(report):
            self.last_storage_report = report
            text = self._format_storage_summary(report)
            self.storage_summary.setText(text)
            self.status.setText(text)

        self.start("สแกนพื้นที่ดิสก์", lambda ctx: disk_manager.scan_workspace(root, ctx), done, record=False)

    def clean_storage_current(self):
        if self.worker:
            return self.status.setText("รองานในเครื่องจบก่อน")
        if not self.last_storage_report:
            return self.status.setText("กรุณากดสแกนพื้นที่ดิสก์ก่อน")
        reclaimable = [c for c in self.last_storage_report["candidates"] if c["reclaimable"]]
        if not reclaimable:
            return self.status.setText("ไม่มีไฟล์ build เก่าหรือไฟล์ชั่วคราวที่ต้องล้าง")
        by_cat = {}
        for item in reclaimable:
            by_cat[item["category"]] = by_cat.get(item["category"], 0) + 1
        details = "\n".join(f"- {k}: {v} รายการ" for k, v in sorted(by_cat.items()))
        total_text = core.size_text(sum(c["bytes"] for c in reclaimable))
        answer = QMessageBox.question(
            self,
            "ยืนยันการล้างไฟล์ชั่วคราว",
            f"จะลบ {len(reclaimable)} รายการ ({total_text}):\n{details}\n\n"
            "โฟลเดอร์ Game/ และ prod.keys จะไม่ถูกแตะต้อง\nดำเนินการหรือไม่?",
        )
        if answer != QMessageBox.Yes:
            return
        from . import disk_manager
        root = self.store.root
        paths = [c["path"] for c in reclaimable]

        def done(result):
            freed_text = core.size_text(result["freed_bytes"])
            self.status.setText(f"ล้างไฟล์ชั่วคราวแล้ว {len(result['removed'])} รายการ ({freed_text})")
            self.last_storage_report = None
            self.storage_summary.setText(f"ล้างแล้ว {freed_text} • กดสแกนพื้นที่ดิสก์อีกครั้งเพื่ออัปเดต")

        self.start("ล้างไฟล์ชั่วคราว", lambda ctx: disk_manager.reclaim_candidates(root, paths, ctx, dry_run=False), done, record=False)

    def state_text(self, state, payload=None):
        payload = payload or {}
        return {"running": "กำลังทำงาน", "remote": "รอ / กำลัง Build", "build_success": "Build สำเร็จ", "success": "ผ่าน",
                "error": "ไม่สำเร็จ", "data_missing": "IPA พร้อม / ยังขาด Data", "cancelled": "ยกเลิก", "interrupted": "ถูกขัดจังหวะ", "needs_run_id": "ต้องเชื่อม Run ID"}.get(state, state)

    def refresh_jobs(self):
        if not hasattr(self, "build_table"):
            return
        selected = self.selected_build_id() if self.build_table.rowCount() else None
        jobs = self.store.jobs()
        builds = [j for j in jobs if j["kind"] in {"สั่ง Build", "เชื่อม Run ID", "ดาวน์โหลด IPA", "Build WSM", "ดึงผล WSM", "Build NX2Apple"}]
        self.build_table.blockSignals(True)
        self.build_table.setRowCount(len(builds))
        self.build_jobs = builds
        for row, job in enumerate(builds):
            project = next((p["name"] for p in self.projects if p["id"] == job["project"]), "")
            values = (time.strftime("%d %b  %H:%M", time.localtime(job["created"])), project + " / " + job["kind"],
                      self.state_text(job["state"]), str(job["payload"].get("run_id") or "—"))
            for col, value in enumerate(values):
                self.build_table.setItem(row, col, QTableWidgetItem(value))
            if job["id"] == selected:
                self.build_table.selectRow(row)
        self.build_table.blockSignals(False)
        self.report_jobs = jobs
        self.report_table.blockSignals(True)
        self.report_table.setRowCount(len(jobs))
        for row, job in enumerate(jobs):
            project = next((p["name"] for p in self.projects if p["id"] == job["project"]), "Workspace")
            for col, value in enumerate((time.strftime("%d %b  %H:%M", time.localtime(job["created"])), job["kind"], project, self.state_text(job["state"]))):
                self.report_table.setItem(row, col, QTableWidgetItem(value))
        self.report_table.blockSignals(False)

    def selected_build_id(self):
        index = self.build_table.currentRow()
        return self.build_jobs[index]["id"] if 0 <= index < len(getattr(self, "build_jobs", [])) else None

    def selected_build(self):
        ident = self.selected_build_id()
        return self.store.job(ident) if ident else None

    def select_build_job(self):
        job = self.selected_build()
        if not job:
            return
        payload = job["payload"]
        self.run_detail.setText(job["message"] + ("\n" + payload.get("url", "") if payload.get("url") else ""))
        if Path(job["log"]).is_file():
            self.console.setPlainText(Path(job["log"]).read_text(encoding="utf-8", errors="replace")[-80000:])

    def refresh_selected_run(self):
        job = self.selected_build()
        if not job or not job["payload"].get("run_id"):
            return self.status.setText("เลือกงานที่มี Run ID หรือกดเชื่อม Run ID")
        self.refresh_remote(job)

    def refresh_remote(self, job, quiet=False):
        payload = dict(job["payload"])

        def done(result):
            payload.update(result)
            if result["status"] == "completed":
                state = "build_success" if result["conclusion"] == "success" else "error"
                text = "Build สำเร็จ • พร้อมดาวน์โหลด" if state == "build_success" else result.get('failure_reason') or "GitHub: " + str(result["conclusion"])
            else:
                state, text = "remote", result["step"] or result["status"]
            self.store.update_job(job["id"], state=state, message=text, payload=payload)
            self.refresh_jobs()
            self.run_detail.setText(text + "\n" + result["url"])

        self.start("ติดตาม Build", lambda ctx: core.run_status(payload["repo"], payload["run_id"], ctx), done,
                   record=False, quiet=quiet)

    def poll_active(self):
        if self.worker or self.offline:
            return
        jobs = [j for j in self.store.jobs() if j["state"] == "remote" and j["payload"].get("run_id")]
        if jobs:
            # Oldest last update first; each active job gets polled, not only the newest one.
            self.refresh_remote(min(jobs, key=lambda j: j["updated"]), quiet=True)

    def attach_run(self):
        if not self.project_profile():
            return self.status.setText("เลือกโครงการที่มีโปรไฟล์จากหน้าเตรียมเกมก่อน")
        number, ok = QInputDialog.getText(self, "เชื่อมงานเดิม", "Run ID ของ Workflow เกมที่เลือก:")
        if not ok:
            return
        if not number.strip().isdigit():
            return self.error("Run ID ต้องเป็นตัวเลข")
        p = dict(self.current_project)
        profile = self.project_profile(p)
        repo, storage = self.repo_values()

        def attach(ctx):
            info = core.run_status(repo, int(number), ctx)
            if Path(info["workflow_path"].split("@")[0]).name != profile.workflow:
                raise ValueError("Run นี้เป็นคนละ Workflow กับเกมที่เลือก")
            return dict(info, profile=profile.id, repo=repo, storage=storage)

        self.start("เชื่อม Run ID", attach, project=p, payload={"profile": profile.id, "profile_data": asdict(profile), "prepared_data": self.store.get('prepared:'+p['id']), "repo": repo, "storage": storage})

    def download_selected(self, checked=False, choose_folder=False):
        selected = self.selected_build()
        if selected and selected['payload'].get('backend') in {'wsm', 'nx2apple'}:
            if selected['payload'].get('output'):
                return self.open_path(selected['payload']['output'])
            return self.status.setText('งานในเครื่องส่งออกอัตโนมัติหลัง Build ผ่าน • ดูรายละเอียดใน log ของงาน')
        job = self.selected_build()
        if not job or not job["payload"].get("run_id"):
            return self.status.setText("เลือกงานที่มี Run ID ก่อน")
        payload = dict(job["payload"])
        profile = Profile(**payload['profile_data']) if payload.get('profile_data') else BY_ID.get(payload.get('profile'))
        if not profile:
            return self.error("ไม่พบโปรไฟล์ของงาน")
        from . import delivery
        dest = Path(payload['bundle_output']) if payload.get('bundle_output') else delivery.destination(
            self.store.root / 'Output_IPA/PortGameStudio', profile, payload['run_id'])
        if choose_folder:
            folder = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์ส่งออก IPA", str(dest if dest.is_dir() else self.store.root / "Output_IPA"))
            if not folder:
                return
            dest = delivery.destination(folder, profile, payload['run_id'])
        project = next((p for p in self.projects if p["id"] == job["project"]), None)
        prepared = self.store.get("prepared:" + project["id"], {}) if project else {}
        previous = [payload.get('output'), str(Path(payload['ipa']).parent) if payload.get('ipa') else None,
                    str(self.store.root/'Output_IPA/PortGameStudio'/f'{profile.id}-{profile.version}'/f"run-{payload['run_id']}")]

        def download(ctx):
            options = delivery.candidates(profile, project['folder'] if project else None, payload.get('prepared_data'), prepared)
            return delivery.deliver(payload['repo'],payload['storage'],profile,payload['run_id'],dest,options,previous,ctx)

        self.start('ดาวน์โหลด IPA', download,
                   lambda result:self.status.setText(result.get('bundle_status','ดาวน์โหลดสำเร็จ')),
                   project=project, payload=dict(payload, output=str(dest),bundle_output=str(dest)))

    def open_run(self):
        job = self.selected_build()
        if job and job["payload"].get("url"):
            url = job["payload"]["url"]
            if url.startswith("https://github.com/"):
                QDesktopServices.openUrl(QUrl(url))

    def selected_report(self):
        index = self.report_table.currentRow()
        return self.report_jobs[index] if 0 <= index < len(getattr(self, "report_jobs", [])) else None

    def select_report(self):
        job = self.selected_report()
        if job:
            self.report_text.setPlainText(json.dumps(job, ensure_ascii=False, indent=2))

    def open_report_output(self):
        job = self.selected_report()
        if job and job["payload"].get("output"):
            self.open_path(job["payload"]["output"])
        else:
            self.status.setText("งานนี้ยังไม่มีโฟลเดอร์ผลลัพธ์")

    def open_report_log(self):
        job = self.selected_report()
        if job:
            self.open_path(job["log"])

    def export_report(self):
        job = self.selected_report()
        if not job:
            return self.status.setText("เลือกรายงานก่อน")
        path, _ = QFileDialog.getSaveFileName(self, "ส่งออกรายงาน", f"PortGameStudio-{job['id']}.json", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(core.redact(json.dumps(job, ensure_ascii=False, indent=2)), encoding="utf-8")
                self.status.setText("ส่งออกรายงานแล้ว")
            except OSError as e:
                self.error(str(e))

    def open_path(self, path):
        if Path(path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))
        else:
            self.status.setText("ไม่พบไฟล์หรือโฟลเดอร์")

    def open_game_folder(self):
        if self.current_project:
            self.open_path(self.current_project["folder"])

    def error(self, message):
        QMessageBox.warning(self, "Port Game Studio", core.redact(message))

    def on_progress(self, value, text):
        self.status.setText(text)
        if value < 0:
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(int(value))

    def start(self, kind, fn, done=None, project=None, payload=None, record=True, quiet=False):
        if self.worker:
            self.status.setText("มีงานในเครื่องกำลังทำอยู่ • รอให้จบหรือยกเลิกก่อน")
            return
        project = project or self.current_project or {"id": ""}
        initial = dict(payload or {})
        job_id = self.store.new_job(kind, project["id"], initial) if record else None
        log_path = Path(self.store.job(job_id)["log"]) if job_id else None
        worker = Worker(fn)
        self.worker = worker
        self.current_job = job_id
        self.busy_kind = kind
        self.cancel_button.setVisible(not quiet and kind != "สั่ง Build")
        if not quiet:
            self.on_progress(-1, kind + "…")

        def log(line):
            line = core.redact(line)
            if log_path:
                with log_path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")
            if not quiet:
                self.console.appendPlainText(line)

        def release():
            self.worker = None
            self.current_job = None
            self.busy_kind = ""
            self.cancel_button.setVisible(False)
            self.progress.setRange(0, 100)

        def success(result):
            release()
            merged = dict(initial)
            if isinstance(result, dict):
                merged.update(result)
            else:
                merged["data"] = result
            state, message = "success", kind + " สำเร็จ"
            if kind == 'ดาวน์โหลด IPA' and merged.get('bundle_ready') is False:
                state, message = 'data_missing', merged.get('bundle_status','IPA พร้อม แต่ยังไม่มี Data ที่ตรงกัน')
            if kind in {"สั่ง Build", "เชื่อม Run ID"}:
                if not merged.get("run_id"):
                    state, message = "needs_run_id", "ส่งคำสั่งแล้ว; ต้องเชื่อม Run ID จากหน้า GitHub ห้ามส่งซ้ำโดยอัตโนมัติ"
                elif merged.get("status") == "completed":
                    state = "build_success" if merged.get("conclusion") == "success" else "error"
                    message = "GitHub: " + str(merged.get("conclusion"))
                else:
                    state, message = "remote", "ส่งงานแล้ว • รอ / กำลัง Build บน GitHub"
            if job_id:
                self.store.update_job(job_id, state=state, message=message, payload=merged)
            if not quiet:
                self.status.setText(message)
                self.progress.setValue(100)
            if done:
                done(result)
            self.refresh_jobs()
            if job_id and kind in {"สั่ง Build", "เชื่อม Run ID", "ดาวน์โหลด IPA", "Build WSM", "ดึงผล WSM", "Build NX2Apple"}:
                for i, j in enumerate(self.build_jobs):
                    if j["id"] == job_id:
                        self.build_table.selectRow(i)
                        break

        def failed(message, cancelled):
            release()
            if job_id:
                self.store.update_job(job_id, state="cancelled" if cancelled else "error", message=message[:4000])
            self.status.setText(message.splitlines()[0][:150])
            self.progress.setValue(0)
            if not quiet and not cancelled:
                self.error(message)
            self.refresh_jobs()

        worker.signals.log.connect(log)
        worker.signals.progress.connect(self.on_progress)
        worker.signals.finished.connect(success)
        worker.signals.failed.connect(failed)
        self.pool.start(worker)
        self.refresh_jobs()

    def cancel_local(self):
        if self.worker and self.busy_kind != "สั่ง Build":
            self.worker.cancel.set()
            self.cancel_button.setEnabled(False)
            self.status.setText("กำลังยกเลิกงานในเครื่อง • งาน Build บน GitHub จะยังทำงานต่อ")
            QTimer.singleShot(500, lambda: self.cancel_button.setEnabled(True))

    def closeEvent(self, event):
        if self.worker:
            if self.busy_kind in {"ตรวจ GitHub", "ติดตาม Build"}:
                self.worker.cancel.set()
                QTimer.singleShot(250, self.close)
            self.status.setText("มีงานในเครื่องกำลังทำอยู่ • ยกเลิกงานหรือรอให้เสร็จก่อนปิด")
            event.ignore()
            return
        self.timer.stop()
        event.accept()
