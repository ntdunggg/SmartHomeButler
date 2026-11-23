# ADR-0009: Lưu câu hỏi "làm ngay không?" của lệnh có thời gian trong trường riêng `pending_timed`

- **Trạng thái:** Đã chấp nhận
- **Ngày:** 2026-11-23
- **Người quyết định:** Nhóm G10 (người dùng duyệt trong phiên sửa lỗi 02)

## Bối cảnh

[Finding 02](../findings/02-timed-commands.md), đợt 1: chưa có bộ hẹn giờ thật, nên với câu có độ trễ hoặc khoảng thời gian ("mười phút nữa tắt đèn trần phòng khách") hệ thống không chạy lệnh mà hỏi lại "Bạn muốn mình tắt đèn trần phòng khách ngay bây giờ không?". Lượt sau người dùng chỉ đáp "Ừ" hoặc "Không", nên hệ thống phải nhớ câu hỏi và lệnh đang treo trong trạng thái hội thoại (Ledger, `src/agent/schemas.py`).

Ledger đã có trường `pending_clarification`, và finding 02 §4.6 lúc đầu ghi là dùng luôn trường này. Nhưng mọi đoạn code đọc trường này đều được viết cho câu trả lời là **tên phòng hoặc thiết bị**:

- `_is_slot_answer` (`src/agent/understanding/turn_intent.py`) coi câu chỉ nêu phòng/thiết bị là câu trả lời;
- `_option_answered` (`src/agent/pipeline.py`) dò câu trả lời trong danh sách phòng đã chào;
- `_persist_pending` (`src/agent/pipeline.py`) giữ câu lệnh gốc `raw_utterance` để ghép câu trả lời vào.

Câu trả lời cho câu hỏi hẹn giờ ("Ừ", "Không", "10 phút") khác hẳn loại trên.

## Quyết định

1. Thêm trường mới `pending_timed` vào Ledger, tách khỏi `pending_clarification`. Trường này chỉ chứa lệnh đã bỏ phần thời gian (ví dụ "tắt đèn trần phòng khách"), loại câu (A/B/D) và lượt đặt câu hỏi.
2. Lượt sau, node understand kiểm tra `pending_timed` **trước** các luồng khác:
   - "Ừ" / đồng ý → chạy lệnh đã lưu theo đường thường (có kiểm tra quyền, có duyệt);
   - "Không" / từ chối → huỷ, không chạy gì;
   - câu khác → xoá `pending_timed` và xử lý như lệnh mới.
3. Luồng hỏi chọn phòng và `pending_clarification` giữ nguyên.

## Phương án đã cân nhắc

- **Dùng lại `pending_clarification`** (ghi trong finding 02 lúc đầu). Không thêm trường, ít sửa code. Bỏ vì: (a) "10 phút" có thể bị ghép vào câu lệnh gốc thành "tắt đèn … 10 phút" và số 10 lại thành độ sáng 10%, đúng lỗi đang sửa; (b) hai loại câu hỏi ghi đè nhau, hệ thống không biết đang chờ câu trả lời nào; (c) phải thêm điều kiện vào các hàm hỏi phòng đang chạy đúng, dễ làm hỏng luồng đó.

## Hệ quả

- Ledger có thêm một trường được lưu cùng hội thoại; Ledger cũ không có trường này vẫn đọc được (mặc định rỗng).
- Luồng hỏi phòng không đổi, test hiện có của luồng đó là hàng rào hồi quy.
- Đợt 2 (bộ hẹn giờ thật, bảng `scheduled_commands`) có thể dùng lại `pending_timed` cho câu hỏi "bao lâu nữa?" của loại D, hoặc bỏ trường này nếu không còn cần hỏi "làm ngay không?". Khi đó viết ADR mới.

## Nguồn

- [Finding 02](../findings/02-timed-commands.md), §4.2 quy ước 5, §4.6.
- Budzianowski et al., *MultiWOZ*; Wu et al., *TRADE* (P20 trong `docs/research.md`): theo dõi trạng thái hội thoại theo từng slot riêng.
- Rasa Pro, conversation repair patterns: `pattern_clarification` và `pattern_cannot_handle` là hai tình huống tách riêng.
