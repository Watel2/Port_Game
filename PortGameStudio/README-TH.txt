รุ่น 0.3.3 เพิ่มตรวจ IoStore ShaderCodeLibrary จาก .utoc และตาราง Shader Group ชั้นใน
ผลตรวจ FINAL FANTASY RESONANCE 1.0.1: 2 libraries, 74,244 shaders, 5,919 compressed groups
Pinned engine ต้องเรียก native Apple Silicon host ใน decode_ue_shaders สำหรับ IoStore libraries จึงหยุด WSM Intel ก่อนส่งไฟล์
นี่เป็นข้อจำกัดของ engine/toolchain ปัจจุบัน ไม่ใช่คำยืนยันว่าทุกวิธีถอด Oodle ในอนาคตจำเป็นต้องใช้ Apple Silicon

รุ่น 0.3.3 — ตรวจ WSM ก่อนส่งไฟล์
หน้าเตรียมเกมมีปุ่ม "ตรวจ WSM ก่อนส่งไฟล์" ต้องเตรียม RomFS/DLC ใน PC อย่างน้อยหนึ่งครั้งก่อน
ตัวตรวจอ่าน executable, archive headers และโครงสร้าง shader ด้วย engine reader ตรง commit ที่ใช้ Build
รวมตรวจ DLC ไม่ต้องเปิด WSM ไม่ต้องส่งเกม ไม่ต้องแปลงโค้ดหรือเริ่ม Compile
ผลทดสอบ Demon Slayer 1.53: ตรวจพบ ue_legacy 2 pak และความต้องการ Apple Silicon ในประมาณ 1.3 วินาที
เวลาตรวจขึ้นกับเกม ขนาดและรูปแบบ archive; จำกัดเวลา 5 นาที แล้วรายงานตรวจไม่ครบ

ผลตรวจ 3 แบบ:
- พบขั้นตอนที่ต้องใช้ Apple Silicon: หยุดก่อนอัปโหลด WSM และแนะนำ GitHub Actions
- ไม่พบข้อจำกัดที่รู้จัก: อนุญาต WSM แต่ไม่รับประกัน Build หรือการเล่น
- ตรวจไม่ครบ: ไม่เริ่มส่งไฟล์ WSM เช่น archive เข้ารหัส/เครื่องมืออ่านไม่ครบ/ตรวจ shader compression ไม่แน่ชัด
Shared UE archives อาจเป็น LZ4/Zlib ไม่จำเป็นต้องใช้ Oodle ทุกเกม ตัวตรวจจะไม่เหมารวมว่าทุก Unreal ต้องใช้ Apple Silicon
ไม่สามารถยืนยันทุกกรณีด้วยการตรวจแบบ static; ปัญหา SDK, compile และ runtime อาจปรากฏภายหลัง
ตรวจซ้ำอัตโนมัติเมื่อ Build และเก็บผลตาม hash/ขนาด/เวลาแก้ไขไฟล์ ถ้าไฟล์เปลี่ยนจะตรวจใหม่
ต้องมี source engine reader commit 1dae211a99e0089a096396001ecb1a65d6c11beb ที่ไม่แก้ไข reader ใน Workspace/nxnative-demon, nxnative-sparking หรือ nxnative
ถ้าไม่พบ engine ที่ตรง จะรายงานตรวจไม่ครบ ไม่มีการเดาว่าใช้ WSM ได้

Port Game Studio 0.3.3 — WSM / GitHub Actions

แก้ไข 0.3.1: พาธ Windows แบบยาวที่ scp อ่านผิด และแยก manifest ของไฟล์ตรง WSM ออกจากไฟล์แบ่งส่วน GitHub
เก็บโฟลเดอร์วิเคราะห์โปรไฟล์ไว้ภายในงาน WSM เพื่อให้ล้างพื้นที่ได้ครบ

