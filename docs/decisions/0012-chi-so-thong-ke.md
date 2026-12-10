# ADR-0012: Chỉ số của tab thống kê độ chính xác

- **Trạng thái:** Đã chấp nhận (nhóm duyệt 2026-12-10)
- **Ngày:** 2026-12-10
- **Người quyết định:** Nhóm G10

## Bối cảnh

Yêu cầu 3 của thầy: thống kê được độ chính xác của agent **so với mong muốn người dùng**. Có hai nguồn số liệu:

- **Offline:** kết quả bộ đo `evals/results/*/` (`summary.json`, `manifest.json`), theo giao thức [ADR-0003](0003-giao-thuc-danh-gia.md).
- **Online:** dữ liệu khi dùng thật trong DB: lịch sử hành động (`ActionLog`, có nguồn agent / người dùng / tự động), phản hồi (`LearningFeedback`: đồng ý, không sửa, sửa nhẹ, từ chối).

Hiện trạng còn thiếu: lượt agent chỉ hỏi lại hoặc chỉ trả lời **không được ghi** (chỉ lượt có kế hoạch mới có `AuditEnvelope`), và giao diện **chưa có nút phản hồi**.

## Quyết định

1. **Offline:** API đọc `evals/results/*/`; tab hiển thị lần đo mới nhất của mỗi bộ đo (theo bộ đo, tập `dev`/`holdout`, chế độ luật/LLM): độ chính xác trung bình ± độ lệch, số ca, độ trễ, tỉ lệ gọi LLM, commit; độ chính xác theo nhóm (tag); và biểu đồ theo thời gian của mỗi bộ đo. Lần đo trên worktree chưa commit được đánh dấu rõ.
2. **Online**, theo từng hộ, trong 7 ngày gần nhất (chọn được 1/7/30 ngày):
   - **Độ chính xác theo mong muốn người dùng** (số chính): trong các lệnh agent đã thực thi, tỉ lệ **không** bị người dùng từ chối và **không** bị người dùng tự chỉnh tay cùng thiết bị trong 5 phút sau đó.
   - **Tỉ lệ bị sửa tay trong 5 phút:** hành động agent đã thực thi mà cùng thiết bị có thao tác tay (nguồn người dùng) trong 5 phút.
   - **Tỉ lệ thực thi thành công:** hành động của agent thành công (kể cả "không cần đổi") / mọi hành động agent gửi đi.
   - **Tỉ lệ hỏi lại:** lượt agent hỏi lại / mọi lượt.
   - **Phản hồi rõ ràng:** số đồng ý, sửa nhẹ, từ chối từ nút phản hồi.
3. **Ghi mọi lượt:** lượt không có kế hoạch (hỏi lại, trả lời, huỷ) cũng ghi `AuditEnvelope` với kết quả của lượt, để tính tỉ lệ hỏi lại.
4. **Nút phản hồi 👍 / 👎** dưới mỗi câu trả lời có thực thi, gửi `/agent/feedback` (đã có) với `execution_id`.
5. Ngưỡng 5 phút là tham số cấu hình (`STATS_CORRECTION_WINDOW_MIN`).

## Phương án đã cân nhắc

- **Chỉ dùng nút phản hồi:** người dùng ít bấm, số liệu thưa; thao tác tay sau lệnh là phản hồi ngầm có sẵn (cách MAP và HEMA đánh giá, P12, P8).
- **Bảng log riêng cho mỗi lượt:** thêm bảng mới trong khi `AuditEnvelope` đã có đúng mục đích "vết quyết định của cả lượt".

## Hệ quả

- Số online chỉ có ý nghĩa khi có người dùng thật hoặc giả lập; demo cần một kịch bản dùng thử (TC-15).
- Lệnh do automation chạy không tính vào độ chính xác của agent hội thoại.

## Nguồn

- [ADR-0003](0003-giao-thuc-danh-gia.md); `docs/research.md` P8 (HEMA), P12 (MAP).
