Android Port Studio 0.3.1 — Windows x64

แก้ 0.3.1: เกมที่ Peanuts ลงทะเบียนแพ็ก Hybrid ไว้แล้วไม่ต้อง import_pack ซ้ำ
ถ้าโฟลเดอร์แพ็กตรงกับ Hybrid และ SHA-256 ของ converted code/tables ตรงกับคอม
โปรแกรมจะสั่ง Prepare จากแพ็กเดิมโดยไม่เขียนทับ
ถ้าอยู่คนละที่หรือโค้ดต่างกัน โปรแกรมจะบอกให้ใช้ Game > Storage > Import pack
บนมือถือ เพื่อให้ Peanuts ตรวจและยืนยันการเปลี่ยนแพ็กเอง
ทดสอบกับ Octopath Traveler v327680 บนอุปกรณ์จริง: code hashes matched และ
คำสั่ง prepare ตอบ Preparing started แล้ว ยังไม่ใช่การยืนยันเกมพร้อมเล่น

เลือก Build ได้ 2 Engine แยกกัน
- หน้า Build — nx2arm: APK รายเกม + Data/DLC ของ nx2arm
- หน้า Build — Peanuts: Launcher + dump/code pack ของ Peanuts
เลือก Engine ที่หน้าเตรียมเกมหรือช่องเลือกในหน้า Build ได้
ผลลัพธ์อยู่แยกโฟลเดอร์และไม่เขียนทับแพ็กอีก Engine

Peanuts มีโหมด PC + Android (ทดลอง) และโหมด Build ทั้งหมดบน Android
วิธีใช้ PC + Android:
1. ตรวจข้อมูลเกม แล้วกดเตรียมอินพุต Peanuts
2. อ่านคำเตือนเวอร์ชันและยอมรับโหมดทดลองถ้าต้องการลองเวอร์ชันไม่ตรง
3. กด Build Peanuts บนคอม: โปรแกรมแตก merged Base/Update/DLC และใช้
   pack_android.py --no-shaders ของ Peanuts แปลงโค้ด/เขียนแพ็กบน Windows
4. เมื่อขึ้น Code พร้อม ยังไม่ใช่เกมพร้อมเล่น เพราะยังไม่มี Shader library
5. เลือก Android ที่หน้าอุปกรณ์ ติดตั้ง Launcher แล้วกดส่งข้อมูล/แพ็ก
6. ใน Peanuts เลือก Game folder ที่เป็น PeanutsHybrid/.../Dump ซึ่งรายงานระบุ
   ต้องให้แอปเห็น dump ของ Hybrid ไม่ใช่ RomFS.img หรือ Data ของ nx2arm
7. กด Android Prepare / Shader: ใช้ control interface ทางการนำเข้า code pack
   และสั่ง Prepare แอปจะตรวจว่า code keys ตรงกับต้นฉบับและเครื่องมือหรือไม่
   ถ้าตรงจึงใช้โค้ดเดิม ถ้าไม่ตรงอาจต้องแปลงซ้ำ ห้ามสรุปว่าโทรศัพท์ทำเฉพาะ
   Shader จนกว่า log บนอุปกรณ์นั้นยืนยัน เส้นทาง hand-off ยังเป็นการทดลอง
8. ตรวจสถานะ / รายงาน จน Android Build เสร็จ แล้วทดสอบเปิดเกมบนอุปกรณ์
   กด Pause/Resume บนหน้าของ Peanuts เพื่อสั่ง Build บนโทรศัพท์โดยเฉพาะ
   ปุ่มหยุดงานด้านล่างหยุดเฉพาะงานที่ Studio เริ่มบนคอม ไม่หยุดงานมือถือ

ทดสอบ Windows จริง: Digimon 1.2.1 + DLC 11 รายการ แปลง main/subsdk0/sdk
ได้ code pack ประมาณ 69.8 MiB บนคอมสำเร็จ โดยไม่ใช้โทรศัพท์ในขั้นแปลงโค้ด
ยังไม่ยืนยันการ hand-off ให้มือถือแปล Shader เสร็จ หรือการเล่นเกมของ Hybrid
Digimon 1.2.1 ยังคงต่างจากโปรไฟล์ 1.2.2; ไม่ได้เปลี่ยนเลขรุ่นให้ผ่าน
Peanuts source ที่ใช้ตรึง revision 663e598b3c9381410eae6ba66be1afe7dbf587ce
ซอร์สแตกไว้ที่ <แม่โฟลเดอร์ nx2arm>/peanuts-engine-663e598b3c93/
งานของเกมอยู่ <แม่โฟลเดอร์ nx2arm>/PeanutsStudio/<Title ID>/<signature>/PC/


