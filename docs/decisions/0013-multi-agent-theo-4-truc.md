# ADR-0013: Multi-agent chia theo 4 trục của thầy

- **Trạng thái:** Đã chấp nhận (nhóm chốt 2026-12-11; chờ thầy góp ý)
- **Ngày:** 2026-12-11
- **Người quyết định:** Nhóm G10
- **Thay thế:** [ADR-0004](0004-multi-agent.md)

## Bối cảnh

Yêu cầu 4 của thầy: multi-agent, **chia theo cá nhân, hằng ngày, theo phòng, theo cấp bậc**. ADR-0004 đề xuất 8 agent, mỗi agent dựa vào một bài báo. Khi rà lại cơ sở (2026-12-11):

- Chỉ một nửa số agent của ADR-0004 khớp thẳng với 4 trục; Butler, Energy, Q&A không thuộc trục nào.
- Các bài báo là tiền lệ cho từng **kiểu** agent, phần lớn ở mức "Hạn chế" trong `docs/research.md` (P6, P9, P12, P13 là demo hoặc mới đọc tóm tắt). Không bài nào đánh giá cách ghép 8 agent đó.
- P3 (Auto-SLURP) cho thấy các framework multi-agent phổ biến chỉ đúng 21–46% end-to-end: chia thêm agent không tự làm hệ thống đúng hơn.

Vì vậy căn cứ chính của cách chia phải là yêu cầu của thầy, còn số đo phải chứng minh việc tổ chức lại không làm hệ thống tệ đi.

## Quyết định

1. **Bốn agent theo bốn trục**, cộng một bộ điều phối:

   | Trục của thầy | Agent | Trách nhiệm | Dựa trên module có sẵn |
   |---|---|---|---|
   | Theo cá nhân | **Agent cá nhân** (mỗi thành viên một agent) và **hoà giải** giữa các agent cá nhân | Sở thích, bộ nhớ, học từ phản hồi của từng người; khi nhiều người muốn khác nhau thì hoà giải ([ADR-0006](0006-hoa-giai-xung-dot.md)) | `retrieve_memory`, `infer_preferences`, bandit, `memory_update`, `rl_update`, `planning/conflict.py` |
   | Hằng ngày | **Agent hằng ngày** | Thói quen theo giờ, đề xuất và tự chạy thói quen, lệnh hẹn giờ (đợt 2 của lỗi 02) | `memory/habits.py`, `services/automation.py`, `PendingSuggestion` |
   | Theo phòng | **Agent phòng** (mỗi phòng một agent) | Chọn thiết bị trong phòng mình và đề xuất cách làm, giao cho các specialist theo loại thiết bị | `specialists/`, `manager_plan`, `specialists_aggregate` |
   | Theo cấp bậc | **Agent cấp bậc** | Quyền theo vai trò (chủ hộ > thành viên > trẻ em), duyệt, khoá trẻ em; có quyền phủ quyết mọi đề xuất | `permissions.py`, `deterministic_validate`, `policy_gate`, phê duyệt |
   | (hạ tầng) | **Điều phối** | Hiểu câu (LLM chỉ ở đây và ở phần trả lời câu hỏi), chia việc cho các agent, trả lời | `understand`, `clarify`, `answer`, `update_ledger` |

2. **Năng lượng** không thành agent riêng: là ràng buộc mà agent phòng phải tôn trọng khi đề xuất (giữ `energy_optimizer`, lý do riêng: TC-09, P7, P8). **Hỏi đáp** là một phần của điều phối.
3. Agent giao tiếp qua trạng thái chung (Ledger) và đề xuất có cấu trúc; agent cấp bậc luôn được hỏi cuối cùng trước khi thực thi. Quyết định cuối vẫn do code tất định ([ADR-0001](0001-llm-de-xuat-code-kiem-tra.md)).
4. **Truy vết:** mỗi bước trên màn hình luồng ghi agent nào làm và vì sao (TC-16).

## Phương án đã cân nhắc

- **Giữ 8 agent của ADR-0004:** nhiều agent không ứng với trục nào của thầy, cơ sở là bài báo mức "Hạn chế".
- **Mỗi trục một LLM agent tự do:** xem ADR-0001 và P3.
- **Chỉ đổi tên module, không đổi luồng:** không thể hiện được cá nhân / phòng / cấp bậc như những bên tham gia riêng.

## Hệ quả

Làm theo thứ tự, mỗi phần có số đo:

1. **Khung agent và truy vết** (TC-16): bọc các node hiện có thành 5 agent; màn hình luồng nhóm theo agent. Số đo: `ha_vi`, `ha_vi_native`, `timed`, kịch bản demo **không giảm** so với trước.
2. **Agent phòng:** đề xuất theo từng phòng thay vì theo loại thiết bị toàn nhà. Số đo như trên.
3. **Hoà giải** theo ADR-0006 (mở TC-07). Số đo theo cách của MAP: 3 kịch bản gia đình × 12 xung đột, so với `conflict.py` hiện tại.
4. **Agent hằng ngày** nhận lệnh hẹn giờ (đợt 2 của lỗi 02) nếu còn thời gian.

ADR-0004 chuyển sang *Bị thay thế*.

## Nguồn

- Yêu cầu 4 của thầy ([ADR-0008](0008-uu-tien-theo-yeu-cau-cua-thay.md)).
- `docs/research.md`: P3 (Auto-SLURP), P6 (HearthNet), P7 (Agentic HEMS), P8 (HEMA), P9, P12 (MAP), P13, P14.