ผลทดสอบจริง: Demon Slayer ภาคแรก 1.53 build 14c878ecca9d7cb5b57e9b492b1bdb92 ต้องรัน Oodle decoder ARM64 บน Mac Apple Silicon
WSM Intel เครื่องนี้จึงไม่รองรับขั้นดังกล่าว โปรแกรมจะแจ้งก่อนอัปโหลด ให้เลือก GitHub runner แบบ Apple Silicon
ไม่สร้าง IPA เปล่าหรือข้าม Shader เพื่อแสดงผลสำเร็จ

1. หน้าเตรียมเกม เลือกเกม และเลือก GitHub Actions หรือ Build IPA macOS WSM
2. สแกน ตรวจ metadata เลือก Base/Update/DLC แล้วกด 3. เตรียม RomFS / DLC
3. กด Build IPA รุ่นปกติ

GitHub ใช้อินพุตส่วนตัวและ Workflow เดิม
WSM ใช้ไฟล์ในเครื่อง ส่ง ExeFS/control/icon/RomFS ผ่าน SSH ตรวจ SHA256 ไม่อัปโหลดเกมหรือคีย์บน GitHub
ใช้ WSM/Xcode26.6/Metal และซอร์สที่เตรียมไว้แล้วในเครื่องนี้ ไม่ใช่ตัวติดตั้ง WSM สำหรับเครื่องใหม่
Settings ต้องชี้พื้นที่ทำงานที่มี Tools/WSM และ Tools/WSMBuild

ผล WSM อยู่ Output_IPA/<ชื่อเกม>-<เวอร์ชัน>-WSM-<วันเวลา>-<รหัสงาน>
IPA ใช้ชื่อเกมและเวอร์ชัน ส่วน Data/DLC อยู่ Documents/RomFS.img และ Documents/aoc
เซ็นและติดตั้ง IPA เปิดแอปครั้งแรกแล้วปิด วางเนื้อหา Documents ใน Documents ของแอปโดยไม่ซ้อนอีกชั้น
สำรองเซฟก่อนเปลี่ยนชุด

โปรแกรมตรวจ ZIP CRC, iOS arm64, Bundle ID, version, icon, romfs.id และ SHA256 ก่อนล้างเฉพาะ workspace งานใน macOS
เก็บ WSM/Xcode/ซอร์ส/เครื่องมือและต้นฉบับบน PC ไว้ การคืนพื้นที่ VM จะรอเครื่องว่างผ่าน PortGame-WSM-Auto-Reclaim
ถ้า Build ล้มเหลวหรือรับไฟล์ไม่ครบ จะเก็บไฟล์และ log ไว้
รับไฟล์ซ้ำ: เลือกเกมเดิม ไป Build & Download > ดึงผล WSM ล่าสุดของเกมที่เลือก / ลองส่งซ้ำ
ปุ่มนี้ไม่เริ่ม Compile ใหม่ และไม่ล้างงานที่ Build ยังไม่เสร็จ
ถ้ากดยกเลิกระหว่าง SSH ตัวคอมไพล์ใน macOS อาจทำต่อ ต้องรอให้จบก่อนเริ่มงานใหม่

WSM เป็น Experimental ด้วย Xcode26.6 และแพตช์ SDK compatibility ผลตรวจไฟล์ไม่ได้ยืนยันการเล่นจริงบน iPhone/iPad
GitHub ใช้ toolchain เดิมของ Workflow

--- เอกสารรุ่นก่อน ---
Port Game Studio 0.2.2 — Windows / macOS-style UI
================================================

อัปเดต 0.2.2
  หลังดาวน์โหลด จัด IPA + Documents/RomFS.img + Documents/aoc เป็นชุดชื่อเกมและเวอร์ชัน
  เช่น Output_IPA/PortGameStudio/MobileSuitGundam-1.0.1/
  ตรวจ Title ID, เวอร์ชัน, package, Build ID, RomFS identity และ SHA-256 ก่อนระบุว่าชุดครบ
  Data ต้นทางยังอยู่เดิม ชุดส่งออกเป็นสำเนาที่ตรวจ checksum แล้ว
  package-manifest.json บันทึกคู่ IPA/Data/DLC และ Run ID ส่วน SHA256SUMS.txt ครอบคลุมทั้งชุด
  Build คนละรอบใช้ชุดย่อย Build-<Run ID> แยกเมื่อโฟลเดอร์ชื่อเดียวมีชุดอื่นแล้ว
  หากยังไม่มี Data ที่ยืนยันว่าตรง จะเก็บ IPA ไว้และแจ้งว่ายังขาด Data ไม่แสดงว่าจับคู่สำเร็จ
  ประวัติงานใหม่เก็บข้อมูล Data ของตอน Build ไว้ เพื่อไม่จับคู่กับอัปเดตใหม่ในโครงการเดียวกัน