Peanuts Engine (เพิ่มใน 0.2.0)
1. เลือกเกมในคลัง ตรวจข้อมูล แล้วเลือก Engine Peanuts ในหน้าเตรียมเกม
2. กด Build/เตรียมอินพุต เพื่อสร้าง hardlink ชุด Peanuts แยกต่างหาก
   โปรแกรมอ่านเวอร์ชันจริงจาก CNMT และเทียบกับโปรไฟล์ release ที่แนบมา
   Inputs prepared หมายถึงเตรียมอินพุต ไม่ใช่สร้างแพ็กพร้อมเล่นสำเร็จ
3. หน้าอุปกรณ์ Android ค้นหาและเลือกเครื่องสถานะ device
4. หน้า Peanuts Launcher ติดตั้ง Launcher ทางการ 0.1.11 (34.4 MiB)
   ตรวจ SHA-256 ก่อนติดตั้งทุกครั้ง ไม่ถอนแอปเมื่อ signer ไม่ตรง
5. กดส่งเกมไป Android (ใช้พื้นที่สำหรับอินพุตและการ Build อย่างน้อย 2 เท่า + 4 GB)
   โปรแกรมตรวจขนาดไฟล์หลังส่ง; หยุดงานได้ และส่งซ้ำแบบ --sync รายไฟล์
   การตรวจขนาดไม่ใช่การยืนยัน SHA-256 ของไฟล์เกมทั้งไฟล์
6. เปิด Launcher บนโทรศัพท์ อนุญาตสิทธิ์ที่แอปขอ เลือก Game folder ตามพาธรายงาน
   ตั้งค่า Keys/Firmware ของตนเองบนโทรศัพท์ตามที่ Peanuts ต้องการ
7. ตรวจสถานะจากโปรแกรม แล้วสั่ง Build บน Android
   คำสั่งผ่าน control interface ทางการ รอข้อมูลตอบกลับตาม request ID
   ถ้ายอมรับเวอร์ชันทดลองใน Studio โปรแกรมใช้คำสั่ง try_anyway ทางการของแอป
   หาก Peanuts ขออนุญาตดาวน์โหลด Build kit หรือการตั้งค่า ต้องทำบนโทรศัพท์
   การยอมรับคำสั่ง Build ไม่ได้ยืนยันว่า Build เสร็จ ดูผลใน Peanuts / รายงาน

Peanuts ใช้ Launcher ร่วมกับเกมหลายเกม ไม่ใช่ APK เกมละไฟล์แบบ nx2arm
ข้อมูลอยู่ <แม่โฟลเดอร์ Engine>/PeanutsStudio/<Title ID>/<signature>/
บน Android อยู่ /sdcard/AndroidPortStudio/Peanuts/<Title ID>/<signature>/
เส้นทางนี้เป็นอินพุตเดิม ไม่ใช่ไฟล์ mods/shaders ที่สร้างด้วย nx2arm
APK และ source release ของ Peanuts อยู่ assets/peanuts/ พร้อม catalogue.json

Digimon ที่มีในเครื่องคือ 1.2.1 (v196608) แต่โปรไฟล์ Peanuts ระบุ 1.2.2 (v262144)
จึงเป็นการทดลองเวอร์ชันไม่ตรง ต้องติ๊กยอมรับก่อนส่งหรือสั่ง Build
โปรแกรมไม่เปลี่ยนเลขเวอร์ชันเพื่อให้ผ่านและไม่รับประกันการเล่นได้
GPU/driver มีผลต่อความเข้ากันได้ realme ที่ทดสอบเคยรายงาน Vulkan 1.1
ตัว Launcher อาจติดตั้งได้ แต่การเล่นยังต้องผ่านการตรวจฟีเจอร์ของ Peanuts
ไม่แก้โปรไฟล์ Peanuts หรือย้ายเซฟจาก nx2arm อัตโนมัติ
ผลทดลองเฉพาะเครื่องนี้อยู่ Verification.txt (แยกผลสั่งงานกับผลเล่นเกมจริง)


