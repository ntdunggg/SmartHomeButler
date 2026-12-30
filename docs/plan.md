# Kế hoạch thực hiện

Cập nhật lần cuối: 2026-11-08 · nhánh `feature/eval-harness`

Hướng đi cố định trong [`CLAUDE.md`](../CLAUDE.md) và [ADR-0008](decisions/0008-uu-tien-theo-yeu-cau-cua-thay.md): **làm đủ 4 yêu cầu của thầy**, theo 5 bước dưới đây. Sửa lỗi chỉ phục vụ yêu cầu 1. Việc không phục vụ yêu cầu nào thì vào mục [Để sau](#để-sau).

| Nguồn liên quan | Vai trò |
|---|---|
| [`roadmap.md`](roadmap.md) | Bảng trạng thái 5 bước |
| [`findings/README.md`](findings/README.md) | Sổ lỗi: mọi lỗi đã phát hiện, mức, quyết định |
| [`decisions/`](decisions/) | Quyết định hướng đi (ADR) |
| [`../evals/`](../evals/README.md) | Bộ đo |
| [`research.md`](research.md) | Nguồn nghiên cứu, ma trận tính năng, danh sách số liệu tự đo được |

Khi xong một việc: đánh dấu ở đây, cập nhật `roadmap.md`, ghi `CHANGELOG.md`.

---

## Đã xong (nền cho yêu cầu 3)

- [x] Kết nối Gemini, sửa lỗi embedding ([ADR-0005](decisions/0005-mo-hinh-ngon-ngu.md))
- [x] Bộ khung đo `evals/` có giao thức khách quan ([ADR-0003](decisions/0003-giao-thuc-danh-gia.md))
- [x] Bộ đo `ha_vi` từ 265 câu test tiếng Việt của Home Assistant: số nền chỉ luật **67.6%** trên `dev` (176 câu)
- [x] CHANGELOG, ADR, roadmap, sổ lỗi, `CLAUDE.md`, kiểm tra trước commit

---

## ① Chốt use case demo (yêu cầu 1)

Bước quan trọng nhất: nó định nghĩa “chạy đúng” và quyết định lỗi nào là *Chặn*.

- [x] Chọn use case: 13 use case có test + 3 use case cho bước ③–⑤ → [`kich-ban-kiem-thu.md`](kich-ban-kiem-thu.md).
- [x] Mỗi use case là một test nghiệm thu qua API thật (`tests/test_usecases/`). **Hiện 15/16 đạt** (thêm TC-14 cho yêu cầu 2, TC-15 cho yêu cầu 3, TC-16 cho yêu cầu 4); 2 cái hỏng do lỗi 12, 13 (đánh dấu `xfail(strict=True)`).
- [x] Rà sổ lỗi: lỗi 01 lên **Chặn** (TC-04); ghi thêm lỗi 11 (Cao), 12 (Chặn, bước ⑤), 13.
- [x] **Thầy đã duyệt danh sách** (2026-11-23, tài liệu `docs/gui-thay/dac-ta-use-case.md`).
- [ ] Bộ câu biến thể cho từng use case (`evals/datasets/usecases.jsonl`, 5–10 cách nói) để tính độ chính xác theo use case — làm cùng bước ④.

Danh sách gợi ý ban đầu (đã chốt thành [`kich-ban-kiem-thu.md`](kich-ban-kiem-thu.md)):

| # | Use case | Thể hiện |
|---|---|---|
| 1 | Lệnh rõ ràng: “bật đèn phòng khách” | Hiểu tiếng Việt, không cần LLM |
| 2 | Câu mơ hồ: “nóng quá” → điều hoà phòng người nói | LLM đề xuất, code kiểm tra |
| 3 | Thiếu thông tin → hỏi lại phòng | Hỏi lại đúng lúc |
| 4 | Hội thoại nhiều lượt: “giảm thêm chút” | Nhớ ngữ cảnh |
| 5 | Thành viên mở khoá cửa → chờ chủ hộ duyệt | Phân quyền, duyệt |
| 6 | Trẻ em bị khoá thiết bị công suất lớn | Khoá trẻ em |
| 7 | Hai người muốn nhiệt độ khác nhau | Xung đột giữa thành viên |
| 8 | Thói quen 22h tắt đèn: phát hiện, xác nhận, tự chạy | Hằng ngày |
| 9 | Tải điện cao → chọn phương án tiết kiệm | Năng lượng |
| 10 | Bụi PM2.5 cao → đóng cửa sổ, bật máy lọc | Tự động theo môi trường |
| 11 | Lệnh tới thiết bị không có → báo không có | Từ chối đúng |
| 12 | “10 phút nữa tắt đèn” → không chạy ngay, hỏi lại | An toàn với câu có thời gian |

## ② Sửa lỗi an toàn và lỗi chặn use case (yêu cầu 1)

Mỗi lỗi đi đúng quy trình 7 bước ở cuối file.

**Phạm vi chốt 2026-11-24:** bước ② chỉ gồm lỗi 02/14 (đã xong), 11, 17, 01, 05. Xong bốn lỗi này thì sang bước ③, kể cả khi trong lúc sửa thấy thêm lỗi mức Trung bình hoặc Thấp (những lỗi đó chỉ ghi sổ). Không dò lỗi chủ động ngoài các câu của kịch bản demo; lỗi Cao mới thấy thì ghi sổ và nhóm quyết có đưa vào bước ② hay không. Dự kiến sau bước ②: khoảng 10/13 kịch bản đạt.

- [x] **Lỗi 02** (Cao), đợt 1 (xong 2026-11-23, nhánh `fix/02-timed-commands`; `timed` dev 19.0% → 100%, `ha_vi` dev 67.6% → 70.5%, TC-12 đạt; nơi treo câu hỏi theo [ADR-0009](decisions/0009-truong-pending-timed.md)): chặn thực thi ngay câu có yếu tố thời gian; tách số đi kèm `phút / tiếng / giây` trước khi bắt tham số thiết bị; hỏi “làm ngay không?”. Regex, không hassil. Chi tiết: [finding 02](findings/02-timed-commands.md).
- [x] **Lỗi 11** (Cao, TC-02; xong 2026-11-24, nhánh `fix/11-speaker-location`): vị trí người nói (loa/mic, BLE) thắng cảm biến hiện diện ở phòng khác; pipeline không đoán phòng khi vị trí mâu thuẫn. TC-02 đạt, kịch bản 8/13 → 9/13. Chi tiết: [finding 11](findings/11-speaker-location.md).
- [x] **Lỗi 17** (Cao; xong 2026-11-24, nhánh `fix/17-cold-turns-on-cooling`): “lạnh quá” không còn bật điều hoà làm mát hay hạ nhiệt độ; ý người dùng thắng cảm biến, không dùng cảm biến ngoài trời làm nhiệt độ phòng. Chi tiết: [finding 17](findings/17-cold-turns-on-cooling.md).
- [x] **Lỗi 01** (Chặn, TC-04; xong 2026-11-24, nhánh `fix/01-relative-magnitude`): sửa theo [ADR-0007](decisions/0007-buoc-nhay-tuong-doi.md); hai nhánh cho cùng con số, TC-04 đạt, kịch bản 9/13 → 10/13. Chi tiết: [finding 01](findings/01-relative-magnitude.md).
- [x] **Lỗi 05** (Cao; xong 2026-11-30, nhánh `fix/05-all-in-room`): lệnh nhóm đúng phạm vi nơi chốn; “ở đây” dùng vị trí người nói hoặc hỏi lại; `ha_vi` dev 70.5% → 72.2%. Chi tiết: [finding 05](findings/05-all-in-room.md).
- [ ] Các lỗi được đổi thành **Chặn** ở bước ①.

## ③ Giả lập kết nối thiết bị và màn hình luồng (yêu cầu 2)

- [x] **Lỗi 03** (Chặn, TC-13; xong 2026-11-30, nhánh `fix/03-device-registry-db`): kho thiết bị + phòng đọc từ DB theo từng lượt ([ADR-0002](decisions/0002-tang-thiet-bi-theo-home-assistant.md)); TC-13 đạt, kịch bản 10/13 → 11/13. Chi tiết: [finding 03](findings/03-device-registry-db.md).
- [x] Giả lập thành tiến trình riêng, nói chuyện qua MQTT, tự khai báo bằng MQTT Discovery (xong 2026-12-03, nhánh `feat/mqtt-simulator`, [ADR-0010](decisions/0010-giao-thuc-mqtt-gia-lap.md)): `make broker`, `make sim`, `make run-mqtt`; lệnh chờ xác nhận theo `request_id`; thiết bị thêm trên giao diện được giả lập tạo rồi tự khai báo về.
- [x] Màn hình luồng thực thi cho từng lệnh: câu nói → agent xử lý → quyết định và lý do → lệnh MQTT → trạng thái phản hồi → xác nhận (xong 2026-12-03, nhánh `feat/flow-screen`): tab **Luồng** trên giao diện; phản hồi `/agent/command` có trường `flow`; TC-14 đạt.
- [x] Đo lại `ha_vi` không ánh xạ (xong 2026-12-10, nhánh `feat/ha-vi-native`, [ADR-0011](decisions/0011-ha-vi-khong-anh-xa.md)): HA tiếng Việt không có nhà mẫu chung, nên đo trên 39 file tự khai báo thiết bị, mỗi file một nhà. Dev 67.3%; trên 74 câu chung, có ánh xạ 52 đúng, không ánh xạ 53 đúng.

## ④ Tab thống kê độ chính xác (yêu cầu 3)

- [x] Offline: đọc `evals/results/*/summary.json`, hiển thị độ chính xác theo bộ đo, theo nhóm, theo thời gian (xong 2026-12-10, nhánh `feat/stats-tab`, [ADR-0012](decisions/0012-chi-so-thong-ke.md)).
- [x] Online: phản hồi người dùng (đồng ý, sửa lại, tự chỉnh tay trong N phút) thành tỉ lệ thành công, tỉ lệ bị sửa, tỉ lệ hỏi lại (xong 2026-12-10): số chính là “đúng ý người dùng”; nút 👍/👎 dưới câu trả lời có thực thi; ghi cả lượt không có kế hoạch. TC-15 đạt.
- [ ] Chạy lượt Gemini của `ha_vi` trên tập `dev` mới (176 câu) để có bảng so sánh chỉ luật với LLM. Lượt dở dang trước (72/174) không chạy tiếp được vì khoá chia tập đã đổi. **Đang chạy** từ 2026-12-23, đủ 3 lần theo giao thức (chốt 2026-12-30): lần 1 xong 2026-12-30, tới nay có 237/528 lượt chấm, dự kiến xong khoảng 03–06/01/2027 vì mỗi ngày chỉ được 20 yêu cầu. Script `evals/results/.gemini_run/run.sh` tự chạy tiếp mỗi ngày.

## ⑤ Multi-agent (yêu cầu 4)

- [x] Tổ chức lại theo 4 trục của thầy ([ADR-0013](decisions/0013-multi-agent-theo-4-truc.md), thay ADR-0004): agent cá nhân (+ hoà giải), hằng ngày, phòng, cấp bậc, cộng điều phối. Thứ tự: (1) khung agent và truy vết, TC-16 — **xong 2026-12-11** (nhánh `feat/multi-agent`; số đo không đổi); (2) agent phòng — **xong 2026-12-11** (mỗi việc con do agent của phòng nó xử lý; không đề xuất thiết bị phòng khác; số đo không đổi); (3) hoà giải, TC-07 — **xong 2026-12-11** (bộ 12 xung đột kiểu MAP 12/12, cách cũ 0/12); (4) agent hằng ngày nhận lệnh hẹn giờ — **xong 2026-12-12** ([ADR-0014](decisions/0014-lenh-hen-gio.md), nhánh `feature/agent-hang-ngay`; đợt 2 của lỗi 02; TC-17 đạt; số đo không giảm). Mỗi phần đo `ha_vi`, `ha_vi_native`, `timed`, kịch bản demo không giảm.
- [x] Agent hoà giải xung đột theo [ADR-0006](decisions/0006-hoa-giai-xung-dot.md); đo theo cách của MAP (3 kịch bản × 12 xung đột).
- [x] Màn hình luồng (bước ③) hiển thị agent nào xử lý (xong 2026-12-11, TC-16).

---

## Để sau

Ghi lại để không mất, chỉ làm khi 5 bước trên xong hoặc khi một mục trở thành *Chặn*:

- Lỗi mức Trung bình và Thấp trong [sổ lỗi](findings/README.md): 04, 06, 07, 08, 09, 10, 15, 16, 18, 19, 20.
- Bộ hẹn giờ thật (đợt 2 của lỗi 02, cần ADR riêng) và trigger do người dùng đặt.
- Bộ nhớ dài hạn lưu DB.
- Dataset `relative.jsonl`, `timed.jsonl`, `catalog.jsonl` (làm cùng lúc sửa lỗi tương ứng).
- Vòng nền `automation` vẫn đọc danh mục nhà mẫu, chưa đọc kho thiết bị của hộ (lỗi 03 chỉ nối đường lệnh); bản khai báo Discovery có mục riêng `smarthomebutler` mà Home Assistant thật có thể không nhận. Ghi 2026-12-03.
- Bộ đo `evals/` chưa có trường `speaker_location` và gọi `reason()` trực tiếp, không qua Location Resolver, nên không đo được lỗi vị trí như lỗi 11. Ghi 2026-11-24.
- Bộ ca đo câu có thời gian **lấy từ nguồn ngoài** để đo độ tổng quát của lỗi 02: `timed.jsonl` (35 câu) và 30 câu thử đều do người sửa tự viết nên 100% chưa chứng minh được gì ngoài các câu đó. Ứng viên: ví dụ câu tiếng Việt trong Duckling `Time/VI/` (BSD, chưa kiểm tra có file corpus không), test `tests/vi/` của Home Assistant, hoặc thành viên nhóm tự viết khoảng 20 câu mà không xem code. Ghi 2026-11-23.
- Benchmark HomeBench, SimuHome; so ba cấu hình model; các mục đo bổ sung trong [`research.md`](research.md) mục 3.
- Khảo sát người dùng thật.

---

## Quy trình 7 bước khi sửa một lỗi

| # | Bước | Ra cái gì | Ghi ở đâu |
|---|---|---|---|
| 1 | **Finding** | Mô tả, nguyên nhân gốc, cách tái hiện | `docs/findings/NN-*.md` (mẫu `00-mau.md`) |
| 2 | **Chốt quyết định** | Trả lời các mục “Quyết định cần chốt” | Trong finding; đổi hướng thì viết ADR |
| 3 | **Ca đo** | Ca trong dataset, kỳ vọng đúng mong muốn, tag `known_bug` | `evals/datasets/*.jsonl` |
| 4 | **Đo trước** | Chạy `--split dev` | Mục *Đo lường* của CHANGELOG |
| 5 | **Test đỏ** | Test cần viết trong finding, chạy phải thất bại | `tests/` |
| 6 | **Sửa** | Test xanh, `make test` xanh | code |
| 7 | **Đo sau và đóng** | Chạy lại bộ đo, bỏ `known_bug`, trạng thái **Đã sửa** kèm commit | Sổ lỗi, finding, CHANGELOG, roadmap |

Không chạy `--split holdout` trong lúc sửa; holdout chỉ chạy khi lấy số liệu cuối.

## Quyết định đang chờ

| Quyết định | Ai chốt | Cần trước |
|---|---|---|
| Hạn demo / nộp | Thầy | Xếp lịch cả kế hoạch |
| Góp ý về cách chia 4 trục ([ADR-0013](decisions/0013-multi-agent-theo-4-truc.md)) và agent hoà giải ([ADR-0006](decisions/0006-hoa-giai-xung-dot.md)) | Thầy | ⑤ (nhóm đã chốt để làm trước) |
| Giới hạn hẹn giờ, quy tắc chạy bù, cặp hành động nghịch đảo (lỗi 02 đợt 2) | Nhóm | Bộ hẹn giờ thật |

Đã chốt: phạm vi chỉ mô phỏng, tầng thiết bị theo Home Assistant ([ADR-0002](decisions/0002-tang-thiet-bi-theo-home-assistant.md), thầy chốt 2026-11-30); thứ tự bước ③: lỗi 03 → giả lập MQTT → màn hình luồng; từ mức độ và `magnitude` dạng chuỗi (lỗi 01, 2026-11-24); danh sách use case demo (thầy duyệt 2026-11-23, [`kich-ban-kiem-thu.md`](kich-ban-kiem-thu.md)); bước nhảy tương đối 15/30/50 ([ADR-0007](decisions/0007-buoc-nhay-tuong-doi.md)); lỗi 02 đợt 1 chỉ chặn thực thi ngay, dùng regex; thứ tự ưu tiên 5 bước ([ADR-0008](decisions/0008-uu-tien-theo-yeu-cau-cua-thay.md)).

## Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Mỗi lần đo lại ra lỗi mới, bị cuốn vào sửa lỗi | Luật ở `CLAUDE.md` mục 2: ghi sổ, chỉ sửa Cao và Chặn |
| Quota Gemini miễn phí | Chạy `rules` trước; `--min-interval`, `--resume`; Ollama cho phần chạy nhiều |
| Chuyển 13 file khỏi `DEVICE_SPECS` làm vỡ nhiều chỗ | Mỗi file một commit, test xanh từng bước, đo `ha_vi` sau mỗi nhóm |
| Chỉnh code theo chính bộ đo | Chỉ nhìn `dev`; holdout một lần, có ghi sổ |
