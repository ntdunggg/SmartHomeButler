# Finding 12 — Không phát hiện và không hoà giải sở thích khác nhau giữa thành viên cùng phòng

- **Ngày ghi nhận:** 2026-12-11 (dòng sổ lỗi có từ trước)
- **Commit kiểm tra:** `487bf57` (nhánh `feat/mediator`)
- **Mức:** Chặn (TC-07; yêu cầu 4, trục "theo cá nhân")
- **Trạng thái:** Đã sửa (nhánh `feat/mediator`, chưa commit)
- **Script tái hiện:** `test_tc07_xung_dot_so_thich` trong `tests/test_usecases/test_usecases.py` (chạy với `--runxfail`)

---

## 1. Đang nói về phần nào

TC-07: bố thích điều hoà 26°C, mẹ thích 24°C (bảng `preferences`, seed). Mẹ ở phòng ngủ bố mẹ nói "Bật điều hoà phòng bố mẹ." Đúng: điều hoà bật, hệ thống nhận ra hai người dùng chung phòng muốn khác nhau, dung hoà 25°C và nói rõ vì sao.

Theo [ADR-0013](../decisions/0013-multi-agent-theo-4-truc.md), đây là việc của **hoà giải** trên trục "theo cá nhân": khi các agent cá nhân muốn khác nhau thì phải có bên dung hoà ([ADR-0006](../decisions/0006-hoa-giai-xung-dot.md)).

## 2. Vấn đề tìm ra

Qua API (không LLM):

| Câu | Kết quả |
|---|---|
| Mẹ: "Bật điều hoà phòng bố mẹ." | `turn_on`, **không đặt nhiệt độ** (giữ 26°C cũ), không có xung đột |
| Bố: cùng câu | như trên |
| Mẹ: "Đặt điều hoà phòng bố mẹ 22 độ." | đặt 22°C, không nhắc bố thích 26°C |

### 2.1 Nguyên nhân gốc

1. **Sở thích thành viên không được dùng.** Bảng `preferences` chỉ được đọc để hiển thị hồ sơ (`memory/profile.py`). Đường lệnh không đọc nó; specialist điều hoà chỉ dùng sở thích học từ bandit và bộ nhớ của **người nói**.
2. **Không có khái niệm "ai dùng chung phòng".** Người dùng có `home_room` / `private_room` (bố và mẹ cùng phòng ngủ bố mẹ) nhưng không bước nào hỏi "lệnh này ảnh hưởng tới ai khác".
3. **`conflict.py` không có loại xung đột sở thích.** Nó chỉ bắt lãng phí, mâu thuẫn trong cùng kế hoạch, an toàn, và lệnh trùng **đúng giờ** thói quen của người khác.

### 2.2 Vì sao test hiện tại không bắt được

Không có test nào có hai người cùng phòng với sở thích khác nhau; TC-07 đang `xfail`.

## 3. Đã test như thế nào

Bảng mục 2: gọi `/api/v1/agent/command` với tài khoản mẹ và bố, `speaker_location = Phòng ngủ bố mẹ`, xem `plan` và `conflicts`.

## 4. Hướng giải

### 4.1 Đề xuất: agent hoà giải theo ADR-0006, phạm vi đợt này là sở thích dạng số

Theo quy trình MAP (Reflection → Analysis → Feedback), chạy sau khi có kế hoạch, trước bước quyền:

1. **Reflection (thu thập):** với mỗi lệnh chỉnh thiết bị có giá trị số trong sở thích (`air_conditioner.temperature`, `light.brightness`), tìm **những người dùng chung phòng** của thiết bị (`home_room` hoặc `private_room` trùng phòng) và sở thích của họ, đọc thẳng từ DB.
2. **Analysis (phân tích):** chỉ hoà giải khi có từ 2 người trở lên và sở thích lệch quá ngưỡng (nhiệt độ > 1°C, độ sáng > 15%).
   - **Lệnh không nêu số** ("bật điều hoà"): đặt **giá trị dung hoà** = trung bình có trọng số của sở thích các bên (trọng số bằng nhau ở đợt này), làm tròn về phía **tiết kiệm điện** (điều hoà làm mát: làm tròn lên). Bố 26, mẹ 24 → 25°C.
   - **Lệnh nêu số** ("đặt 22 độ"): giữ số người dùng nói (ý rõ ràng thắng), chỉ **báo** lệch với sở thích người kia.
   - **Đã có thoả thuận** cho đúng phòng và đúng những người đó: dùng luôn thoả thuận.
