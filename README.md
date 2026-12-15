# Port_Game — พอร์ตเกมลง iOS ด้วย nxnative

คู่มือนี้ใช้สำหรับเตรียมเกม Build IPA ลง iPhone/iPad และแยกไฟล์เป็น **IPA**, **Data + DLC** และ **Mod TH** ชุดอ้างอิงที่ทดสอบบน iPhone คือ **Digimon Story Time Stranger 1.2.1** การรองรับเกมอื่นขึ้นกับโปรไฟล์เกม รุ่นอัปเดต และผลทดสอบบนเครื่องจริง

> **เริ่มทุกเกมด้วยบิลด์ปกติ** พอร์ตเกม ตรวจอัปเดตและ DLC และทำม็อดภาษาไทยตามที่ขอได้เลย งานสูตรเป็นตัวเลือก ให้รอผู้ใช้ยืนยันอย่างชัดเจนสำหรับ **เกมนั้นและสูตรที่ต้องการ** ก่อนเริ่มทำสูตรหรือเปิดตัวเลือก Build สูตร การยืนยันสำหรับ Digimon 1.2.1 ใช้กับงานสูตรของเกมรุ่นนั้นเท่านั้น

## ภาพรวมแอป Desktop และระบบ CI/CD ปัจจุบัน

- **Port Game Studio** ([PortGameStudio/main.py](PortGameStudio/main.py)): แอปหลักบน Windows รวมโหมด **iOS** (GitHub Actions / WSM / NX2Apple) และ **Android** (`nx2arm` / `Peanuts`) ในโปรแกรมเดียว พร้อมปุ่มตรวจความสมบูรณ์ `.nsp` (PFS0/NCA SHA-256), Buffered Worker Logging, Concurrent Remote Poller และ **Storage & Cache Manager** ในหน้า Settings
- **การสร้างแพ็กเกจ Release**: สั่งรัน `PortGameStudio/build.ps1 -PackageZip` หรือ `AndroidPortStudio/build.ps1 -PackageZip` เพื่อส่งออกไฟล์ไปยัง `Releases/` นอกซอร์สโค้ดพร้อมไฟล์ `.sha256`
- **การคุมเวอร์ชันและ CI**: [versions.json](versions.json) เป็น Single Source of Truth สำหรับเวอร์ชันเอนจินทั้งหมด, ทดสอบอัตโนมัติทุก push/PR ผ่าน [CI Unit Tests](.github/workflows/ci-tests.yml), และใช้ Reusable Workflow [reusable-ios-studio-build.yml](.github/workflows/reusable-ios-studio-build.yml) สำหรับงาน Build iOS กลาง

## 1. เตรียมไฟล์และระบุรุ่นเกม

1. เตรียมไฟล์เกมที่คุณมีสิทธิ์ใช้ ตัวอัปเดต และ DLC ที่ต้องการ เก็บต้นฉบับไว้ใน `Game/` และใช้ `Workspace/` สำหรับไฟล์ที่แตกจากแพ็กเกจ เก็บไฟล์กุญแจ ใบเซ็น และข้อมูลเซฟไว้ในเครื่อง
2. จดชื่อเกม **Title ID**, เวอร์ชันที่แสดง, รหัสแพ็กเกจของอัปเดต และ commit ของ nxnative ถ้าทำม็อดหรือสูตรที่อิงตำแหน่งในตัวเกม ให้จด **Build ID** ของ executable ด้วย
3. ตรวจโปรไฟล์ของเกมใน nxnative และทดสอบ toolchain ผ่าน **Actions → Check nxnative iOS build** ตามต้องการ งานนี้ใช้ข้อมูลจำลองเพื่อเช็กการคอมไพล์และลิงก์ สำหรับเกมอื่นให้ใช้โปรไฟล์ของเกมนั้นและทดสอบบน iPhone/iPad จริง
4. เตรียม ExeFS ของอัปเดตที่เลือก ข้อมูล RomFS ที่รวมอัปเดตแล้ว ข้อมูลไอคอน และ Metal shaders ที่เกมกับ DLC ใช้ จดรายการ DLC แยกตามหมายเลข add-on แล้วแพ็กไฟล์ข้อมูลแต่ละรายการเป็น `aoc/<หมายเลข>.img` สำหรับชุดที่ส่ง DLC แยก