อัปเดต 0.2.1
  หลังดาวน์โหลดและตรวจ IPA ผ่าน จะตั้งชื่อเป็นชื่อเกม-เวอร์ชัน-unsigned.ipa
  เช่น MOBILE SUIT GUNDAM → MobileSuitGundam-1.0.1-unsigned.ipa
  ใช้ชื่อเกมที่บันทึกไว้กับ Build นั้น รองรับทุกเกม ทั้ง Private Release และ Artifact
  ชื่อบน GitHub และไฟล์ .download ที่ใช้ดาวน์โหลดต่อยังคงเดิม
  รายงาน verification.json และ SHA256SUMS.txt ใช้ชื่อไฟล์ที่เปลี่ยนแล้ว
  หากมีไฟล์ชื่อใหม่อยู่แล้ว โปรแกรมจะไม่เขียนทับ
  ไฟล์รุ่นเก่าที่ดาวน์โหลดไว้พร้อม verification.json เปลี่ยนชื่อได้เมื่อกดดาวน์โหลดงานเดิม
  โดยตรวจ checksum และโครงสร้างอีกครั้ง ไม่ต้องดาวน์โหลด IPA ซ้ำ

เริ่มใช้งาน
1. เพิ่มโฟลเดอร์เกม สแกน NSP / XCI แล้วกดตรวจ metadata
2. เลือก Base / Update และติ๊ก DLC ที่ต้องการ
3. กด 3. เตรียม RomFS / DLC โปรแกรมจะทำให้ต่อเนื่อง:
   เตรียม Data หรือใช้ชุดเดิมที่ตรวจตรงกัน → ตรวจพื้นที่และ SHA-256
   → จัดและแบ่งอินพุต → อัปโหลด Private Release → ตั้งค่า Build อัตโนมัติ
4. เมื่อเตรียมสำเร็จ ปุ่ม Build IPA จะเปิด กดเพื่อวิเคราะห์และคอมไพล์บน macOS
   Workflow กลางสร้างโปรไฟล์เบื้องต้น ตรวจหน่วยความจำ แปลงโค้ด และคอมไพล์ Shader
5. หน้า Build และดาวน์โหลด ใช้ติดตามงานเดิมและดาวน์โหลดเมื่อสำเร็จ
   ตรวจ checksum, CRC, arm64/iOS, เวอร์ชัน และ RomFS identity ให้ตรงกับ Data

Settings
  Workspace: C:\Port_Game พร้อมไฟล์ prod.keys ที่มีอยู่ในเครื่อง
  GitHub CLI ต้องเชื่อมบัญชีที่เข้าถึงสอง repo นี้ได้:
  Build: Watel2/Port_Game
  Private storage: Watel2/Port_Game-build-private
  Workflow กลาง build-studio-game.yml ติดตั้งไว้ใน repo ค่าเริ่มต้นแล้ว
  Repo อื่นต้องมี Workflow/สคริปต์ชุดนี้และ PORTGAME_PRIVATE_BUILD_TOKEN
  โปรแกรมไม่เก็บ PAT หรือรหัสผ่าน ใช้การล็อกอินของ GitHub CLI

