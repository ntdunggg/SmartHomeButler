# Finding 17 — "Lạnh quá" lại bật điều hoà làm mát

- **Ngày ghi nhận:** 2026-11-24
- **Commit kiểm tra:** `ab1a606` (nhánh `fix/17-cold-turns-on-cooling`)
- **Mức:** Cao
- **Trạng thái:** Đã sửa (nhánh `fix/17-cold-turns-on-cooling`, chưa commit)
- **Script tái hiện:** chưa có file riêng; các lệnh thử ở mục 3

---

## 1. Đang nói về phần nào

Câu than phiền về nhiệt độ ("nóng quá", "lạnh quá", "hơi lạnh", "rét quá"). Câu đúng phải đổi nhiệt độ **theo chiều người dùng nói**: "lạnh" thì làm ấm lên (tăng nhiệt độ cài đặt), "nóng" thì làm mát đi. Hệ thống không được làm ngược lại ý người dùng.

## 2. Vấn đề tìm ra

Qua API (nhà mẫu, phòng bố mẹ, không LLM), "Lạnh quá" cho kết quả giống hệt "Nóng quá":

| Câu | Điều hoà trước | Kết quả |
|---|---|---|
| Lạnh quá. | tắt, 26°C | **bật, làm mát 24°C** |
| Lạnh quá. | bật, 22°C | **hạ xuống 20°C** (lạnh thêm) |
| Rét quá. | tắt | bật, làm mát 24°C |
| Nóng quá. | tắt | bật, làm mát 24°C |

Lý do in trong kế hoạch là `live:cam_bien_nhiet_do=28°C`.

### 2.1 Nguyên nhân gốc: cảm biến đè lên ý người dùng

`repair_environment_goal` ([environment_goal.py](../../src/agent/understanding/environment_goal.py)) được viết để **sửa đầu ra kém của mô hình** cho câu không nói rõ chiều ("nhiệt độ phòng không dễ chịu"): nó đọc cảm biến và tự quyết chiều. Nhưng hàm này chạy cả khi câu nói **đã có chiều rõ ràng**, và nó **thay hẳn** mục tiêu (`perceived_state`, `relative_change`) bằng kết quả suy từ cảm biến. Ngưỡng ở `_canonical_outcome`: ≥ 28°C là "nóng → giảm", ≤ 22°C là "lạnh → tăng".

Thử ở mức pipeline (phòng bố mẹ):

| Câu | Không có cảm biến | Cảm biến 28°C | Cảm biến 20°C |
|---|---|---|---|
| Lạnh quá (điều hoà bật 22°C) | tăng lên 24 ✅ | **giảm xuống 20** ❌ | tăng lên 24 ✅ |
| Nóng quá (điều hoà bật 22°C) | giảm xuống 20 ✅ | giảm xuống 20 ✅ | **tăng lên 24** ❌ |

Lỗi đối xứng: trời lạnh mà người dùng kêu nóng cũng bị làm ngược.

### 2.2 Cảm biến được dùng là cảm biến **ngoài trời**

`cam_bien_nhiet_do` là "Nhiệt độ ngoài trời", không gắn phòng ([registry.py:453](../../src/iot/registry.py)). Khi phòng không có cảm biến riêng, `_fresh` lấy cảm biến chung thay thế. Nhiệt độ ngoài trời không phải nhiệt độ trong phòng có điều hoà.

### 2.3 Điều hoà đang tắt mà "lạnh quá" thì vẫn bị bật

Kể cả khi chiều đúng (không có cảm biến), "Lạnh quá" với điều hoà đang tắt ra lệnh đặt 28°C. Trên thiết bị giả lập, đặt nhiệt độ cho điều hoà đang tắt sẽ **bật nó ở chế độ làm mát**. Người đang lạnh không muốn bật máy lạnh.

### 2.4 Vì sao test hiện tại không bắt được

`test_environment_goal_repair.py` chỉ thử câu **không nói chiều** ("nhiệt độ phòng khách đang không dễ chịu") với cảm biến trong phòng. Không có ca nào mà câu nói và cảm biến ngược chiều nhau.

## 3. Đã test như thế nào

