"""Unified Android Port workspace page embedded inside PortGameStudio."""
import hashlib
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHeaderView, QLineEdit,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import android_bridge, core
from .theme import box, button, hrow, label, table


class AndroidWorkspaceWidget(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.rows = []
        self.info = None
        self.staged = None
        self.inspected_signature = None
        self.last_result = None
        self._build_ui()
        self._load_settings()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 12)
        layout.setSpacing(16)
        layout.addWidget(label("Android Port Workspace", "PageTitle"))
        layout.addWidget(label("รองรับ nx2arm (APK + Data) และ Peanuts (PC + Android) • ใช้ Job Log และ SQLite ร่วมกับ iOS", "Muted"))

        cfg_card, cl = box(margins=18)
        self.engine_combo = QComboBox()
        self.engine_combo.addItem("nx2arm • Build APK + Data", "nx2arm")
        self.engine_combo.addItem("Peanuts • PC + Android / Launcher", "peanuts")
        self.engine_combo.currentIndexChanged.connect(self._save_settings)
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(220)
        cl.addLayout(hrow(label("Engine", "Tiny"), self.engine_combo, label("อุปกรณ์ ADB", "Tiny"), self.device_combo, button("ค้นหา ADB", self.refresh_devices)))

        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("เลือกโฟลเดอร์เกม Switch (NSP / XCI / NSZ / XCZ)")
        self.folder_edit.editingFinished.connect(self._save_settings)
        cl.addLayout(hrow(label("โฟลเดอร์เกม", "Tiny"), self.folder_edit, button("เลือก…", self.choose_folder)))

        self.android_engine_edit = QLineEdit()
        self.android_engine_edit.setPlaceholderText("พาธ nx2arm engine (ต้องอยู่ไดรฟ์เดียวกับเกม)")
        self.android_engine_edit.editingFinished.connect(self._save_settings)
        cl.addLayout(hrow(label("nx2arm Engine", "Tiny"), self.android_engine_edit, button("ตรวจเครื่องมือ", self.run_doctor)))

        self.firmware_edit = QLineEdit()
        self.firmware_edit.setPlaceholderText("Peanuts Firmware (โฟลเดอร์ NCA หรือ ZIP — ถ้าใช้ Peanuts)")
        self.firmware_edit.editingFinished.connect(self._save_settings)
        cl.addLayout(hrow(label("Firmware", "Tiny"), self.firmware_edit, button("เลือก…", self.choose_firmware)))
        layout.addWidget(cfg_card)

        self.files_table = table(["ใช้", "ชื่อไฟล์", "ขนาด"])
        self.files_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.files_table, 1)

        self.meta_label = label("เลือกโฟลเดอร์เกมแล้วกด 1. สแกนไฟล์ • ใช้ hardlink ไม่แก้ไฟล์ต้นฉบับ", "Muted", True)
        layout.addWidget(self.meta_label)

        self.experimental_chk = QCheckBox("อนุญาตโหมดทดลอง (Experimental) เมื่อเวอร์ชันหรือโปรไฟล์ยังไม่รองรับอย่างเป็นทางการ")
        layout.addWidget(self.experimental_chk)

        self.scan_btn = button("1. สแกนไฟล์", self.scan_files)
        self.inspect_btn = button("2. ตรวจข้อมูล (Inspect)", self.inspect_game)
        self.build_btn = button("3. Build Android", self.build_android, True)
        self.install_btn = button("ติดตั้งลงอุปกรณ์", self.install_android)
        layout.addLayout(hrow(self.scan_btn, self.inspect_btn, self.install_btn, None, self.build_btn))

    def _load_settings(self):
        defaults = android_bridge.default_settings(self.window.store.root, self.window.keys_path())
        self.folder_edit.setText(self.window.store.get("android:last_folder", ""))
        self.android_engine_edit.setText(self.window.store.get("android:engine", defaults["engine"]))
        self.firmware_edit.setText(self.window.store.get("android:firmware", ""))
        saved_mode = self.window.store.get("android:engine_mode", "nx2arm")
        idx = self.engine_combo.findData(saved_mode)
        if idx >= 0:
            self.engine_combo.setCurrentIndex(idx)

    def _save_settings(self, *_):
        self.window.store.set("android:last_folder", self.folder_edit.text().strip())
        self.window.store.set("android:engine", self.android_engine_edit.text().strip())
        self.window.store.set("android:firmware", self.firmware_edit.text().strip())
        self.window.store.set("android:engine_mode", self.engine_combo.currentData())

    def _settings(self):
        self._save_settings()
        return dict(
            engine=self.android_engine_edit.text().strip(),
            keys=self.window.keys_path(),
            peanuts_firmware=self.firmware_edit.text().strip(),
        )

    def _project_id(self):
        folder = self.folder_edit.text().strip()
        name = re.sub(r"[^\w-]+", "-", Path(folder).name).strip("-")[:64] or "Game"
        return name + "-" + hashlib.sha256(folder.encode("utf-8")).hexdigest()[:8]

    def _selected_rows(self):
        selected = []
        for idx, row in enumerate(self.rows):
            item = self.files_table.item(idx, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                selected.append(row)
        return selected

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์เกม Android", str(self.window.store.root / "Game"))
        if folder:
            self.folder_edit.setText(folder)
            self._save_settings()
            self.scan_files()

    def choose_firmware(self):
        folder = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์ Firmware NCA", str(self.window.store.root))
        if folder:
            self.firmware_edit.setText(folder)
            self._save_settings()

    def scan_files(self):
        folder = self.folder_edit.text().strip()
        if not folder:
            return self.window.status.setText("กรุณาเลือกโฟลเดอร์เกมก่อน")
        try:
            self.rows = android_bridge.scan_folder(self.window.store.root, folder)
        except Exception as exc:
            return self.window.error(str(exc))
        self.files_table.setRowCount(len(self.rows))
        for i, row in enumerate(self.rows):
            chk = QTableWidgetItem("")
            chk.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            chk.setCheckState(Qt.CheckState.Checked)
            self.files_table.setItem(i, 0, chk)
            self.files_table.setItem(i, 1, QTableWidgetItem(row["name"]))
            self.files_table.setItem(i, 2, QTableWidgetItem(core.size_text(row["size"])))
        self.info = None
        self.staged = None
        self.inspected_signature = None
        self.meta_label.setText(f"พบ {len(self.rows)} ไฟล์ • กด 2. ตรวจข้อมูล (Inspect) เพื่ออ่าน CNMT")
        self.window.status.setText(f"Android: สแกนพบ {len(self.rows)} ไฟล์")

    def refresh_devices(self):
        root, settings = self.window.store.root, self._settings()

        def done(res):
            data = android_bridge.parse_json(root, res["output"])
            self.device_combo.clear()
            for dev in data:
                self.device_combo.addItem(
                    f"{dev['serial']} • {dev['state']} • {dev.get('info', '')}",
                    dev["serial"] if dev.get("state") == "device" else "",
                )
            self.window.status.setText(f"พบอุปกรณ์ ADB {len(data)} เครื่อง")

        self.window.start("ค้นหาอุปกรณ์ Android", lambda ctx: android_bridge.run_android_action(root, settings, ["devices", "--json"], ctx), done)

    def run_doctor(self):
        root, settings = self.window.store.root, self._settings()

        def done(res):
            self.meta_label.setText("ตรวจเครื่องมือ Android เสร็จสิ้น • ดูผลในหน้ารายงานผล")
            self.window.status.setText("ตรวจเครื่องมือ Android สำเร็จ")

        self.window.start("ตรวจเครื่องมือ Android", lambda ctx: android_bridge.run_android_action(root, settings, ["doctor", "--json", "-k", settings["keys"]], ctx), done)

    def inspect_game(self):
        selected = self._selected_rows()
        if not selected:
            return self.window.status.setText("เลือกไฟล์ Base / Update / DLC ก่อน")
        root, settings = self.window.store.root, self._settings()
        try:
            staged = android_bridge.stage_selected(root, settings["engine"], self._project_id(), selected)
            sig = android_bridge.signature(root, selected)
        except Exception as exc:
            return self.window.error(str(exc))

        def done(res):
            data = android_bridge.parse_json(root, res["output"])
            if data.get("error"):
                raise ValueError(data["error"])
            self.info = data
            self.staged = staged
            self.inspected_signature = sig
            android = data.get("android") or {}
            self.meta_label.setText(
                f"Title ID: {data.get('title_id')} • DLC: {len(data.get('dlc', []))} • "
                f"nx2arm: {android.get('status', 'ไม่มีโปรไฟล์')}"
            )

        self.window.start("ตรวจข้อมูลเกม Android", lambda ctx: android_bridge.run_android_action(root, settings, ["studio-inspect", str(staged), "--json", "-k", settings["keys"]], ctx), done)

    def build_android(self):
        selected = self._selected_rows()
        if not self.info or not self.staged or self.inspected_signature != android_bridge.signature(self.window.store.root, selected):
            return self.window.status.setText("กรุณากด 2. ตรวจข้อมูล (Inspect) ให้ตรงกับไฟล์ที่เลือกก่อน")
        root, settings = self.window.store.root, self._settings()
        if self.engine_combo.currentData() == "peanuts":
            args = ["peanuts", "plan", "--staged", str(self.staged), "--name", Path(self.folder_edit.text().strip()).name]
            return self.window.start("เตรียมแพ็ก Peanuts", lambda ctx: android_bridge.run_android_action(root, settings, args, ctx))
        out = self.staged.parent / "output"
        out.mkdir(exist_ok=True)
        args = ["port", str(self.staged), "-k", settings["keys"], "-o", str(out), "--app-name", Path(self.folder_edit.text().strip()).name, "--progress", "json"]
        if self.experimental_chk.isChecked():
            args.append("--experimental")
        if self.device_combo.currentData():
            args.extend(["--device", self.device_combo.currentData()])

        def done(res):
            if res.get("result"):
                self.last_result = android_bridge.verify_result(root, res["result"])
                self.meta_label.setText(f"APK: {self.last_result['apk']} • Data: {self.last_result['data']}")

        self.window.start("Build Android APK", lambda ctx: android_bridge.run_android_action(root, settings, args, ctx), done)

    def install_android(self):
        if not self.last_result:
            return self.window.status.setText("กรุณา Build Android APK ให้สำเร็จก่อน")
        serial = self.device_combo.currentData()
        if not serial:
            return self.window.status.setText("ค้นหาและเลือกอุปกรณ์ ADB ก่อน")
        root, settings = self.window.store.root, self._settings()
        args = ["install", self.last_result["data"], "--apk", self.last_result["apk"], "--device", serial, "--progress", "json"]
        self.window.start("ติดตั้ง APK ลงอุปกรณ์", lambda ctx: android_bridge.run_android_action(root, settings, args, ctx))