`Local_Assets/`, `Game/`, `Workspace/` และ `Output_IPA/` เป็นโฟลเดอร์ local ที่ Git ข้าม ส่วนไฟล์ที่ Runner ต้องใช้ให้เก็บในช่องทางส่วนตัวของโปรเจกต์ตาม workflow ปัจจุบัน [คู่มือการเตรียมแพ็กเกจของ nxnative](https://github.com/seedds/nxnative/blob/2f959ede5f1e08f10fe214e2e61933a051bdd515/docs/development.md)

## 2. Build IPA ปกติด้วย GitHub Actions

สำหรับ **Time Stranger 1.2.1** ให้ใช้ workflow [Build Time Stranger IPA from thin inputs](.github/workflows/build-nxnative-thin.yml) ซึ่งใช้ Runner `xcode-27`, Xcode 27.2 และ nxnative commit `2f959ede5f1e08f10fe214e2e61933a051bdd515` IPA ชุดนี้กำหนดขั้นต่ำ **iOS/iPadOS 26.0** และต้องทดสอบกับอุปกรณ์ที่รองรับการรันเกม

1. ตรวจว่า workflow อยู่บน branch ที่จะรัน และ Private Release `time-stranger-inputs-v196608-dlc` มี `TimeStranger-1.2.1-dlc-build-inputs.zip` กับ `control.nacp` ตามที่สคริปต์คาดไว้
2. เปิด **Actions → Build Time Stranger IPA from thin inputs → Run workflow** แล้วใช้ค่าเริ่มต้น `cheat_menu=false` สำหรับบิลด์ปกติ
3. Runner ตรวจ SHA-256 ของอินพุต เตรียม executable และ shader คอมไพล์ไอคอน และแพ็กเป็น `TimeStranger-1.2.1-icon-dlc-unsigned.ipa` สคริปต์ตรวจไอคอน ชุด shader และตัวระบุ RomFS ก่อนอัปโหลด
4. ดาวน์โหลด IPA จาก **Artifacts** ไปเก็บไว้ใน `Output_IPA/` แล้วเซ็นและติดตั้งด้วยชุดใบเซ็นของอุปกรณ์

กด Run จาก GitHub CLI ได้ด้วยคำสั่งนี้เมื่ออยู่ใน repository และล็อกอินแล้ว

```powershell
gh workflow run build-nxnative-thin.yml -f cheat_menu=false
```

workflow นี้กำหนด Title ID `010062E01FE0C000`, อัปเดต `v196608` และค่าแฮชเฉพาะ Time Stranger 1.2.1 สำหรับเกมอื่น ให้เตรียมอินพุตและโปรไฟล์ของเกมนั้น แล้วใช้ workflow สำหรับเกมนั้นหรือเริ่มจากคำสั่งของ nxnative บน Mac ที่ตั้งค่า toolchain แล้ว

```bash
python3 nxnative/scripts/build_ipa_from_nsp.py "$GAME_INPUT_DIR" \
  --platform ios --title-id "$TITLE_ID" --package "$PACKAGE" \
  --romfs separate --shader-files --work-dir "$WORK_DIR" -o "$OUTPUT_IPA"
```

กำหนดตัวแปรให้ตรงกับชื่อเกมและตำแหน่งไฟล์ก่อนรัน `--romfs separate` แยก RomFS ออกจาก IPA ส่วน DLC ขึ้นกับวิธีแพ็กของแต่ละบิลด์ ใน workflow Time Stranger ข้างต้น เราแยก DLC ออกด้วยและส่งเป็นโฟลเดอร์ `aoc` ต่างหาก [คู่มือ Build และส่ง RomFS ของ nxnative](https://github.com/seedds/nxnative/blob/2f959ede5f1e08f10fe214e2e61933a051bdd515/docs/development.md#quick-reinstalls)

### แผนสำรองเมื่อ GitHub Actions ติด Billing

เตรียม RomFS และอินพุตขนาดเล็กบน Windows แล้วรันขั้นตอน Xcode และ Metal โดยตรงบน **Mac Apple Silicon** เครื่อง Windows ของโปรเจกต์ใช้ Intel x64 จึงจัดสรร CPU หรือ RAM ให้ VMware Workstation เพื่อทดแทน Mac ในขั้นตอนนี้ไม่ได้ [ข้อกำหนดของ nxnative](https://github.com/seedds/nxnative/blob/2f959ede5f1e08f10fe214e2e61933a051bdd515/README.md#requirements) · [ข้อกำหนด VMware Workstation](https://knowledge.broadcom.com/external/article/315616)

1. สำหรับ **One Piece Pirate Warriors 4 1.8.7** ใช้ `Output_IPA/OnePiecePW4-1.8.7-Mac-build-kit.zip` จากเครื่องนี้ แล้วย้ายไปแตกบน Mac ที่มี macOS 26.6 ขึ้นไปและ Xcode 27.2 ชุดนี้มีอินพุต Build กับสคริปต์ ส่วน RomFS, DLC และใบเซ็นอยู่ในเครื่องเดิม [ข้อกำหนด Xcode 27.2](https://developer.apple.com/documentation/xcode-release-notes/xcode-27_2-release-notes)
2. เปิด Xcode 27.2 ให้ตั้งค่าครั้งแรกเสร็จ แล้วติดตั้ง Homebrew แบบ Apple Silicon ก่อนใช้สคริปต์ สคริปต์ตรวจ iOS SDK และ Metal Toolchain ติดตั้งแพ็กเกจที่ใช้ Build และดึง nxnative ตาม commit ที่กำหนด
3. เปิด Terminal ในโฟลเดอร์ที่แตก ZIP แล้วรันคำสั่งด้านล่าง เมื่อผ่านการตรวจแพ็กเกจแล้ว IPA แบบ unsigned จะอยู่ใน `~/PortGame-Mac/attempts/pw4-*/verified/` แต่ละรอบเก็บ `build.log` แยก และใช้ cache การคอมไพล์ Metal ร่วมกันจาก `~/PortGame-Mac/metal-cache/`
4. ย้าย IPA ที่ตรวจผ่านกลับมาเซ็นและทดสอบบน iPhone/iPad ชุด Build สำรองนี้สร้าง **รุ่นปกติของ One Piece 1.8.7** สำหรับทดสอบความเสถียร

```bash
bash build_one_piece_mac.sh
```

## 3. ติดตั้ง IPA, Data, DLC และ Mod TH

1. เซ็น IPA และติดตั้งด้วยใบเซ็นที่ใช้กับ iPhone/iPad เครื่องนั้น สำหรับการอัปเดตแอปเดิม ให้สำรองเซฟ ใช้ทีมเซ็นและ Bundle ID เดิม แล้วติดตั้งทับ เปิดแอปครั้งแรกเพื่อให้มีโฟลเดอร์ Documents
2. บน Windows ใช้ **Apple Devices → เลือกอุปกรณ์ → Files → แอปเกม** ผ่าน USB หรือคัดลอกผ่านแอป **ไฟล์ → บน iPhone/iPad ของฉัน → แอปเกม** วาง `RomFS.img` ที่ตรงกับ IPA ไว้ในราก Documents [คู่มือส่งไฟล์ของ Apple](https://support.apple.com/guide/devices-windows/transfer-files-between-your-devices-mchl4bd77d3a/windows)
3. แตก DLC ZIP แล้ววางโฟลเดอร์ `aoc` ข้าง `RomFS.img` เปิดเกมและตรวจว่าเข้าเกมได้ เวอร์ชันถูกต้อง และบันทึกเกมพบ DLC ที่คาดไว้
4. แตก Mod TH ZIP แล้ววางโฟลเดอร์ `Mods` ข้าง `RomFS.img` เพิ่มบรรทัด `DM_ROMFS_OVERLAY=Mods` ใน `env.txt` ที่ราก Documents โดยเก็บการตั้งค่าเดิมไว้
5. สำหรับ `digimon_TH` เลือก **American English** แล้วปิดเปิดเกมใหม่เพื่อให้ม็อดแทนไฟล์ภาษานั้น การปิดม็อดทำได้โดยเอาบรรทัด `DM_ROMFS_OVERLAY=Mods` ออกแล้วเปิดเกมใหม่

```text
Documents/
├── RomFS.img
├── aoc/
│   └── <หมายเลข>.img
├── Mods/
│   └── <ไฟล์ม็อดตามพาธของเกม>
└── env.txt
```

สำหรับแพ็กไทยของเกมอื่น ให้เริ่มจากข้อความหนึ่งจุด ทดสอบการแทนไฟล์บนเครื่องจริง แล้วค่อยขยายไปยังเมนู บทสนทนา และฉากเนื้อเรื่อง ใช้โครงสร้าง archive และรูปแบบข้อความของเกมนั้น ตรวจรหัสข้อความ ตัวแปรแทนค่า ฟอนต์ สระ วรรณยุกต์ และการตัดบรรทัดหลังแพ็กกลับ [การตั้งค่า RomFS overlay ใน nxnative](https://github.com/seedds/nxnative/blob/2f959ede5f1e08f10fe214e2e61933a051bdd515/docs/development.md#quick-reinstalls)

## 4. สูตรเกมเป็นตัวเลือกและรอผู้ใช้ยืนยัน

- **ก่อนยืนยัน** ใช้บิลด์ปกติและส่ง IPA, Data + DLC และ Mod TH ตามขอบเขตเดิม เว้นงานสูตรไว้
- **หลังยืนยัน** จดเกม เวอร์ชัน Build ID และค่าที่ผู้ใช้ต้องการ สำรองเซฟ ทำ IPA รุ่นสูตรแยกจากรุ่นปกติ แล้วทดสอบผลในเกมจริง การเปลี่ยนอัปเดตหรือเปลี่ยนเกมต้องตรวจตำแหน่งแพตช์ใหม่
- สำหรับ Time Stranger 1.2.1 รุ่นที่ได้รับการยืนยันแล้ว ให้เปิด `cheat_menu` ตอน Run workflow เพื่อสร้าง `TimeStranger-1.2.1-cheat-menu-unsigned.ipa` เมนูนี้รวมในแอปและผูกกับ Build ID `8567DF0B7DC16822` ของเกมรุ่นที่ทดสอบ
- ในรุ่นสูตร แตะ **รูปเฟืองตรงกลางขอบบน → ปัดขึ้นในกรอบเมนู → เงินเยนและ EXP → ใช้งาน** ครั้งแรกเมนูเสนอ 99,999,999 เยน และ EXP ×3 การตั้งเงินทำงานครั้งเดียวเมื่อเกมอ่านกระเป๋าเงิน ส่วนตัวคูณ EXP ปรับได้ ×1–×20 และกลับเป็น ×1 เมื่อปิดเปิดแอปใหม่

บน iPhone ระบบสูตรไฟล์ของ nxnative รองรับการเขียนข้อมูล ส่วนป๊อปอัปของ Time Stranger ใช้โค้ดที่คอมไพล์เข้า IPA พร้อมจุดเชื่อมกับเกมรุ่นนั้น [เอกสารระบบสูตรของ nxnative บน iPhone](https://github.com/seedds/nxnative/blob/2f959ede5f1e08f10fe214e2e61933a051bdd515/docs/frontends.md#cheats)

## 5. ตัวอย่างชุดไฟล์ Digimon Story Time Stranger 1.2.1

ตำแหน่งบน Windows ด้านล่างเป็นที่เก็บไฟล์ของเครื่องนี้ เริ่มจากเลือก IPA หนึ่งแบบ แล้วใช้ Data + DLC และ Mod TH ชุดเดียวกัน

| ส่วน | โฟลเดอร์ | ไฟล์ |
| --- | --- | --- |
| IPA ปกติ | `C:\Port_Game\Output_IPA` | `TimeStranger-1.2.1-icon-dlc-unsigned.ipa` หรือ `TimeStranger-1.2.1-icon-dlc-signed.ipa` |
| IPA รุ่นสูตรที่ยืนยันแล้ว | `C:\Port_Game\Output_IPA` | `TimeStranger-1.2.1-cheat-menu-signed.ipa` |
| IPA รุ่นสูตรสำหรับเซ็นเอง | `%USERPROFILE%\Desktop\Install_IOS\File_Game\Digimon` | `TimeStranger-1.2.1-cheat-menu-unsigned.ipa` |
| Data รวม Update 1.2.1 | `%USERPROFILE%\Desktop\Install_IOS\File_Game\Digimon` | `RomFS.img` |
| DLC 11 รายการ | `%USERPROFILE%\Desktop\Install_IOS\File_Game\Digimon` | `TimeStranger-1.2.1-DLC.zip` |
| Mod TH | `%USERPROFILE%\Desktop\Install_IOS\File_Game\Digimon` | `TimeStranger-1.2.1-Mod-TH-digimon_TH.zip` |

ชุดนี้ใช้ Bundle ID `org.nxnative.010062e01fe0c000` ทดสอบแล้วว่าไอคอนแสดงบน iPhone เกมโหลด DLC ครบ 11 รายการ และบทสนทนาในชินจูกุแสดงภาษาไทย รุ่นสูตรยืนยันจากบันทึกการต่อสู้ว่า **EXP 3 → 9** และบันทึกว่าตั้งเงินที่ **99,999,999 เยน** ส่วนหน้าเมนูแสดง **100,000,000 เยน** โดยยังไม่ได้ยืนยันสาเหตุที่ต่างกัน [ผล Build รุ่นปกติ](https://github.com/Watel2/Port_Game/actions/runs/45923387857) · [ผล Build รุ่นสูตร](https://github.com/Watel2/Port_Game/actions/runs/45931095927)

## โปรเจกต์ตัวอย่างสำหรับลองตัวโหลดไฟล์

[Source/PortGame.xcodeproj](Source/PortGame.xcodeproj) เป็นแอปตัวอย่าง iOS/iPadOS 17 สำหรับลองโหลด `Localization/strings.json` และฟอนต์ไทย Build ผ่าน [Build Unsigned iOS IPA](.github/workflows/build-ios.yml) ผลลัพธ์ชื่อ `PortGame-unsigned.ipa` ลำดับการอ่านของตัวอย่างคือ `Documents/Mods/` → `Documents/Data/` → App Bundle สำหรับเกมที่พอร์ตด้วย nxnative ให้ใช้โครงสร้าง Documents ในหัวข้อ 3