แก้ไข 0.1.4: ปรับ progress callback ของ desktop pipeline ให้ตรงกับ Data pack
ที่ส่งค่า (ชื่อขั้นตอน, bytes_done, bytes_total) แก้ TypeError ตอนรวม Data

แก้ไข 0.1.3: คืนการ import โมดูลข้างสคริปต์ให้ Python runtime แบบ embedded
แก้ patch_nso.py หา nso_asm ไม่เจอ โดยไม่แก้ไฟล์เกมหรือโปรไฟล์ Engine

แก้ไข 0.1.2: แจ้งขั้นเตรียม Shader ที่ต้องต่อ Android ผ่าน ADB เป็นภาษาไทย
Build ใช้ serial ที่เลือกในหน้าอุปกรณ์; เก็บ extraction cache ไว้เมื่องานหยุด
เกม Unreal/Oodle บางเกมต้องใช้อุปกรณ์ Android ช่วยถอด Shader ก่อนสร้าง APK
ถ้าแจ้งรออุปกรณ์ ให้ต่อ Android ARM64 เปิด USB debugging อนุญาตคอมพิวเตอร์
ค้นหาอุปกรณ์ เลือกสถานะ device แล้ว Build ใหม่; iPhone ใช้แทนขั้นตอนนี้ไม่ได้

แก้ไข 0.1.1: อ่าน CNMT ภายใน NSP/XCI/NSZ/XCZ เพื่อระบุเวอร์ชัน Update
ไม่ต้องแก้ชื่อไฟล์ต้นฉบับ; ข้อมูลถูกเก็บใน staging และใช้ทั้ง Inspect กับ Build
เกมที่ไม่มีโปรไฟล์จะแจ้งให้เปิดโหมดทดลองอย่างชัดเจน

โปรแกรมแยกจาก Port Game Studio ฝั่ง iOS ใช้ nx2arm CLI จริง
Engine snapshot: 18a440dc1f28038309ed2ac76df87ae1e3d73ade
ต้นทาง: https://github.com/zFitness/nx2arm

วิธีเริ่ม
1. เปิด AndroidPortStudio.exe จากโฟลเดอร์โปรแกรมครบชุด ห้ามย้าย EXE ไฟล์เดียว
2. ตั้งค่า Engine: ใช้ค่าเริ่มต้น หรือโฟลเดอร์ว่างบนไดรฟ์เดียวกับเกม
   กดติดตั้ง Engine แล้วเลือก prod.keys ของตนเอง
3. กดตรวจเครื่องมือ แล้วติดตั้งเครื่องมือ Build ที่ขาด
   ใช้ NDK r27c, .NET SDK 10 และ ADB ดาวน์โหลดพร้อมตรวจ checksum จาก upstream
   การติดตั้งเครื่องมือยอมรับ license ของเจ้าของเครื่องมือ
4. เพิ่มโฟลเดอร์เกม เลือกเฉพาะ Base/Update/DLC ที่ต้องใช้ แล้วตรวจข้อมูลเกม
   รองรับ NSP/XCI/NSZ/XCZ รวมไฟล์ merged XCI
   ตรวจ Title ID และเวอร์ชันที่ tested ก่อน Build
5. เปิดหน้า Build กด Build APK + Data ผลลัพธ์อยู่คู่กันใน
   <Engine>/.gamedump/<ชื่อเกม-id>/input-<signature>/../output/
   ปุ่มเปิดโฟลเดอร์ผลลัพธ์ใช้เส้นทางที่ Engine ส่งกลับจริง
6. เมื่อต้องการติดตั้ง ต่อ Android ARM64 ผ่าน USB เปิด USB debugging
   ค้นหาอุปกรณ์ เลือก serial แล้วกดติดตั้ง APK + Data และยืนยัน package/ขนาด