- Qua API: gửi "Lạnh quá.", "Hơi lạnh.", "Rét quá.", "Nóng quá." với `speaker_location = Phòng ngủ bố mẹ`, điều hoà bố mẹ tắt hoặc đang bật 22–24°C; đọc kế hoạch và trạng thái sau.
- Qua `reason()` trực tiếp: cùng câu, ba trường hợp cảm biến (không có, 28°C, 20°C), xem `perceived_state` và `relative_change` của mục tiêu.

## 4. Hướng giải

### 4.1 Đề xuất

1. **Ý người dùng thắng cảm biến.** Câu đã nói rõ chiều (nóng/lạnh, tăng/giảm) thì `repair_environment_goal` không được đổi chiều. Cảm biến chỉ dùng để quyết chiều khi câu không nói rõ (đúng mục đích ban đầu của hàm).
2. **Không dùng cảm biến ngoài trời làm nhiệt độ trong phòng.** Với nhiệt độ, chỉ dùng cảm biến gắn đúng phòng. Ánh nắng thì vẫn dùng cảm biến chung như hiện nay.
3. **"Lạnh" mà điều hoà đang tắt thì không bật điều hoà làm mát.** Không làm gì với điều hoà, trả lời cho người dùng biết (ví dụ "Điều hoà phòng bố mẹ đang tắt rồi ạ.").

### 4.2 Test cần viết trước khi sửa (phải đỏ)

- [x] "Lạnh quá" + điều hoà bật 22°C + cảm biến 28°C → tăng nhiệt độ, không giảm.
- [x] "Nóng quá" + điều hoà bật 24°C + cảm biến 20°C → giảm nhiệt độ, không tăng.
- [x] "Lạnh quá" + điều hoà tắt → không bật điều hoà (qua API: trạng thái vẫn tắt).
- [x] Cảm biến ngoài trời không được dùng làm nhiệt độ phòng.
- [x] Hồi quy: câu không nói chiều ("nhiệt độ phòng khách đang không dễ chịu") + cảm biến trong phòng 31°C → vẫn giảm (test hiện có); TC-02 vẫn đạt.

### 4.3 Quyết định cần chốt

- [x] Đề xuất 4.1.1 (ý người dùng thắng cảm biến). Chốt 2026-11-24.
- [x] Đề xuất 4.1.2 (bỏ cảm biến ngoài trời cho nhiệt độ trong phòng). Chốt 2026-11-24.
- [x] Đề xuất 4.1.3 (chốt 2026-11-24: không làm gì, báo lại): điều hoà tắt + "lạnh" → không làm gì, báo lại. Phương án khác: bật chế độ **sưởi** (điều hoà có khả năng `hvac_mode` gồm Sưởi). Đề xuất **không làm gì**, vì bật thiết bị khi người dùng không yêu cầu là đúng loại lỗi Cao.

## 5. Kết quả sửa (2026-11-24)

- `src/agent/understanding/environment_goal.py`: câu đã nói rõ chiều nhiệt độ (nóng/lạnh, tăng/giảm) thì không sửa theo cảm biến nhiệt độ; cảm biến nhiệt độ chỉ dùng khi gắn đúng phòng, không lấy cảm biến chung (ngoài trời) thay thế. Ánh nắng, bụi, độ ẩm giữ như cũ.
- `src/agent/specialists/ac.py`: muốn ấm hơn mà điều hoà đang tắt thì không bật điều hoà (máy sưởi vẫn được bật).
- Test: 6 test pipeline (`tests/test_agent_v2/test_thermal_direction.py`), 1 test qua API (`tests/test_api/test_thermal_complaint.py`), đỏ trước khi sửa. Hai test cũ giả định "lạnh/tăng nhiệt" bật điều hoà đang tắt được sửa giữ ý định gốc: `test_light_semantics` cho điều hoà đang bật; `test_specialists_memory` dùng mục tiêu không nêu chiều.
- Số đo: `make test` 1166 đạt, 4 xfail; kịch bản demo giữ 9/13 (TC-02 vẫn đạt); `ha_vi` dev giữ 70.5%, `timed` dev giữ 100%.
- Còn lại (Thấp, để sau): câu trả lời khi không làm gì vẫn là câu chung "Mình đã hiểu mục tiêu, nhưng hiện không có thiết bị phù hợp để thực hiện.", chưa nói rõ "điều hoà đang tắt".
