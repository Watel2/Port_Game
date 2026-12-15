"""Shared Qt styling, icons, layout helpers, and GameCard widget for Port Game Studio."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QTableWidget, QVBoxLayout, QWidget,
)

from .profiles import BY_ID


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
QPushButton#ModeBtn { border: 1px solid #d5dde9; background: #f7f9fc; color: #5b6980; padding: 6px 10px; border-radius: 7px; font-size: 12px; font-weight: 600; }
QPushButton#ModeBtn:hover { background: #e9eff8; }
QPushButton#ModeBtn:checked { color: white; background: #3878e9; border-color: #3372de; }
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