3. **Feedback (ghi nhớ):** sau khi thực thi một giá trị dung hoà, lưu **thoả thuận** (bảng mới `mediation_agreements`: hộ, phòng, khoá sở thích, những người liên quan, giá trị). Lần sau dùng lại, không tính lại. Người trong cuộc chỉnh tay hoặc 👎 trong cửa sổ của ADR-0012 thì xoá thoả thuận đó.
4. **Giải thích:** câu trả lời nói rõ "Bố thích 26°C, mẹ thích 24°C nên mình đặt 25°C." (tất định; LLM chỉ dùng để viết lại câu, đợt này chưa dùng).
5. Xung đột được trả trong `conflicts` (loại mới `PREFERENCE`, không chặn) và hiện trên tab Luồng dưới Agent cá nhân.

Ngoài phạm vi đợt này (ghi *Để sau*): xung đột lịch / thói quen ngược thói quen, trọng số theo độ linh hoạt (Sensors 2024, mới đọc tóm tắt), dùng sở thích khi chỉ có một người trong phòng.

### 4.2 Đo theo cách của MAP

Bộ xung đột cài sẵn: **3 hộ × 4 xung đột = 12** (phạm vi sở thích dạng số): điều hoà và đèn; lệnh không số và có số; ba người cùng phòng; có thoả thuận từ trước. Mỗi xung đột chấm hai thứ: **phát hiện** đúng và **giải quyết** đúng giá trị mong đợi. So `conflict.py` hiện tại với agent hoà giải. Chạy bằng pytest qua API thật (bộ đo `evals/` không đi qua DB nên không dùng được).

### 4.3 Test cần viết trước khi sửa (phải đỏ)

- [x] TC-07: mẹ "Bật điều hoà phòng bố mẹ." → 25°C, có xung đột `PREFERENCE`, câu trả lời nhắc bố.
- [x] Mẹ "Đặt điều hoà phòng bố mẹ 22 độ." → 22°C, có xung đột (báo, không chặn).
- [x] Phòng chỉ một người (phòng con có hai con nhưng chỉ con lớn có sở thích) → không hoà giải.
- [x] Lệnh thứ hai cùng phòng dùng lại thoả thuận đã lưu.
- [x] Bộ 12 xung đột: số phát hiện / giải đúng của `conflict.py` và của agent hoà giải.

### 4.4 Quyết định cần chốt

- [x] Phạm vi đợt này: sở thích dạng số (điều hoà, đèn), như 4.1.
- [x] Lệnh nêu số: ý rõ ràng thắng, chỉ báo.
- [x] Làm tròn về phía tiết kiệm điện.
- [x] Bảng `mediation_agreements` và quy tắc xoá thoả thuận khi bị chỉnh tay / 👎.

## 5. Kết quả sửa (2026-12-11)

- `src/services/mediation.py`: agent hoà giải (Reflection → Analysis → Feedback) cho nhiệt độ điều hoà và độ sáng đèn; gọi trong `agent_runner` ngay sau khi dựng bước thực thi, trước bước kiểm tra xung đột cũ. Câu có con số = giữ số, chỉ báo; không có số = giá trị dung hoà làm tròn về phía tiết kiệm điện; có thoả thuận = dùng lại.
- Bảng mới `mediation_agreements`; xoá thoả thuận khi chỉnh tay thiết bị trong cửa sổ của ADR-0012 (`api/devices.py`) hoặc khi 👎 (`api/agent.py`).
- Loại xung đột mới `preference` (không chặn), có trường `resolution` (`compromise` / `agreement` / `explicit_kept`) trong phản hồi; lời giải thích nằm trong câu trả lời và trên tab Luồng (Agent cá nhân).
- Test: 5 test hoà giải (`tests/test_api/test_mediation.py`), TC-07 gỡ `xfail` và đạt.

**Bộ đo kiểu MAP** (`tests/test_api/test_mediation_benchmark.py`, 3 hộ × 4 xung đột, qua API thật, không LLM):

| | Phát hiện xung đột | Thiết bị đúng giá trị mong đợi |
|---|---|---|
| Cách cũ (không hoà giải) | 0/12 | 6/12 (trùng hợp: điều hoà vốn ở 26°C, hoặc câu tự nêu số) |
| Agent hoà giải | **12/12** | **12/12** |

Lưu ý khi báo cáo: 12 xung đột do chính nhóm viết cùng lúc với agent (giống lưu ý về bộ `timed` của lỗi 02), nên 12/12 chỉ chứng minh agent làm đúng thiết kế, chưa chứng minh tổng quát. Hai ca lúc đầu sai là do đề bài viết sai (con lớn không có quyền với đèn phòng khách; lệch 1°C không vượt ngưỡng), đã sửa đề bài, không sửa agent. Chưa so với một LLM đơn lẻ như MAP (cần quota Gemini).

Số đo khác không đổi: `ha_vi` dev 72.2%, `ha_vi_native` 67.3%, `timed` 100%; kịch bản demo **15/16**; `make test` 1272 đạt, 1 xfail.
