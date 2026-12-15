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
