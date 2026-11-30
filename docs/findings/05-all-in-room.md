# Finding 05 — "Tắt tất cả đèn trong bếp" tắt đèn cả nhà

- **Ngày ghi nhận:** 2026-11-24 (dòng sổ lỗi có từ trước, bắt bởi `ha_vi`)
- **Commit kiểm tra:** `d2d3e0e` (nhánh `fix/05-all-in-room`)
- **Mức:** Cao
- **Trạng thái:** Đã sửa (nhánh `fix/05-all-in-room`, chưa commit)
- **Script tái hiện:** các ca `ha_vi` `HassTurnOff/area_domain/0/1` và `HassTurnOff/domain_only/0/3`; bảng thử ở mục 3

---

## 1. Đang nói về phần nào

Lệnh nhóm có lượng từ ("tất cả", "hết", "các", "mọi") kèm loại thiết bị. Phạm vi phải đúng chỗ người dùng nói:

- "Tắt tất cả đèn **trong bếp**" → chỉ đèn ở phòng bếp.
- "Tắt tất cả đèn" / "… trong nhà" / "… ở mọi nơi" → đèn cả nhà.
- "Tắt tất cả đèn **ở đây**" → đèn ở phòng người nói đang đứng; chưa biết người nói ở đâu thì hỏi lại.

## 2. Vấn đề tìm ra

Nhà mẫu có 7 đèn ở 4 phòng, tất cả đang bật. Chạy qua `reason()`, không LLM:

| Câu | Kết quả | Đúng phải là |
|---|---|---|
| Tắt tất cả đèn trong phòng khách. | 1 đèn, phòng khách ✅ | — |
| Tắt hết đèn phòng bếp. | 2 đèn, phòng bếp ✅ | — |
| **Tắt tất cả đèn trong bếp.** | **7 đèn, cả nhà** ❌ | 2 đèn phòng bếp |
| **Tắt các đèn trong bếp.** | **7 đèn, cả nhà** ❌ | 2 đèn phòng bếp |
| **Tắt tất cả đèn ở đây.** (không biết vị trí) | **7 đèn, cả nhà** ❌ | hỏi lại phòng |
| **Bật tất cả đèn ở đây.** (không biết vị trí) | **7 đèn, cả nhà** ❌ | hỏi lại phòng |
| Tắt tất cả đèn. / … trong nhà. | 7 đèn, cả nhà ✅ | — |

### 2.1 Nguyên nhân gốc

`_resolve_group_targets` ([understanding.py:930](../../src/nlu/understanding.py)) lấy phòng từ `nu.matched_rooms`; **không khớp phòng nào thì mặc định là cả nhà**. Cách này đúng với "tắt tất cả đèn", nhưng sai khi câu **có nêu nơi chốn** mà hệ thống không nhận ra:

1. **"bếp" đứng một mình không phải tên phòng.** `ROOM_ALIASES` ([registry.py:24](../../src/iot/registry.py)) chỉ có "phòng bếp", "nhà bếp". "Trong bếp" vì vậy không khớp phòng nào.
2. **"ở đây" không được xử lý trong lệnh nhóm.** Không biết người nói ở đâu thì "ở đây" bị bỏ qua và câu thành "tất cả đèn".

Hỏng theo hướng nguy hiểm: không hiểu nơi chốn thì **mở rộng ra cả nhà** thay vì hỏi lại.

### 2.2 Vì sao test hiện tại không bắt được

Test nhóm hiện có dùng tên phòng đầy đủ ("phòng bếp", "phòng khách"). Chỉ bộ `ha_vi` (câu gốc của Home Assistant) có "trong bếp" và "ở đây", và hai ca này đang sai.

## 3. Đã test như thế nào

- Bảng ở mục 2: `reason()` với 7 đèn đang bật, không có vị trí người nói.
- `ha_vi` dev (chỉ luật, 3 lần, `evals/results/20261124T081140Z_ha_vi_dev_rules/`): "tắt tất cả đèn trong bếp" và "tắt tất cả đèn ở đây" sai cả 3 lần.