ขอบเขต
  ส่งเฉพาะ ExeFS, control.nacp, icon และ RomFS ไป Private storage
  ไม่ส่ง keys, NSP/XCI ต้นฉบับ, เซฟ, Mods หรือ DLC ในชุดอินพุต Build
  ไม่ต้องแก้ profiles.py หรือเขียน Workflow รายเกมด้วยตัวเอง
  การเตรียมอัตโนมัติไม่ได้ยืนยันว่าทุกเกมเล่นบน iOS ได้ทันที
  เกมใหม่ใช้โปรไฟล์เบื้องต้นของ nxnative เวอร์ชันที่ตรึงไว้
  หากเอนจิน/กราฟิกยังไม่รองรับ หรือ Runner มีทรัพยากรไม่พอ จะรายงานข้อผิดพลาดจริง
  Build แรกที่มี Shader มากอาจใช้เวลาหลายชั่วโมง มีบันทึกวินิจฉัยใน Private storage
  โปรแกรมไม่มีสูตร ม็อด การเซ็น IPA หรือการติดตั้งบนอุปกรณ์
  Lunar หลายโปรแกรมยังใช้ Workflow เดิม ไม่เตรียมชุดหลายโปรแกรมใหม่อัตโนมัติ

เมื่อถูกขัดจังหวะ
  กดปุ่ม 3 ใหม่เพื่อใช้ Data และอินพุตเดิมที่ยังตรวจตรงกัน
  ส่วนที่อัปโหลดครบและมี checksum label ตรงจะไม่ถูกส่งซ้ำ
  โปรแกรมไม่ลบ Data หรือตัวเกมต้นฉบับ หากอัปโหลดล้มเหลวให้ดูรายงานแล้วลองใหม่
  ปิดโปรแกรมไม่ยกเลิก Build ที่ส่งขึ้น GitHub แล้ว

ตำแหน่งไฟล์
  โปรแกรม: C:\Port_Game\PortGameStudio\dist-0.2.2\PortGameStudio\PortGameStudio.exe
  ต้องเก็บ .exe พร้อม _internal และไฟล์ข้างเคียง
  Source: C:\Port_Game\PortGameStudio
  Data: <โฟลเดอร์ Base>\<Title ID>-work\studio\<รอบงาน>\Documents
  อินพุต: <รอบงาน>\build-inputs-<รหัสชุด>
  การตั้งค่าอัตโนมัติ: <รอบงาน>\automatic-build.json
  ชุดพร้อมใช้: <Workspace>\Output_IPA\PortGameStudio\<ชื่อเกม>-<เวอร์ชัน>
    <ชื่อเกม>-<เวอร์ชัน>-unsigned.ipa
    Documents\RomFS.img
    Documents\aoc\<หมายเลข>.img
    package-manifest.json / verification.json / SHA256SUMS.txt / README-TH.txt
  ประวัติและ Log: %LOCALAPPDATA%\PortGameStudio

ใช้ Data บน iOS
  เซ็น IPA และทดสอบบนอุปกรณ์จริงแยกต่างหาก
  วาง RomFS.img และ aoc ที่ราก Documents ของแอปที่ตรงรุ่น ไม่ซ้อน Documents อีกชั้น
  สำรองเซฟก่อนเปลี่ยนแอปหรือชุดข้อมูล
รุ่น 0.2.3 — แก้ Build เกมขนาดใหญ่และรายงานสาเหตุล้มเหลว
Workflow จะดาวน์โหลดอินพุตทีละส่วน ตรวจ SHA-256 ก่อนอ่าน และลบส่วนที่ใช้หมดทันที
ลดพื้นที่สูงสุดจากแพ็กทั้งหมด + ข้อมูลที่แตก เป็นข้อมูลที่แตก + แพ็กหนึ่งส่วน + พื้นที่ Build สำรอง 8 GiB
ยังตรวจ checksum ทุกส่วน/ทุกไฟล์ และตรวจ IPA กับ RomFS identity ตามเดิม
เกมที่ใหญ่เกินพื้นที่ Runner ยังต้องใช้ Runner ที่มีดิสก์ใหญ่ขึ้น ไม่ข้ามการตรวจพื้นที่
หน้าติดตาม Build แสดงข้อความ error annotation และขั้นตอนที่ไม่ผ่าน แทนข้อความ failure อย่างเดียว

