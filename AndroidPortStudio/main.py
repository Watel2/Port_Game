import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QLockFile, QStandardPaths
from PySide6.QtGui import QFont, QFontDatabase, QDesktopServices, QIcon, QPixmap, QColor, QPainter
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QListWidget, QStackedWidget, QLineEdit, QFileDialog, QTableWidget,
    QTableWidgetItem, QHeaderView, QCheckBox, QPlainTextEdit, QProgressBar, QMessageBox,
    QComboBox, QSpinBox, QFrame, QAbstractItemView, QSizeGrip)
import backend as b

APP_DIR = Path(os.environ.get('APPDATA', str(Path.home()))) / 'AndroidPortStudio'
APP_DIR.mkdir(parents=True, exist_ok=True)
STATE = APP_DIR / 'studio.json'


class DragLabel(QLabel):
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
        super().mousePressEvent(event)


class Worker(QThread):
    line = Signal(str)
    completed = Signal(object)

    def __init__(self, settings, args=None, action=None):
        super().__init__()
        self.settings, self.args, self.action = settings.copy(), args, action
        self.cancelled = threading.Event()
        self.process = None

    def cancel(self):
        self.cancelled.set()
        if self.process and self.process.poll() is None:
            subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)

    def run(self):
        output = []
        try:
            if self.action:
                result = self.action()
                self.completed.emit({'code': 0, 'action': result, 'text': ''})
                return
            cmd = b.command(self.settings, self.args)
            logdir = APP_DIR / 'logs'
            logdir.mkdir(exist_ok=True)
            logfile = logdir / (time.strftime('%Y%m%d-%H%M%S') + '-' + self.args[0] + '.log')
            with logfile.open('w', encoding='utf-8') as log:
                self.process = subprocess.Popen(cmd, cwd=self.settings['engine'], env=b.environment(self.settings),
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                    creationflags=subprocess.CREATE_NO_WINDOW)
                def read_errors():
                    for line in self.process.stderr:
                        self.line.emit(line.rstrip())
                        log.write('[stderr] ' + line)
                reader = threading.Thread(target=read_errors, daemon=True)
                reader.start()
                for line in self.process.stdout:
                    output.append(line)
                    log.write(line)
                    log.flush()
                    self.line.emit(line.rstrip())
                code = self.process.wait()
                reader.join()
            self.completed.emit({'code': code, 'text': ''.join(output), 'log': str(logfile), 'cancelled': self.cancelled.is_set()})
        except Exception as e:
            self.completed.emit({'code': -1, 'text': '', 'error': str(e)})


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Android Port Studio')
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.resize(1360, 950)
        self.setMinimumSize(1040, 720)
        self.worker = None
        self.rows = []
        self.info = None
        self.staged = None
        self.inspected_signature = None
        self.result = None
        self.projects = []
        self.setWindowIcon(icon())
        self.setStyleSheet('''
            QWidget { font-family: "Segoe UI", "Leelawadee UI"; font-size: 13px; color: #203246; }
            QMainWindow, #content { background: #f7f9fc; }
            #sidebar { background: #edf2f4; border-right: 1px solid #e1e7ec; }
            QLabel#title { font-size: 27px; font-weight: 700; }
            QLabel#brand { font-size: 21px; font-weight: 700; }
            QLabel#muted { color: #73869a; }
            QFrame#card { background: white; border: 1px solid #e2e9ef; border-radius: 14px; }
            QPushButton { background: white; border: 1px solid #d8e3ea; border-radius: 8px; padding: 10px 15px; }
            QPushButton:hover { background: #edf8f6; }
            QPushButton#primary { background: #168777; color: white; border: none; font-weight: 600; }
            QPushButton:disabled { background: #e5eaf0; color: #9ba9b8; }
            QLineEdit, QComboBox, QSpinBox { background: white; border: 1px solid #dce5ec; border-radius: 7px; padding: 9px; }
            QListWidget { border: none; background: transparent; outline: none; }
            QListWidget::item { padding: 14px; margin: 4px 10px; border-radius: 9px; }
            QListWidget::item:selected { background: #d7eee8; color: #087362; }
            QTableWidget { background: white; border: 1px solid #e2e9ef; border-radius: 9px; gridline-color: #eff3f6; }
            QHeaderView::section { background: #f0f5f7; border: none; padding: 10px; color: #6a7d90; }
            QPlainTextEdit { background: #182735; color: #c5dfda; border: none; border-radius: 9px; font-family: Consolas; padding: 10px; }
            QProgressBar { border: none; background: #e5ecef; border-radius: 4px; text-align: center; height: 9px; }
            QProgressBar::chunk { background: #1b9881; border-radius: 4px; }
        ''')
        central = QWidget()
        outer = QHBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        side = QWidget(); side.setObjectName('sidebar'); side.setFixedWidth(224)
        sl = QVBoxLayout(side); sl.setContentsMargins(12, 20, 12, 20)
        dots = QHBoxLayout()
        for color, callback in [('#ff6058', self.close), ('#ffbd2e', self.showMinimized), ('#28c840', self.toggle_max)]:
            btn = QPushButton(); btn.setFixedSize(13, 13); btn.setStyleSheet(f'background:{color};border:none;border-radius:6px;padding:0;'); btn.clicked.connect(callback); dots.addWidget(btn)
        dots.addStretch(); sl.addLayout(dots); sl.addSpacing(30)
        brand = QLabel('◈  Android Port'); brand.setObjectName('brand'); sl.addWidget(brand)
        sl.addWidget(QLabel('     S T U D I O   /   0.3.2')); sl.addSpacing(25)
        self.nav = QListWidget(); self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.nav.addItems(['คลังเกม', 'เตรียมเกม / เลือก Engine', 'Build — nx2arm', 'อุปกรณ์ Android', 'ตั้งค่าและ Engine', 'Build — Peanuts'])
        sl.addWidget(self.nav, 1)
        badge = QLabel('ANDROID • ARM64\nAPK + Data / DLC\nBuild บน Windows ด้วย nx2arm'); badge.setWordWrap(True); badge.setObjectName('muted'); sl.addWidget(badge)
        outer.addWidget(side)
        content = QWidget(); content.setObjectName('content'); cl = QVBoxLayout(content); cl.setContentsMargins(28, 22, 28, 22)
        self.breadcrumb = DragLabel('WORKSPACE  /  ANDROID'); self.breadcrumb.setObjectName('muted'); cl.addWidget(self.breadcrumb)
        self.pages = QStackedWidget(); cl.addWidget(self.pages, 1)
        self.progress = QProgressBar(); self.progress.setTextVisible(False); self.progress.setValue(0); cl.addWidget(self.progress)
        bottom = QHBoxLayout(); self.status = QLabel('พร้อม • เลือกเกมและตรวจความพร้อมก่อน Build'); self.status.setWordWrap(True); self.status.setObjectName('muted'); bottom.addWidget(self.status, 1)
        self.stop = QPushButton('หยุดงาน'); self.stop.setEnabled(False); self.stop.clicked.connect(self.cancel); bottom.addWidget(self.stop); bottom.addWidget(QSizeGrip(self)); cl.addLayout(bottom)
        outer.addWidget(content, 1); self.setCentralWidget(central)
        self.make_library(); self.make_prepare(); self.make_build(); self.make_devices(); self.make_settings(); self.make_peanuts()
        self.engine_choice.currentIndexChanged.connect(self.engine_changed)
        self.build_engine_choice.currentIndexChanged.connect(self.engine_choice.setCurrentIndex)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex); self.nav.setCurrentRow(0)
        self.load()

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def page(self, title, subtitle):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 20, 0, 0); lay.setSpacing(16)
        t = QLabel(title); t.setObjectName('title'); lay.addWidget(t)
        sub = QLabel(subtitle); sub.setWordWrap(True); sub.setObjectName('muted'); lay.addWidget(sub)
        self.pages.addWidget(w); return lay

    def button(self, text, fn, primary=False):
        btn = QPushButton(text); btn.clicked.connect(fn)
        if primary: btn.setObjectName('primary')
        return btn

    def make_library(self):
        lay = self.page('คลังเกม Android', 'เลือก Port ด้วย nx2arm หรือ Peanuts • ผลลัพธ์และ cache แยกตาม Engine')
        lay.addWidget(self.button('+ เพิ่มโฟลเดอร์เกม', self.add_game, True))
        self.library = QListWidget(); self.library.itemDoubleClicked.connect(self.open_project); lay.addWidget(self.library, 1)
        lay.addWidget(QLabel('เริ่มต้น: ตั้งค่า Engine → ตรวจเครื่องมือ → เพิ่มเกม → ตรวจข้อมูล → Build\nสถานะรองรับขึ้นอยู่กับโปรไฟล์ เวอร์ชันเกม และ GPU ของอุปกรณ์'))
        lay.addWidget(self.button('เปิดเกมที่เลือก', self.open_project))

    def make_prepare(self):
        lay = self.page('Prepare Game', 'เลือก Base / Update / DLC ที่ต้องใช้ รองรับ NSP · XCI · NSZ · XCZ')
        self.game_name = QLineEdit(); self.game_name.setPlaceholderText('ชื่อเกม'); lay.addWidget(self.game_name)
        engine_row = QHBoxLayout(); engine_row.addWidget(QLabel('Engine'))
        self.engine_choice = QComboBox(); self.engine_choice.addItems(['nx2arm • APK + Data', 'Peanuts • PC + Android / Android เต็มรูปแบบ'])
        engine_row.addWidget(self.engine_choice, 1); lay.addLayout(engine_row)
        self.folder = QLineEdit(); self.folder.setReadOnly(True); lay.addWidget(self.folder)
        self.table = QTableWidget(0, 3); self.table.setHorizontalHeaderLabels(['ใช้', 'ชื่อไฟล์', 'ขนาด'])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        lay.addWidget(self.table, 1)
        buttons = QHBoxLayout(); buttons.addWidget(self.button('1. สแกนไฟล์', self.rescan)); buttons.addWidget(self.button('2. ตรวจข้อมูลเกม', self.inspect_game, True)); lay.addLayout(buttons)
        self.metadata = QLabel('ยังไม่ได้ตรวจข้อมูล • ใช้ hardlink ไม่มีการแก้ไฟล์เกมต้นฉบับ'); self.metadata.setWordWrap(True); lay.addWidget(self.metadata)

    def make_build(self):
        lay = self.page('nx2arm Build', 'ผลลัพธ์ nx2arm: APK รายเกม + Data/DLC • แยกจากแพ็กของ Peanuts')
        self.build_engine_choice = QComboBox(); self.build_engine_choice.addItems(['nx2arm • Build APK + Data', 'Peanuts • เปิดหน้า Build แยก'])
        lay.addWidget(self.build_engine_choice)
        lay.addWidget(self.button('เปิดหน้า Build ของ Engine ที่เลือก', lambda: self.nav.setCurrentRow(5 if self.engine_choice.currentIndex() else 2)))
        hint = QLabel('บางเกมต้องต่อ Android ผ่าน ADB เพื่อถอด Shader ระหว่าง Build แม้ยังไม่ติดตั้งตัวเกม'); hint.setWordWrap(True); hint.setObjectName('muted'); lay.addWidget(hint)
        self.experimental = QCheckBox('อนุญาตโหมดทดลอง สำหรับโปรไฟล์ที่ยังไม่รองรับ (อาจ Build หรือเปิดเกมไม่สำเร็จ)'); lay.addWidget(self.experimental)
        line = QHBoxLayout(); line.addWidget(QLabel('ภาษาเกม')); self.language = QComboBox(); self.language.addItems(['English', 'Japanese', 'system']); line.addWidget(self.language)
        line.addWidget(QLabel('จำนวนงาน CPU')); self.jobs = QSpinBox(); self.jobs.setRange(1, os.cpu_count() or 1); self.jobs.setValue(max(1, (os.cpu_count() or 2) // 2)); line.addWidget(self.jobs); line.addStretch(); lay.addLayout(line)
        self.build_btn = self.button('Build nx2arm APK + Data', self.build_game, True); lay.addWidget(self.build_btn)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumBlockCount(2500); lay.addWidget(self.log, 1)
        self.output_label = QLabel('ยังไม่มีผลลัพธ์ Build'); self.output_label.setWordWrap(True); lay.addWidget(self.output_label)
        line = QHBoxLayout(); line.addWidget(self.button('เปิดโฟลเดอร์ผลลัพธ์', self.open_output)); line.addWidget(self.button('เปิดบันทึกงาน', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(APP_DIR / 'logs'))))); lay.addLayout(line)

    def make_devices(self):
        lay = self.page('Android Devices', 'ต่อ USB เปิด Developer options / USB debugging แล้วอนุญาตคอมพิวเตอร์บนโทรศัพท์')
        lay.addWidget(self.button('ค้นหาอุปกรณ์ผ่าน ADB', lambda: self.run(['devices', '--json'], 'devices')))
        self.devices = QComboBox(); lay.addWidget(self.devices)
        lay.addWidget(QLabel('ติดตั้งด้วย installer ของ nx2arm: ตรวจ APK และ Data pack ก่อนส่ง\nไม่ถอนแอปอัตโนมัติเมื่อคีย์เซ็นไม่ตรงกัน และไม่แทนที่ signer'))
        lay.addWidget(self.button('ติดตั้ง nx2arm APK + Data ของเกมปัจจุบัน', self.install_apk, True))
        lay.addWidget(self.button('ติดตั้ง / ส่งแพ็ก Peanuts', lambda: self.nav.setCurrentRow(5))); lay.addStretch()

    def make_settings(self):
        lay = self.page('Engine & Toolchains', 'ใช้ nx2arm ที่แนบมากับโปรแกรม • เครื่องมือ Build ดาวน์โหลดจาก Google / Microsoft ตาม upstream')
        self.engine = QLineEdit(r'C:\Port_Game\Workspace\nx2arm'); lay.addWidget(QLabel('โฟลเดอร์ Engine (ต้องอยู่ไดรฟ์เดียวกับไฟล์เกม)')); lay.addWidget(self.engine)
        default_keys = r'C:\Port_Game\ProdKeys.-v22.5.0\Keys-23.5.0\prod.keys'
        self.keys = QLineEdit(default_keys if Path(default_keys).is_file() else r'C:\Port_Game\ProdKeys.-v22.5.0\prod.keys'); lay.addWidget(QLabel('prod.keys ของคุณ • เก็บเฉพาะพาธ ไม่บันเดิลไฟล์คีย์')); lay.addWidget(self.keys)
        lay.addWidget(self.button('เลือก prod.keys', self.choose_keys))
        lay.addWidget(QLabel('Peanuts Firmware (โฟลเดอร์ NCA หรือ ZIP)'))
        self.peanuts_firmware = QLineEdit(); self.peanuts_firmware.setPlaceholderText('เลือก Firmware ของคุณสำหรับส่งเข้า Peanuts'); lay.addWidget(self.peanuts_firmware)
        lay.addWidget(self.button('เลือกโฟลเดอร์ Firmware', self.choose_firmware))
        row = QHBoxLayout(); row.addWidget(self.button('ติดตั้ง Engine จากชุดโปรแกรม', self.setup_engine)); row.addWidget(self.button('บันทึกตั้งค่า', self.save)); lay.addLayout(row)
        row = QHBoxLayout(); row.addWidget(self.button('ตรวจเครื่องมือ', lambda: self.run(['doctor', '--json', '-k', self.keys.text()], 'doctor')))
        row.addWidget(self.button('ติดตั้งเครื่องมือ Build', self.setup_tools, True)); row.addWidget(self.button('ดูโปรไฟล์เกม Android', lambda: self.run(['profiles', '--all', '--json'], 'profiles'))); lay.addLayout(row)
        self.diagnostics = QPlainTextEdit(); self.diagnostics.setReadOnly(True); lay.addWidget(self.diagnostics, 1)
        lay.addWidget(QLabel('NDK r27c · .NET SDK 10 · ADB • ใช้พื้นที่หลาย GB\nEngine snapshot: ' + b.REVISION[:12] + ' • ไม่รวมเกม คีย์ หรือเฟิร์มแวร์'))

    def make_peanuts(self):
        lay = self.page('Peanuts Build', 'ผลลัพธ์ Peanuts: Launcher + dump / code pack + Shader ของ Peanuts • ใช้แทน nx2arm Data ไม่ได้')
        self.peanuts_mode = QComboBox(); self.peanuts_mode.addItems(['PC + Android • คอมแปลงโค้ด / โทรศัพท์ Prepare และ Shader', 'Android • โทรศัพท์ Build ทั้งหมด'])
        lay.addWidget(self.peanuts_mode)
        self.peanuts_plan = None
        self.peanuts_summary = QLabel('เลือกเกม → ตรวจข้อมูล → เลือก Engine Peanuts แล้วกดเตรียมอินพุต')
        self.peanuts_summary.setWordWrap(True); lay.addWidget(self.peanuts_summary)
        self.peanuts_untested = QCheckBox('ยอมรับการทดลองเมื่อเวอร์ชันไม่ตรงโปรไฟล์ (ไม่รับประกันว่าจะเปิดหรือเล่นได้)'); lay.addWidget(self.peanuts_untested)
        row = QHBoxLayout(); row.addWidget(self.button('1. เตรียมอินพุต Peanuts', self.prepare_peanuts, True)); row.addWidget(self.button('2. ติดตั้ง Launcher 0.1.11', self.install_peanuts)); lay.addLayout(row)
        row = QHBoxLayout(); self.peanuts_pc_button = self.button('Build Peanuts บนคอม (ยังไม่รวม Shader)', self.build_peanuts_pc, True); row.addWidget(self.peanuts_pc_button)
        self.peanuts_mode.currentIndexChanged.connect(lambda index: self.peanuts_pc_button.setEnabled(index == 0))
        row.addWidget(self.button('เปิดผลลัพธ์ Peanuts', self.open_peanuts_output)); lay.addLayout(row)
        row = QHBoxLayout(); row.addWidget(self.button('3. ส่งข้อมูล / แพ็กไป Android', lambda: self.peanuts_job('hybrid-send' if self.peanuts_mode.currentIndex() == 0 else 'send'), True)); row.addWidget(self.button('ส่ง Keys / Firmware', self.send_peanuts_setup)); lay.addLayout(row)
        row = QHBoxLayout(); row.addWidget(self.button('ตรวจสถานะ / รายงาน', lambda: self.peanuts_job('status'))); row.addWidget(self.button('4. Android Prepare / Shader', lambda: self.peanuts_job('hybrid-prepare' if self.peanuts_mode.currentIndex() == 0 else 'build'))); lay.addLayout(row)
        row = QHBoxLayout(); row.addWidget(self.button('พัก Build บนโทรศัพท์', lambda: self.peanuts_job('pause'))); row.addWidget(self.button('ทำ Build บนโทรศัพท์ต่อ', lambda: self.peanuts_job('resume'))); lay.addLayout(row)
        lay.addWidget(self.button('เปิด Peanuts Launcher บนเครื่องที่เลือก', lambda: self.peanuts_job('open')))
        lay.addWidget(self.button('5. ดึง APK + Data มาคอม พร้อมคู่มือติดตั้งเครื่องอื่น', self.export_peanuts, True))
        self.peanuts_log = QPlainTextEdit(); self.peanuts_log.setReadOnly(True); self.peanuts_log.setMaximumBlockCount(1800); lay.addWidget(self.peanuts_log, 1)
        note = QLabel('PC + Android: คอมแปลงโค้ดด้วย Peanuts แล้วส่งแพ็กให้ Android ตรวจ reuse และเตรียม Shader\nโทรศัพท์อาจต้องแปลงซ้ำถ้าแพ็กไม่ผ่านการตรวจ — เส้นทาง Hybrid ยังต้องทดสอบบนอุปกรณ์จริง\nเลือก Game folder ของ Engine ให้ถูก; Code ready ยังไม่ใช่เกมพร้อมเล่น')
        note.setWordWrap(True); note.setObjectName('muted'); lay.addWidget(note)

    def engine_changed(self, index):
        self.build_engine_choice.setCurrentIndex(index)
        self.build_btn.setText('เปิด Peanuts Build' if index else 'Build nx2arm APK + Data')
        for project in self.projects:
            if project['folder'] == self.folder.text(): project['engine_choice'] = index

    def build_peanuts_pc(self):
        try:
            self.engine_choice.setCurrentIndex(1)
            if not self.peanuts_plan: raise ValueError('เตรียมอินพุต Peanuts ก่อน')
            if not self.peanuts_plan['compatibility']['supported'] and not self.peanuts_untested.isChecked(): raise ValueError('เวอร์ชันไม่ตรงโปรไฟล์ ต้องยอมรับโหมดทดลองก่อน')
            args = ['peanuts', 'pc-build', '--plan', self.peanuts_plan['plan'], '--keys', self.keys.text(), '--jobs', str(self.jobs.value())]
            if self.peanuts_untested.isChecked(): args.append('--allow-untested')
            self.run(args, 'peanuts')
        except Exception as exc: self.error(str(exc))

    def open_peanuts_output(self):
        if self.peanuts_plan: QDesktopServices.openUrl(QUrl.fromLocalFile(self.peanuts_plan.get('export_output') or str(Path(self.peanuts_plan['plan']).parent)))
        else: self.error('ยังไม่มีโครงการ Peanuts ของเกมนี้')

    def export_peanuts(self):
        if not self.peanuts_plan: self.error('เลือกโครงการ Peanuts ของเกมก่อน'); return
        if not self.devices.currentData(): self.error('ค้นหาและเลือกอุปกรณ์ Android ก่อน'); return
        output = QFileDialog.getExistingDirectory(self, 'เลือกโฟลเดอร์เก็บ APK + Data (โปรแกรมสร้างโฟลเดอร์เกมให้)', 'C:/Port_Game/Output_APK')
        if output:
            self.run(['peanuts', 'export', '--device', self.devices.currentData(), '--plan', self.peanuts_plan['plan'], '--output', output], 'peanuts')

    def prepare_peanuts(self):
        try:
            if not self.info or not self.staged: raise ValueError('ตรวจข้อมูลเกมในหน้าเตรียมเกมก่อน')
            if self.inspected_signature != b.signature(self.selected()): raise ValueError('รายการไฟล์เปลี่ยน ตรวจข้อมูลใหม่ก่อน')
            self.engine_choice.setCurrentIndex(1)
            self.nav.setCurrentRow(5)
            self.run(['peanuts', 'plan', '--staged', str(self.staged), '--name', self.game_name.text()], 'peanuts')
        except Exception as exc: self.error(str(exc))

    def show_peanuts_plan(self):
        result = self.peanuts_plan
        if not result:
            self.peanuts_summary.setText('ยังไม่ได้เตรียมอินพุต Peanuts ของเกมนี้'); return
        phase = 'Code บนคอมพร้อม • รอ Android Prepare / Shader' if result.get('pc_code_ready') else 'เตรียมอินพุตแล้ว • ยังไม่ใช่แพ็กพร้อมเล่น'
        self.peanuts_summary.setText(f'{result["name"]} • {result["version"]} • {phase}\nโปรไฟล์ทดสอบ: {", ".join(result["compatibility"]["tested"])} • {result["compatibility"]["reason"]}')

    def install_peanuts(self):
        if not self.devices.currentData(): self.error('หน้าอุปกรณ์ Android: ค้นหาและเลือกเครื่องสถานะ device ก่อน'); return
        message = 'ติดตั้ง Peanuts Native 0.1.11 บน ' + self.devices.currentData() + '\nPackage: dev.nxnative.android.peanuts\nขนาด 34.4 MiB • APK release ทางการ ตรวจ SHA-256 แล้ว\nจะไม่ถอนแอปหรือเปลี่ยน signer อัตโนมัติ'
        if QMessageBox.question(self, 'ติดตั้ง Peanuts Launcher', message) == QMessageBox.Yes:
            self.peanuts_job('install')

    def choose_firmware(self):
        path = QFileDialog.getExistingDirectory(self, 'เลือกโฟลเดอร์ Firmware ที่มีไฟล์ NCA', self.peanuts_firmware.text() or r'C:\Port_Game')
        if path: self.peanuts_firmware.setText(path); self.save()

    def send_peanuts_setup(self):
        serial = self.devices.currentData()
        if not serial: self.error('เลือกอุปกรณ์ Android ก่อน'); return
        if not self.peanuts_firmware.text().strip(): self.error('เลือก Firmware ที่หน้าตั้งค่าและ Engine ก่อน'); return
        if QMessageBox.question(self, 'ส่งไฟล์ตั้งค่า Peanuts', f'ส่ง prod.keys และ Firmware ของคุณไปเครื่อง {serial}\nเก็บใน /sdcard/AndroidPortStudio/Setup เพื่อเลือกนำเข้าใน Peanuts\nไม่ส่งขึ้น GitHub หรือรวมในชุดโปรแกรม\nดำเนินการหรือไม่?') == QMessageBox.Yes:
            self.run(['peanuts', 'setup-files', '--device', serial, '--keys', self.keys.text(), '--firmware', self.peanuts_firmware.text()], 'peanuts')

    def peanuts_job(self, action):
        try:
            serial = self.devices.currentData()
            if not serial: raise ValueError('ค้นหาและเลือกอุปกรณ์ Android ก่อน')
            args = ['peanuts', action, '--device', serial]
            if self.peanuts_plan: args += ['--plan', self.peanuts_plan['plan']]
            if action in ('send', 'build', 'hybrid-send', 'hybrid-prepare'):
                if not self.peanuts_plan: raise ValueError('เตรียมอินพุต Peanuts ก่อน')
                if not self.peanuts_plan['compatibility']['supported'] and not self.peanuts_untested.isChecked():
                    raise ValueError('เวอร์ชันไม่ตรงโปรไฟล์ กรุณาอ่านรายงานและยอมรับโหมดทดลองก่อน')
                if action in ('send', 'hybrid-send') and QMessageBox.question(self, 'ส่งข้อมูล Peanuts', f'เครื่อง {serial}\nโครงการ {self.peanuts_plan["name"]} • {action}\nส่งไปโฟลเดอร์เฉพาะของ Engine โดยเก็บไฟล์เดิมไว้?') != QMessageBox.Yes: return
            if self.peanuts_untested.isChecked(): args += ['--allow-untested']
            self.run(args, 'peanuts')
        except Exception as exc: self.error(str(exc))

    def settings(self): return {'engine': self.engine.text().strip(), 'keys': self.keys.text().strip(), 'peanuts_firmware': self.peanuts_firmware.text().strip()}

    def load(self):
        try:
            state = json.loads(STATE.read_text(encoding='utf-8'))
            self.engine.setText(state['settings']['engine']); self.keys.setText(state['settings']['keys'])
            self.peanuts_firmware.setText(state['settings'].get('peanuts_firmware', ''))
            self.projects = state.get('projects', [])
        except (OSError, ValueError, KeyError): pass
        self.refresh_library()

    def save(self):
        payload = {'settings': self.settings(), 'projects': self.projects}
        tmp = STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8'); os.replace(tmp, STATE)
        self.status.setText('บันทึกตั้งค่าแล้ว')

    def refresh_library(self):
        self.library.clear()
        for p in self.projects: self.library.addItem(p['name'] + '\n' + p['folder'])

    def add_game(self):
        path = QFileDialog.getExistingDirectory(self, 'เลือกโฟลเดอร์เกม', r'C:\Port_Game\Game')
        if not path: return
        if not any(p['folder'] == path for p in self.projects): self.projects.append({'name': Path(path).name, 'folder': path})
        self.save(); self.refresh_library(); self.library.setCurrentRow(next(i for i,p in enumerate(self.projects) if p['folder'] == path)); self.open_project()

    def open_project(self, *_):
        n = self.library.currentRow()
        if n < 0: return
        p = self.projects[n]; self.folder.setText(p['folder']); self.game_name.setText(p['name'])
        self.info = self.staged = self.inspected_signature = None; self.result = p.get('result')
        self.peanuts_plan = p.get('peanuts_plan'); self.engine_choice.setCurrentIndex(p.get('engine_choice', 0))
        self.show_peanuts_plan()
        self.output_label.setText(json.dumps(self.result, ensure_ascii=False, indent=2) if self.result else 'ยังไม่มีผลลัพธ์ Build')
        self.metadata.setText('ยังไม่ได้ตรวจข้อมูลเกม'); self.rescan(); self.nav.setCurrentRow(1)

    def rescan(self):
        try:
            self.rows = b.scan(self.folder.text()); self.table.setRowCount(len(self.rows))
            for n, row in enumerate(self.rows):
                check = QTableWidgetItem(); check.setCheckState(Qt.Checked); self.table.setItem(n, 0, check)
                self.table.setItem(n, 1, QTableWidgetItem(row['name'])); self.table.setItem(n, 2, QTableWidgetItem(f'{row["size"] / 2**30:.2f} GB'))
            self.info = None; self.status.setText(f'พบ {len(self.rows)} ไฟล์ เลือกเฉพาะ Base / Update / DLC ชุดที่จะ Build')
        except Exception as e: self.error(str(e))

    def selected(self): return [r for n,r in enumerate(self.rows) if self.table.item(n, 0).checkState() == Qt.Checked]

    def inspect_game(self):
        if self.busy(): return
        try:
            selected = self.selected()
            self.staged = b.stage(self.engine.text(), self.project_id(), selected)
            self.inspected_signature = b.signature(selected)
            self.run(['studio-inspect', str(self.staged), '--json', '-k', self.keys.text()], 'inspect')
        except Exception as e: self.error(str(e))

    def project_id(self):
        import hashlib
        return b.safe_name(self.game_name.text()) + '-' + hashlib.sha256(self.folder.text().encode()).hexdigest()[:8]

    def build_game(self):
        if self.engine_choice.currentIndex() == 1:
            self.nav.setCurrentRow(5); return
        try:
            if not self.info or not self.staged: raise ValueError('ตรวจข้อมูลเกมในหน้าเตรียมเกมก่อน')
            if self.inspected_signature != b.signature(self.selected()): raise ValueError('รายการไฟล์เปลี่ยน กรุณาตรวจข้อมูลใหม่')
            if not self.info.get('supported') and not self.experimental.isChecked():
                raise ValueError('เกมนี้ยังไม่มีโปรไฟล์ Android ที่รองรับ\nเลือก “อนุญาตโหมดทดลอง” เพื่อให้ nx2arm วิเคราะห์และลองสร้างโปรไฟล์\nโหมดทดลองไม่รับประกันว่า Build สำเร็จหรือเล่นได้')
            if any(u.get('version') is None for u in self.info.get('updates', [])) and not self.experimental.isChecked():
                raise ValueError('มี Update ที่ยังระบุ version ไม่ได้ upstream จะคาดเดาจากโปรไฟล์\nเพิ่ม [vเลขเวอร์ชันแพ็กเกจที่ตรวจยืนยันแล้ว] ในชื่อไฟล์ แล้วสแกนใหม่ หรืออนุญาตโหมดทดลอง')
            b.stage(self.engine.text(), self.project_id(), self.selected())
            import shutil
            required_space = max(20 * 2**30, sum(r['size'] for r in self.selected()) * 2)
            free = shutil.disk_usage(self.engine.text()).free
            if free < required_space:
                raise ValueError(f'พื้นที่ว่างไม่พอสำหรับ Build: เหลือ {free / 2**30:.1f} GB ควรมีอย่างน้อย {required_space / 2**30:.1f} GB\nย้าย Engine และไฟล์เกมไปไดรฟ์ที่มีพื้นที่เพียงพอ แล้วตรวจข้อมูลใหม่')
            if not self.info.get('supported') and not self.experimental.isChecked(): raise ValueError(self.info.get('reason') or 'เกมนี้ยังไม่รองรับ ต้องอนุญาตโหมดทดลองก่อน')
            out = self.staged.parent / 'output'; out.mkdir(exist_ok=True)
            args = ['port', str(self.staged), '-k', self.keys.text(), '-o', str(out), '--app-name', self.game_name.text(), '--language', self.language.currentText(), '--jobs', str(self.jobs.value()), '--progress', 'json']
            if self.experimental.isChecked(): args.append('--experimental')
            if self.devices.currentData(): args.extend(['--device', self.devices.currentData()])
            self.run(args, 'build'); self.nav.setCurrentRow(2)
        except Exception as e: self.error(str(e))

    def setup_engine(self):
        engine = self.engine.text().strip()
        self.run(None, 'engine', lambda: b.install_engine(engine))

    def setup_tools(self):
        answer = QMessageBox.question(self, 'ติดตั้ง Build toolchains', 'ดาวน์โหลด NDK, .NET SDK และ ADB ตามที่ขาด (ประมาณ 1 GB และพื้นที่แตกไฟล์หลาย GB)\nการติดตั้งยอมรับ license ของ Google / Microsoft ตามรายการ upstream\nต้องการติดตั้งหรือไม่?')
        if answer == QMessageBox.Yes: self.run(['tools', '--download', '--progress', 'json'], 'tools')

    def choose_keys(self):
        name, _ = QFileDialog.getOpenFileName(self, 'เลือก prod.keys', self.keys.text(), 'Keys (*.keys);;All files (*)')
        if name: self.keys.setText(name); self.save()

    def busy(self):
        if self.worker and self.worker.isRunning(): self.error('กำลังทำงานอยู่ กรุณารอหรือหยุดงานก่อน'); return True
        return False

    def run(self, args, kind, action=None):
        if self.busy(): return
        self.save(); self.kind = kind; self.pending_result = None; self.progress.setRange(0, 0); self.stop.setEnabled(True)
        self.status.setText('กำลังทำงาน: ' + kind); self.log.appendPlainText('\n▶ ' + kind)
        for page_index in (0, 1, 3, 4, 5): self.pages.widget(page_index).setEnabled(False)
        self.build_btn.setEnabled(False)
        self.worker = Worker(self.settings(), args, action); self.worker.line.connect(self.on_line); self.worker.completed.connect(self.on_complete); self.worker.start()

    def on_line(self, line):
        try:
            ev = json.loads(line)
            if isinstance(ev, dict):
                if ev.get('ev') == 'result': self.pending_result = ev
                if ev.get('apk') and ev.get('data'): self.pending_result = ev
                if ev.get('ev') == 'peanuts_result': self.pending_result = ev['result']
                msg = ev.get('msg') or ev.get('summary') or ev.get('name') or ''
                if msg: self.status.setText(str(msg)[:250])
                if ev.get('ev') == 'progress':
                    frac = ev.get('frac')
                    if isinstance(frac, (int, float)): self.progress.setRange(0, 1000); self.progress.setValue(int(max(0, min(1, frac)) * 1000))
        except ValueError: pass
        self.log.appendPlainText(line)
        if self.kind == 'peanuts': self.peanuts_log.appendPlainText(line)

    def on_complete(self, res):
        self.progress.setRange(0, 100); self.progress.setValue(100 if res['code'] == 0 else 0); self.stop.setEnabled(False)
        for page_index in (0, 1, 3, 4, 5): self.pages.widget(page_index).setEnabled(True)
        self.build_btn.setEnabled(True)
        try:
            if res.get('cancelled'): self.status.setText('หยุดงานแล้ว • เก็บไฟล์เดิมและบันทึกไว้'); return
            if res.get('error'): raise ValueError(res['error'])
            text = res['text']
            if self.kind in ('doctor', 'profiles', 'inspect', 'devices'):
                data = b.parse_json(text)
                self.diagnostics.setPlainText(json.dumps(data, ensure_ascii=False, indent=2))
                if self.kind == 'inspect':
                    if data.get('error'): raise ValueError(data['error'])
                    self.info = data
                    android = data.get('android') or {}
                    from peanuts_bridge import check_version, load_plan
                    versions = [u['version'] for u in data.get('updates', []) if u.get('version')]
                    actual_version = max(versions, key=lambda v: int(v[1:])) if versions else 'v0'
                    peanut = check_version(data['title_id'], actual_version)
                    self.metadata.setText(f'Title ID: {data.get("title_id")} • {actual_version} • DLC {len(data.get("dlc", []))}\nnx2arm: {android.get("status", "ไม่มีโปรไฟล์ Android")} • Tested: {android.get("tested", "—")}\nPeanuts: {"เวอร์ชันตรงโปรไฟล์" if peanut["supported"] else peanut["reason"]} • Tested: {", ".join(peanut["tested"]) or "—"}')
                    planfile = Path(self.engine.text()).resolve().parent / 'PeanutsStudio' / data['title_id'] / b.signature(self.selected()) / 'peanuts-plan.json'
                    if planfile.is_file():
                        self.peanuts_plan = load_plan(planfile); self.show_peanuts_plan()
                elif self.kind == 'devices':
                    self.devices.clear()
                    for d in data:
                        self.devices.addItem(f'{d["serial"]} • {d["state"]} • {d.get("info", "")}', d['serial'] if d['state'] == 'device' else '')
                if res['code'] != 0 and self.kind != 'inspect': self.status.setText('ตรวจเสร็จ พบรายการที่ต้องแก้ไข ดูหน้า Engine'); return
            elif res['code'] != 0:
                raise ValueError(b.failure_message(text, res['code'], res.get('log', '')))
            elif self.kind == 'build':
                if not self.pending_result: raise ValueError('ไม่พบ final result จาก Engine ดูบันทึกก่อนยืนยัน Build')
                self.result = b.verify_result(self.pending_result)
                self.output_label.setText('APK: ' + self.result['apk'] + '\nData/DLC: ' + self.result['data'])
                for p in self.projects:
                    if p['folder'] == self.folder.text(): p['result'] = self.result
                self.save()
            elif self.kind == 'engine': self.diagnostics.setPlainText(str(res.get('action')))
            elif self.kind == 'peanuts':
                if self.pending_result is None: raise ValueError('Peanuts ไม่ส่งผลลัพธ์ ดูบันทึกงาน')
                result = self.pending_result
                if result.get('engine') == 'peanuts' and result.get('plan'):
                    self.peanuts_plan = result
                    for project in self.projects:
                        if project['folder'] == self.folder.text():
                            project['peanuts_plan'] = result; project['engine_choice'] = self.engine_choice.currentIndex()
                    self.show_peanuts_plan()
                    self.save()
                self.peanuts_log.appendPlainText(json.dumps(result, ensure_ascii=False, indent=2))
                if result.get('status') == 'manual_pack_import_required':
                    QMessageBox.information(self, 'นำเข้าแพ็กใน Peanuts', result['message'])
                elif result.get('status') == 'android_prepare_requested':
                    self.peanuts_summary.setText(result['message'] + '\nรอผลบน Android แล้วกดตรวจสถานะ / รายงาน • ยังไม่ใช่ผล Build เสร็จ')
                elif result.get('status') == 'export_complete':
                    self.peanuts_plan['export_output'] = result['output']
                    for project in self.projects:
                        if project['folder'] == self.folder.text(): project['peanuts_plan'] = self.peanuts_plan
                    self.save()
                    self.peanuts_summary.setText(result['message'] + '\n' + result['output'])
                    QDesktopServices.openUrl(QUrl.fromLocalFile(result['output']))
                if isinstance(result.get('app'), dict):
                    app = result['app']; build = result.get('build') or {}
                    self.peanuts_summary.setText(f'Peanuts {app.get("version", "")} • Keys: {"พร้อม" if app.get("keys") else "ยังไม่พร้อม"} • Firmware: {"พร้อม" if app.get("firmware") else "ยังไม่พร้อม"}\nBuild: {build.get("step", "—")} {build.get("percent", "")} %\n{build.get("error") or build.get("detail") or ""}')
            self.status.setText('เสร็จแล้ว: ' + self.kind + (' • ' + res['log'] if res.get('log') else ''))
        except Exception as e: self.error(str(e))

    def install_apk(self):
        try:
            if not self.result: raise ValueError('เลือกเกมที่ Build สำเร็จก่อน')
            result = b.verify_result(self.result)
            serial = self.devices.currentData()
            args = b.install_args(result, serial)
            size = sum(p.stat().st_size for p in Path(result['data']).rglob('*') if p.is_file()) + Path(result['apk']).stat().st_size
            if QMessageBox.question(self, 'ยืนยันติดตั้งบน Android', f'อุปกรณ์: {serial}\nPackage: {result.get("package", "ดู APK")}\nAPK + Data: {size / 2**30:.2f} GB\nติดตั้งโดยไม่ถอนแอปหรือแทน signer อัตโนมัติ?') == QMessageBox.Yes:
                self.run(args, 'install'); self.nav.setCurrentRow(2)
        except Exception as e: self.error(str(e))

    def open_output(self):
        if self.result: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.result['apk']).parent)))
        elif self.staged: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.staged.parent)))
        else: self.error('ยังไม่มีผลลัพธ์ของเกมที่เลือก')

    def cancel(self):
        if self.worker and self.worker.isRunning(): self.status.setText('กำลังหยุดงานและ subprocess ของงานนี้'); self.worker.cancel()

    def error(self, message):
        self.status.setText(message.split('\n')[0]); QMessageBox.warning(self, 'Android Port Studio', message)

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, 'งานยังทำงานอยู่', 'กดหยุดงานและรอให้สิ้นสุดก่อนปิดโปรแกรม'); event.ignore(); return
        self.save(); event.accept()