## 4. Hướng giải

### 4.1 Đề xuất

1. **Nhận "bếp" khi đi sau giới từ chỉ nơi chốn:** "trong bếp", "ở bếp", "dưới bếp", "tại bếp" → phòng bếp. Không thêm "bếp" trần làm tên phòng, vì "đèn bếp" là tên một thiết bị cụ thể.
2. **Có nêu nơi chốn mà không hiểu thì hỏi lại, không mở rộng ra cả nhà.** Lệnh nhóm có cụm "trong / ở / tại / dưới / trên + <nơi>" mà nơi đó không khớp phòng nào và không phải cả nhà ("nhà", "cả nhà", "mọi nơi", "khắp nhà") → không chọn thiết bị nào, để hệ thống hỏi phòng.
3. **"Ở đây", "chỗ này", "phòng này" trong lệnh nhóm:** biết vị trí người nói (đã có sau lỗi 11) thì dùng phòng đó; không biết thì hỏi lại.

### 4.2 Test cần viết trước khi sửa (phải đỏ)

- [x] "Tắt tất cả đèn trong bếp." / "Tắt các đèn trong bếp." → đúng 2 đèn phòng bếp.
- [x] "Tắt tất cả đèn ở đây." không có vị trí → hỏi lại, không có hành động.
- [x] "Bật tất cả đèn ở đây." với vị trí người nói = phòng ngủ con → 2 đèn phòng ngủ con.
- [x] "Tắt tất cả đèn ở sân thượng." (nơi không có trong nhà) → hỏi lại, không tắt cả nhà.
- [x] Hồi quy: "Tắt tất cả đèn.", "… trong nhà.", "… ở mọi nơi." vẫn là cả nhà; "Tắt đèn bếp." vẫn chỉ `den_bep`; "Tắt hết đèn phòng bếp." vẫn 2 đèn.

### 4.3 Quyết định cần chốt

- [x] Đề xuất 4.1.1 (chốt 2026-11-30) (nhận "bếp" sau giới từ nơi chốn).
- [x] Đề xuất 4.1.2 (chốt 2026-11-30) (nơi chốn không hiểu thì hỏi lại).
- [x] Đề xuất 4.1.3 (chốt 2026-11-30) ("ở đây" dùng vị trí người nói, không biết thì hỏi lại).

## 5. Kết quả sửa (2026-11-30)

- `src/iot/registry.py`: thêm tên phòng bếp đi sau giới từ ("trong bếp", "ở bếp", "dưới bếp", "tại bếp", có và không dấu). "Bếp" trần vẫn không phải tên phòng.
- `src/nlu/understanding.py` (`_resolve_group_targets`): "ở đây / chỗ này / phòng này" dùng vị trí người nói, chưa biết thì không chọn thiết bị (→ hỏi lại); câu có "trong / ở / tại / dưới / trên + <nơi>" mà không khớp phòng và không phải cả nhà thì không chọn thiết bị.
- Test: `tests/test_agent_v2/test_group_scope.py` (12 test, 6 đỏ trước khi sửa). "Tắt tất cả đèn ở sân thượng" được trả lời "Nhà mình không có sân…", không tắt gì.
- Số đo: `ha_vi` dev 70.5% → **72.2%** (`evals/results/20261130T142730Z_ha_vi_dev_rules/`). 4 ca từ sai thành đúng (`HassTurnOff/area_domain/0/1`, `0/3`, `domain_only/0/3`, `0/5`); 1 ca từ đúng thành sai: “mở khóa cửa chính trong bếp” giờ hỏi lại, vì khoá cửa chính của nhà mẫu không ở bếp (nhà gốc của Home Assistant thì có). Với lệnh an ninh, hỏi lại khi phòng không khớp là an toàn hơn; không sửa kỳ vọng của bộ đo. `make test` 1213 đạt, 3 xfail; kịch bản demo giữ 10/13; `timed` dev 100%.