ข้อจำกัดที่ต้องทราบ
- ไม่ใช่ตัวแปลงทุกเกมอัตโนมัติ: เกมต้องมีโปรไฟล์ Android ที่เหมาะสม
  โหมดทดลองมีไว้ลองพอร์ต ไม่รับประกัน Build สำเร็จหรือเล่นได้
- Digimon Story Time Stranger ใน snapshot นี้เป็น wip ทดสอบกับ 1.2.2
  เกม 1.2.1 ของเดิมไม่ได้ตรงเวอร์ชันที่ upstream ทดสอบ
- Data เป็น loose RomFS/ และ aoc/<index>/ พร้อม nx2a-data.json
  ใช้แทน RomFS.img / aoc/*.img ของ iOS โดยตรงไม่ได้
- ต้องมีพื้นที่อย่างน้อย 20 GB หรือประมาณสองเท่าของไฟล์อินพุต
  Build อาจต้องการมากกว่านั้นตามเกม
- Hardlink ไม่คัดลอกไฟล์เกมต้นฉบับ: Engine และเกมต้องอยู่ NTFS ไดรฟ์เดียวกัน
  อย่าแก้ต้นฉบับระหว่าง Build เนื่องจาก hardlink อ้างถึงข้อมูลเดียวกัน
- อย่าเลือก Base ซ้ำทั้ง NSP และ XCI ที่บรรจุเกมเดียวกัน
- ไม่มีการติดตั้งบนโทรศัพท์อัตโนมัติหลัง Build และไม่ใช้ --replace-signer
- เก็บไฟล์ผลลัพธ์เดิมเมื่อ Build ล้มเหลว; ไม่ลบเซฟหรือถอนแอปอัตโนมัติ
- การหยุดงานจะหยุด process tree เฉพาะงานที่โปรแกรมเริ่ม ไฟล์ชั่วคราวเก็บไว้
- โปรแกรมไม่รวมเกม คีย์ เฟิร์มแวร์ หรือสูตรโกง

ตั้งค่า/บันทึก: %APPDATA%/AndroidPortStudio/studio.json และ logs/
ข้อมูล Engine/คีย์เซ็น APK: <โฟลเดอร์แม่ Engine>/android-studio-state/
สำรองโฟลเดอร์ state นี้: เปลี่ยนคีย์เซ็นอาจติดตั้งทับแอปเดิมไม่ได้
อย่าแชร์ state หรือ prod.keys กับผู้อื่น

ผู้พัฒนาได้ทดสอบ UI, runtime, CLI และสัญญาการส่งไฟล์
ยังไม่ได้ยืนยันการเล่นเกมหรือติดตั้งบนโทรศัพท์ Android จริง
ดู Verification.txt สำหรับผลตรวจชุดส่งมอบ

Source code ของ wrapper อยู่ Source/ และ source ของ nx2arm อยู่ assets/nx2arm-engine.zip
ดู THIRD-PARTY-NOTICES.txt สำหรับสิทธิ์การใช้งานและวิธีสร้างใหม่
รุ่น 0.3.2 — ส่งออก Peanuts APK + Data
หน้า Build — Peanuts > ปุ่ม 5. ดึง APK + Data มาคอม พร้อมคู่มือติดตั้งเครื่องอื่น
เลือก Android ที่เชื่อม ADB และโครงการเกม แล้วเลือกโฟลเดอร์ปลายทาง
ต้อง Prepare เกมนั้นเสร็จบนโทรศัพท์ก่อน โปรแกรมดึง Launcher APK, Dump และ android-pack
ตรวจ SHA-256 ของ Data ทุกไฟล์ก่อนประกาศว่าส่งออกสำเร็จ พร้อมแนบ README-TH.txt และ SHA256SUMS.txt
ผลลัพธ์แยกชื่อเกม เวอร์ชัน และเวลา ไม่ทับชุดเดิม หากล้มเหลวจะคงโฟลเดอร์ .partial ไว้
ไม่รวม Keys, Firmware, เซฟ หรือไดรเวอร์ เครื่องอื่นอาจต้อง Prepare Shader ใหม่
แก้การสั่ง Hybrid Prepare ที่สร้างงาน pending แล้วไม่เริ่ม ให้กด Start ผ่านระบบควบคุมอัตโนมัติ

