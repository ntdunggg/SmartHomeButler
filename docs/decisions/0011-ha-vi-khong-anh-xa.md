# ADR-0011: Bộ đo ha_vi không ánh xạ — mỗi file test của Home Assistant là một nhà riêng

- **Trạng thái:** Đã chấp nhận (nhóm duyệt 2026-12-10)
- **Ngày:** 2026-12-10
- **Người quyết định:** Nhóm G10

## Bối cảnh

Plan bước ③ có mục "đo lại `ha_vi` với nhà mẫu gốc của HA (không ánh xạ)" làm bằng chứng cho việc sửa kho thiết bị (lỗi 03). Khi làm thì thấy giả định sai: test tiếng Việt của Home Assistant (`OHF-Voice/intents`, `tests/vi`, commit `b1e9b989`) **không có nhà mẫu chung** (không có `_fixtures.yaml`). 39 file tự khai báo thiết bị (`entities`) và khu vực của riêng file; 100/265 câu nằm trong file không khai báo thiết bị nào (HA chỉ kiểm tra nhận đúng ý định), nên không có thiết bị để chấm.

[ADR-0003](0003-giao-thuc-danh-gia.md) quy định cách đánh giá; ADR này thêm một bộ đo, không đổi bộ cũ.

## Quyết định

1. Thêm bộ đo `evals/datasets/ha_vi_native.jsonl`, sinh bởi `evals/convert_ha_vi_native.py`. Câu giữ nguyên chữ của HA. Mỗi file có `entities` thành một **nhà riêng**, ghi vào trường `house` của từng ca (khu vực + thiết bị với đúng tên của HA).
2. Bộ đo (`evals/run.py`) đặt nhà của ca làm danh mục thiết bị trong lúc chạy ca (`use_catalog`, lỗi 03). Khả năng và trạng thái đầu của thiết bị lấy từ khuôn của loại thiết bị; tên gọi là chính tên thiết bị, như thiết bị người dùng tự thêm.
3. Câu trong file không khai báo thiết bị bị bỏ qua và đếm trong đầu file dataset. Loại thiết bị chưa có khuôn trong thư viện (van, quạt trần, scene, script) thành ca "lệnh không hợp lệ".
4. Kỳ vọng tính bằng đúng hàm `expectation()` của `ha_vi`, để hai bộ so được trên cùng câu.
5. `ha_vi` (có ánh xạ) giữ nguyên, vẫn là số chính để so theo thời gian; `ha_vi_native` dùng để kiểm tra agent hiểu tên thiết bị chưa từng thấy.

## Phương án đã cân nhắc

- **Tự dựng một "nhà gốc" cho 100 câu không có thiết bị:** thực chất là một bảng ánh xạ khác, không còn là "không ánh xạ".
- **Bỏ mục đo này:** mất bằng chứng định lượng cho lỗi 03; chỉ còn TC-13, TC-14 và test API.

## Hệ quả

- Tập dev của `ha_vi_native` (chỉ luật, 2026-12-10): 67.3%. Trên 74 câu có ở cả hai bộ: có ánh xạ đúng 52, không ánh xạ đúng 53. Agent hiểu tên thiết bị lạ tốt ngang tên đã quen; số chung thấp hơn `ha_vi` vì tập câu khác (nhiều câu đổi màu đèn, nhiệt độ màu, scene, van).
- Ca của bộ đo có thể mang `house`; bộ đo khác dùng lại được.

## Nguồn

- OHF-Voice/intents `tests/vi` (CC-BY-4.0), `tests/test_language_sentences.py` (file `_fixtures.yaml` là tuỳ chọn).
- [Finding 03](../findings/03-device-registry-db.md), [ADR-0003](0003-giao-thuc-danh-gia.md).