อัปเดต 0.4.0 — NX2Apple Windows Local Build (ทดลอง)
ในหน้าเตรียมเกม เลือก NX2Apple แล้วกด ตรวจ NX2Apple / พื้นที่ SSD
ใช้ Python และเครื่องมือแยกใน Tools/NX2Apple ไม่แทน GitHub Actions หรือ WSM
ต้องมี Metal Developer Tools for Windows จาก Apple ก่อน Build จริง
เลือก bin/metal.exe ที่ติดตั้งแล้ว หรือนำเข้า Metal ZIP ผ่านปุ่มในหน้าเดียวกัน
รายละเอียด Step: C:\Port_Game\Tools\NX2Apple\README-STEPS-TH.txt
ใช้ Bundle ID .nx2apple แยกจากแอปเดิม รุ่นทดลองยังไม่ยืนยันว่าเล่นได้
ผลลัพธ์ IPA + RomFS/DLC อยู่ในโฟลเดอร์เดียวกัน พร้อม checksum
Data อาจเป็น hardlink เพื่อประหยัด SSD ให้ทำสำเนาแยกก่อนแก้ไฟล์ทำม็อด

อัปเดต 0.4.1 — ติดตาม GitHub main ของ NX2Apple
หน้าเตรียมเกม > NX2Apple > ตรวจอัปเดต GitHub หรือ อัปเดต NX2Apple จาก main
อัปเดตทั้งซอร์สและ nxnative commit ที่ NX2Apple กำหนดให้เข้าคู่กัน
บันทึกรุ่นก่อนเปลี่ยนและ branch สำรองใน checkout หากตรวจหลังอัปเดตไม่ผ่านจะพยายามคืนรุ่นก่อน
โปรแกรมไม่ทับซอร์สที่คุณแก้เอง และไม่อัปเดตขณะมีงาน Build ใช้เครื่องมือชุดเดียวกัน
nxnative main อาจใหม่กว่า .upstream-ref ของ NX2Apple โปรแกรมแสดงให้ดูแต่ไม่บังคับเปลี่ยนข้ามรุ่น
รายงาน: Tools/NX2Apple/state/update-*/receipt.json และ Tools/NX2Apple/versions.json
หลังอัปเดตให้กดตรวจเครื่องมือและพื้นที่อีกครั้ง

อัปเดต 0.4.2 — ตรวจเครื่องมือครบก่อน Build
บังคับตรวจ SPIRV-Cross และ SDK รุ่นที่ NX2Apple กำหนด ก่อนเริ่มงานขนาดใหญ่
สร้าง arm32_bridges_gen.h ด้วย generator ทางการของ upstream ก่อนคอมไพล์ Windows
รองรับการทำงานต่อจาก workspace เดิมผ่าน API/สคริปต์ทดลอง ไม่ต้องแยก shader ใหม่เมื่ออินพุตเดิม
เครื่องนี้ติดตั้ง Metal Developer Tools 6.2 ที่ Tools/NX2Apple/metal แล้ว

อัปเดต 0.4.3 — ปุ่ม nxnative และหน้าต่างกว้างขึ้น
เพิ่มปุ่ม ตรวจอัปเดต nxnative และ อัปเดตซอร์ส nxnative main ในหน้าเตรียมเกม
ซอร์สหลัก seedds/nxnative เก็บแยกใน Tools/NxNative/source พร้อม branch สำรองและรายงานเวอร์ชัน
การอัปเดตซอร์สแยกยังไม่เปลี่ยน commit ของเอนจิน Build ใน GitHub/WSM หรือ nxnative ที่ NX2Apple กำหนด
ตรวจความครบและ syntax ของสคริปต์หลังอัปเดต ยังไม่ถือว่า Build/เล่นเกมผ่าน
หน้าต่างเริ่มต้นกว้าง 1680 พิกเซล สูงได้ถึง 1040 พิกเซล และปรับตามพื้นที่หน้าจอ

