import UIKit

private func ffrsName(_ i: Int32) -> String { String(cString: dm_cheat_name_at(i)) }
private func ffrsGroup(_ name: String) -> String? {
    if name.contains("Enemy Drops") { return "drop" }
    for (key, value) in [("Ability AP Limit", "ap"), ("Player Speed", "speed"), ("Damage", "damage"),
                         ("Battle Gil", "gil"), ("Battle EXP", "exp"), ("Battle MRP", "mrp"),
                         ("Game Speed", "clock"), ("Encounter", "encounter")] {
        if name.contains(key) { return value }
    }
    return nil
}

func ffrsCheatsMenu() -> UIMenu {
    guard dm_cheats_found() != 0 else {
        return UIMenu(title: "FFRS Cheats", children: [UIAction(title: "ยังไม่พบสูตร — เข้าเกมก่อน แล้วเปิดเมนูอีกครั้ง", attributes: .disabled) { _ in }])
    }
    var rows: [UIMenuElement] = []
    rows.append(UIAction(title: "สูตรบางข้อเปลี่ยนเซฟถาวร แม้ปิดสวิตช์แล้ว", attributes: .disabled) { _ in })
    if dm_cheats_safe() != 0 {
        rows.append(UIAction(title: "ออกจาก Safe Mode และคืนสวิตช์ที่บันทึกไว้") { _ in dm_cheats_safe_restore() })
    }
    if dm_cheats_master() == 0 { rows.append(UIAction(title: "เปิดระบบสูตร") { _ in dm_cheats_master_set(1) }) }
    rows.append(UIAction(title: "ปิดทุกสูตร") { _ in
        for i in 0..<dm_cheats_ncheats() where dm_cheat_kind_at(i) == 0 && dm_cheat_on_at(i) != 0 { dm_cheat_toggle(i) }
        // Keep the master executing to reset the Hybrid BSS flags on the next pass.
        dm_cheats_master_set(1)
    })
    rows.append(UIAction(title: "โหลดไฟล์สูตรใหม่จาก Documents/cheats") { _ in dm_cheats_reload() })
    var choices: [UIMenuElement] = []
    for i in 0..<dm_cheats_ncheats() {
        let kind = dm_cheat_kind_at(i)
        if kind == 1 || kind == 3 { continue }
        let name = ffrsName(i)
        let why = String(cString: dm_cheat_why_at(i))
        choices.append(UIAction(title: name + why, attributes: kind == 2 ? .disabled : [], state: dm_cheat_on_at(i) != 0 ? .on : .off) { _ in
            let turningOn = dm_cheat_on_at(i) == 0
            if turningOn, let group = ffrsGroup(name) {
                for j in 0..<dm_cheats_ncheats() where j != i && dm_cheat_kind_at(j) == 0 && dm_cheat_on_at(j) != 0 {
                    if ffrsGroup(ffrsName(j)) == group { dm_cheat_toggle(j) }
                }
            }
            dm_cheat_toggle(i)
        })
    }
    rows.append(UIMenu(title: "เปิด / ปิดสูตร", children: choices))
    return UIMenu(title: "FFRS Cheats — 1.0.1", children: rows)
}