def icon():
    pix = QPixmap(64, 64); pix.fill(Qt.transparent); painter = QPainter(pix); painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor('#168777')); painter.setPen(Qt.NoPen); painter.drawRoundedRect(0, 0, 64, 64, 15, 15)
    painter.setPen(QColor('white')); painter.setFont(QFont('Segoe UI', 32, QFont.Bold)); painter.drawText(pix.rect(), Qt.AlignCenter, 'A'); painter.end(); return QIcon(pix)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--screenshot'); parser.add_argument('--page', type=int, default=0); args = parser.parse_args()
    app = QApplication(sys.argv)
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for filename in ('segoeui.ttf', 'segoeuib.ttf', 'LeelawUI.ttf', 'LeelaUIb.ttf', 'seguisym.ttf', 'consola.ttf'):
        if (fonts / filename).is_file(): QFontDatabase.addApplicationFont(str(fonts / filename))
    app.setFont(QFont('Segoe UI', 10))
    lock = QLockFile(str(APP_DIR / 'studio.lock')); lock.setStaleLockTime(30000)
    if not args.screenshot and not lock.tryLock(0): sys.exit(0)
    window = Window(); window.nav.setCurrentRow(args.page); window.show()
    if args.screenshot:
        def capture(): window.grab().save(args.screenshot); app.quit()
        QTimer.singleShot(800, capture)
    sys.exit(app.exec())
