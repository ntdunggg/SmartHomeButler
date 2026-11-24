# Finding 11 — "Nóng quá" ở phòng bố mẹ lại chỉnh điều hoà phòng khách

- **Ngày ghi nhận:** 2026-11-24
- **Commit kiểm tra:** `4897977` (nhánh `fix/11-speaker-location`, cắt từ `fix/02-timed-commands`)
- **Mức:** Cao
- **Trạng thái:** Đã sửa (nhánh `fix/11-speaker-location`, chưa commit)
- **Script tái hiện:** test nghiệm thu `test_tc02_cau_mo_ho_theo_vi_tri` trong `tests/test_usecases/test_usecases.py` (chạy với `--runxfail`)

---

## 1. Đang nói về phần nào

TC-02: bố đang ở phòng ngủ bố mẹ, ứng dụng gửi `speaker_location = "Phòng ngủ bố mẹ"`, bố nói "Nóng quá." Kết quả đúng là điều hoà phòng bố mẹ bật và đặt ≤ 26°C, còn điều hoà phòng khách giữ nguyên.

Phần liên quan là cách hệ thống xác định **người nói đang ở phòng nào**:

1. API nhận `speaker_location` (tín hiệu từ loa/mic hoặc từ ứng dụng).
2. `agent_runner` gộp tín hiệu này với cảm biến hiện diện các phòng bằng Location Resolver.
3. Pipeline dùng phòng tìm được để chọn thiết bị cho câu mơ hồ.

## 2. Vấn đề tìm ra

Kết quả thực tế qua API (nhà mẫu, chế độ không LLM): kế hoạch là `dieu_hoa_phong_khach set_temperature 24`, lý do `live:cam_bien_nhiet_do=28°C`. Điều hoà phòng khách bật lên, điều hoà phòng bố mẹ vẫn tắt.

Có hai nguyên nhân nối tiếp nhau.

### 2.1 Location Resolver coi người khác ở phòng khách là "mâu thuẫn" với vị trí người nói

Nhà mẫu có cảm biến hiện diện `hien_dien_phong_khach = 1` (có người ở phòng khách). `resolve_location` ([location_resolver.py:115](../../src/services/location_resolver.py)) cộng trọng số theo phòng:

| Tín hiệu | Phòng | Trọng số |
|---|---|---|
| `capture_device` (vị trí ứng dụng gửi lên) | Phòng ngủ bố mẹ | 0.7 |
| `presence_sensor` | Phòng khách | 0.6 |

Độ tin cậy là 0.7 / (0.7 + 0.6) = 0.538, thấp hơn ngưỡng 0.6 ([location_resolver.py:25](../../src/services/location_resolver.py)), nên `room = None`. Vị trí bố gửi lên bị bỏ.

Gốc của lỗi là **cảm biến hiện diện chỉ cho biết phòng có người, không cho biết người đó là ai**. Nhà có nhiều thành viên thì người ở phòng khách thường là người khác. Gộp hai tín hiệu này như hai ý kiến về *cùng một người* là sai về bản chất. Chính code đã phân biệt điều này ở chỗ khác: `goal_author.py:41` coi `capture_device`, `ble`, `client` là nguồn **gắn với danh tính** người nói, còn hiện diện là `anonymous_presence`.

### 2.2 Mất vị trí thì pipeline lấy phòng duy nhất có người làm phòng mặc định

Ý định trong resolver là "mâu thuẫn thì để pipeline hỏi lại". Nhưng [pipeline.py:163](../../src/agent/pipeline.py) có nhánh: khi không có `speaker_location` và không có `focus_room`, nếu đúng **một** phòng có cảm biến hiện diện báo có người thì dùng phòng đó làm `focus_room`. Phòng đó là phòng khách, nên câu "nóng quá" của bố chỉnh điều hoà phòng khách thay vì hỏi lại.

Hai tầng mâu thuẫn ý định với nhau: resolver muốn hỏi lại, pipeline lại đoán bằng đúng tín hiệu mà resolver vừa coi là mâu thuẫn.

### 2.3 Vì sao test hiện tại không bắt được

- `test_conflicting_signals_are_uncertain_and_ask` ([test_location_resolver.py:41](../../tests/test_services/test_location_resolver.py)) khẳng định chính hành vi 2.1 là đúng (vị trí gửi lên khác phòng có người → không đủ tin cậy).
- Test pipeline gọi `reason()` trực tiếp với `speaker_location` đã chốt, không đi qua resolver, nên đúng: "Nóng quá" + phòng bố mẹ → điều hoà phòng bố mẹ.
- Chỉ test nghiệm thu TC-02 đi qua API thật, và nó đang `xfail`.

## 3. Đã test như thế nào

Qua API thật (`/api/v1/agent/command`), nhà mẫu của test, đổi giá trị cảm biến hiện diện phòng khách:

| Hiện diện phòng khách | `speaker_location` | Ước lượng vị trí | Kế hoạch |
|---|---|---|---|
| 1 (mặc định) | Phòng ngủ bố mẹ | `None`, 0.538 | ❌ điều hoà **phòng khách** 24°C |
| 0 | Phòng ngủ bố mẹ | bố mẹ, 0.7 | ✅ điều hoà phòng bố mẹ 24°C |
| 1 | không gửi | phòng khách, 0.6 | điều hoà phòng khách 24°C |
| 0 | không gửi | `None` | điều hoà phòng bố mẹ (phòng riêng của bố theo hồ sơ) |
| 1 | Phòng khách | phòng khách, 1.0 | ✅ điều hoà phòng khách |

Gọi `reason()` trực tiếp (không qua resolver) với `speaker_location = "Phòng ngủ bố mẹ"`: "Nóng quá" và "Hơi nóng" đều chọn đúng điều hoà phòng bố mẹ.

## 4. Hướng giải

### 4.1 Tham chiếu

- Home Assistant Assist (P16) dùng **khu vực của thiết bị thu âm** (voice satellite) làm ngữ cảnh mặc định cho lệnh không nêu phòng. Cảm biến hiện diện không tham gia chọn phòng cho người nói. Đây là đọc theo tài liệu HA, chưa đối chiếu code.
- Trong code hiện có, `goal_author` đã xếp nguồn gắn danh tính (`capture_device`, `ble`, `client`) trên hiện diện ẩn danh.

### 4.2 Đề xuất

1. **Tín hiệu gắn danh tính thắng hiện diện ẩn danh.** Khi có `capture_device` (hoặc BLE), resolver lấy phòng đó. Cảm biến hiện diện ở phòng khác không kéo độ tin cậy xuống. Hiện diện ở **cùng** phòng vẫn được cộng thêm. Hiện diện chỉ được dùng để đoán khi không có tín hiệu gắn danh tính nào.
2. **Hai tín hiệu gắn danh tính chỉ về hai phòng khác nhau** (ví dụ loa và BLE) mới là mâu thuẫn thật → `room = None` → hỏi lại.
3. **Pipeline không được đoán đè khi resolver đã kết luận mâu thuẫn.** Nhánh ở `pipeline.py:163` chỉ chạy khi không hề có tín hiệu vị trí, không chạy khi resolver đã trả "mâu thuẫn".

### 4.3 Test cần viết trước khi sửa (phải đỏ)

- [x] Resolver: capture = bố mẹ, hiện diện = phòng khách → phòng bố mẹ, đủ tin cậy.
- [x] Resolver: capture = bố mẹ, hiện diện = bố mẹ + phòng khách → phòng bố mẹ.
- [x] Resolver: capture = bố mẹ, BLE = phòng khách → `None` (mâu thuẫn thật).
- [x] API: TC-02 đạt (gỡ `xfail`); điều hoà phòng khách không đổi.
- [x] Vị trí mâu thuẫn thật → hỏi lại phòng, không có hành động (test ở mức pipeline, vì API hiện chỉ nhận một nguồn vị trí).
- [x] Hồi quy: chỉ có hiện diện một phòng, không gửi vị trí → vẫn dùng phòng đó (giữ hành vi hiện tại, xem 4.4); hai phòng có người, không gửi vị trí → không đoán.
- [x] Sửa `test_conflicting_signals_are_uncertain_and_ask` theo quyết định 4.4 (nó đang khẳng định hành vi sai).

### 4.4 Quyết định cần chốt

- [x] **Capture thắng hiện diện phòng khác** (đề xuất 4.2.1; chốt 2026-11-24). Đổi ý định đã ghi trong test hiện có, nên cần ghi lại; nhỏ nên ghi trong finding này, không cần ADR riêng, trừ khi nhóm muốn.
- [x] **Giữ việc đoán bằng phòng duy nhất có người khi không có tín hiệu vị trí nào; không đoán khi resolver đã kết luận mâu thuẫn** (chốt 2026-11-24). Đề xuất giữ ở đợt này: khi không có tín hiệu gắn danh tính, phòng duy nhất có người là đoán hợp lý nhất, và đổi nó ảnh hưởng tới nhiều use case khác. Ghi rủi ro: nhà nhiều người thì đoán này có thể sai.

### 4.5 Bộ đo

Bộ đo `evals/` gọi `reason()` trực tiếp, không đi qua resolver, và chưa có trường `speaker_location`, nên không đo được lỗi này. Số đo trước và sau lấy từ test nghiệm thu TC-02 và các test resolver ở 4.3. Thêm trường vị trí vào bộ đo để vào mục *Để sau*.

## 5. Ghi nhận thêm khi điều tra

- "Lạnh quá" ở phòng bố mẹ (điều hoà đang tắt) → **bật điều hoà, chế độ làm mát, 24°C** (lỗi 17, Cao).
- "Bật điều hoà." khi đã gửi `speaker_location` vẫn hỏi lại phòng (lỗi 18, Thấp).

## 6. Kết quả sửa (2026-11-24)

- `src/services/location_resolver.py`: có nguồn gắn danh tính (`capture_device`, `ble`) thì chỉ xét các phòng nguồn đó chỉ tới; hiện diện cùng phòng cộng thêm, hiện diện phòng khác ghi vào bằng chứng là "bỏ qua". Trường mới `LocationEstimate.conflict` khi các nguồn gắn danh tính chỉ về nhiều phòng.
- `src/services/agent_runner.py`, `src/services/nlu_gateway.py`: khi mâu thuẫn, truyền `speaker_location_source="conflict"`.
- `src/agent/pipeline.py`: không lấy phòng duy nhất có người làm `focus_room` khi nguồn vị trí là `conflict`.
- Test: 3 test resolver mới, 2 test cũ khẳng định hành vi sai được viết lại theo quyết định 4.4, 3 test pipeline mới (`tests/test_agent_v2/test_speaker_location.py`), gỡ `xfail` của TC-02.
- Số đo: TC-02 hỏng → đạt; kịch bản demo 8/13 → 9/13; `make test` 1159 đạt, 4 xfail; `ha_vi` dev giữ 70.5% (`evals/results/20261124T020039Z_ha_vi_dev_rules/`, bộ đo này không đi qua resolver nên không kỳ vọng thay đổi).
