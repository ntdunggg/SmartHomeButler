# ADR-0014: Agent hằng ngày lên lịch và chạy lệnh hẹn giờ

- **Trạng thái:** Đã chấp nhận (nhóm duyệt 2026-12-12)
- **Ngày:** 2026-12-12
- **Người quyết định:** Nhóm G10

## Bối cảnh

[ADR-0013](0013-multi-agent-theo-4-truc.md) chia agent theo 4 trục của thầy. Ba trục (cá nhân, phòng, cấp bậc) đã có agent làm việc thật. **Agent hằng ngày** mới chỉ được ghi tên khi câu nói về thói quen, chưa tự làm được việc gì.

Việc còn treo đúng thuộc trục này là đợt 2 của [lỗi 02](../findings/02-timed-commands.md). Đợt 1 (ADR-0009) chỉ chặn chạy ngay. Hiện tại:

| Câu | Hiện tại |
|---|---|
| "Mười phút nữa tắt đèn trần phòng khách." | Hỏi "Mình chưa hẹn giờ được. Bạn muốn mình tắt đèn trần phòng khách ngay bây giờ không?" |
| "7 giờ tối tắt đèn bếp." | "Mình chưa hẹn theo giờ được." |
| "Lát nữa tắt đèn bếp." → "10 phút" | Hỏi lại "làm ngay không?" |

Muốn demo trục "hằng ngày" thì agent phải hẹn được, nhớ được, và tới giờ thì chạy. Phải chạy an toàn như một lệnh nói trực tiếp, vì trong lúc chờ, trạng thái nhà và quyền của người dùng có thể đã thay đổi.

Hạ tầng có sẵn (finding 02 §4.4):

- Đường thực thi an toàn `agent_execution.execute`: đọc lại trạng thái, kiểm tra lại quyền và khoá trẻ em ngay lúc chạy, ghi nhật ký và vết audit.
- Vòng nền và bảng `Notification` để báo cho người dùng.

## Quyết định

1. **Phạm vi lần này:**

   | Loại (finding 02 §1) | Cách xử lý |
   |---|---|
   | A. Độ trễ có số ("10 phút nữa", "sau 2 tiếng", "2 giờ nữa") | Hẹn giờ |
   | C. Mốc giờ rõ ("7 giờ tối", "21h", "21:30", "lúc 9 giờ", "7 giờ sáng mai") | Hẹn giờ, chạy ở lần gặp mốc đó tiếp theo. Câu không nói buổi ("lúc 9 giờ") thì lấy 9:00 hoặc 21:00, mốc nào gần hơn trong tương lai. Câu trả lời luôn nói rõ giờ chạy để người dùng sửa nếu sai. |
   | D. Mơ hồ ("lát nữa", "vài phút nữa") | Hỏi "Bao lâu nữa ạ?". Câu trả lời "10 phút" thì hẹn giờ. |
   | Ngày không có giờ ("tối nay", "sáng mai") | Hỏi "Mấy giờ ạ?". Câu trả lời "9 giờ" thì hẹn giờ. |
   | B. Khoảng thời gian ("bật quạt 30 phút") | Giữ như đợt 1: hỏi "làm ngay không?" (`pending_timed`). Cặp lệnh ngược để sau. |
   | E. Câu trần ("10 phút") | Giữ như đợt 1. Bộ hẹn giờ chỉ để báo thức không điều khiển thiết bị nào. |
   | Lặp lại ("tối nào cũng…") | Không đổi: thuộc đường thói quen / tự động hoá đã có. |

2. **Lúc hẹn: lập kế hoạch và kiểm tra quyền ngay, chưa chạy.**
   - Pipeline bỏ cụm thời gian rồi lập kế hoạch cho phần lệnh còn lại như lệnh thường, gồm cả agent phòng và agent cấp bậc.
   - Kết quả có loại mới `scheduled`, kèm kế hoạch và giờ chạy. Đây là loại riêng, không phải `candidate_plan`, nên nơi nào chỉ biết thực thi `candidate_plan` sẽ không chạy nhầm lệnh hẹn giờ.
   - Bên chạy lệnh (`agent_runner`) chấm quyền như thường rồi xử lý:
     - Có bước bị từ chối: báo lỗi ngay, không hẹn.
     - Có bước cần duyệt (thiết bị nhạy cảm, xung đột phải duyệt): không hẹn, trả lời "Việc này cần người có quyền duyệt nên mình chưa hẹn giờ được."
     - Hợp lệ: lưu lịch. Trả lời "Dạ, 10 phút nữa (lúc 21:40) mình sẽ tắt đèn trần phòng khách."
   - Lệnh cần hỏi lại phòng hoặc thiết bị thì không treo câu hỏi phòng. Agent nhờ người dùng nói lại đủ cả lệnh lẫn thời gian. Lý do: nếu người dùng chỉ đáp "phòng khách", câu trả lời sẽ ghép vào lệnh đã mất phần thời gian và lệnh chạy ngay, đúng loại lỗi mức Cao đang tránh.
   - Lưu kế hoạch đã cụ thể (thiết bị, hành động, tham số), không lưu câu nói để hiểu lại lúc chạy. Như vậy, tới giờ agent làm đúng việc đã báo cho người dùng, kể cả khi người nói đã đi sang phòng khác.

3. **Bảng `scheduled_commands`** gồm các cột:
   - `household_id`, `created_by`, `conversation_id`;
   - `command_text`, là lệnh đã bỏ cụm thời gian;
   - `source_text`, là câu gốc;
   - `steps` (JSON);
   - `run_at`;
   - `status`: một trong `pending`, `running`, `done`, `failed`, `cancelled`, `expired`;
   - `result_detail`, `created_at`, `finished_at`.

4. **Lúc tới giờ: agent hằng ngày chạy qua đường an toàn.**
   - Vòng nền riêng, mặc định 5 giây một lần (`schedule_tick_seconds`). Vòng 30 giây của tự động hoá quá thưa để demo.
   - Mỗi lịch đến hạn được giành bằng một lệnh `UPDATE … WHERE status='pending'`, nên không chạy hai lần.
   - Lịch chạy qua `agent_execution.execute` với `source="schedule"`. Ngay lúc chạy, hàm này kiểm tra lại quyền theo vai trò hiện tại, khoá trẻ em, ràng buộc người dùng và trạng thái thiết bị.
   - Trong nhật ký, việc này ghi là việc của agent (`source="agent"`, `origin_source="schedule"`), nên tab thống kê tính được độ chính xác cho lệnh hẹn giờ.
   - Kết quả được gửi cho người hẹn qua `Notification` và WebSocket.

5. **Giới hạn:**
   - Hẹn tối đa 24 giờ trước.
   - Tối đa 20 lịch đang chờ mỗi nhà.
   - Lịch trễ quá 5 phút (máy chủ tắt lúc tới giờ) chuyển sang `expired`, không chạy bù, và báo cho người hẹn.

   Các con số đặt trong `config`.

6. **Xem và huỷ lịch:**
   - Bằng lời:
     - "huỷ hẹn giờ": huỷ lịch gần nhất của người nói.
     - "thôi khỏi tắt đèn bếp nữa": huỷ lịch có cùng thiết bị và hành động.
     - "đang hẹn gì?": liệt kê các lịch đang chờ.
   - Bằng giao diện: danh sách lịch đang chờ, có nút huỷ.
   - API `GET /schedules` và `DELETE /schedules/{id}`.
   - Người huỷ được là người hẹn hoặc chủ hộ.

7. **Truy vết:**
   - Lúc hẹn, màn hình luồng có thêm bước của agent hằng ngày: "Hẹn 21:40: tắt đèn trần phòng khách".
   - Lúc chạy, nhật ký và vết audit ghi `origin_source="schedule"` và mã lịch.

## Phương án đã cân nhắc

- **Lưu câu nói, tới giờ chạy lại cả pipeline.** Ít code. Không chọn vì:
  - kết quả có thể khác điều đã báo cho người dùng, chẳng hạn khi phòng của người nói đổi hoặc câu có "nó";
  - lỗi hiểu câu chỉ lộ ra sau 10 phút, lúc không còn ai để hỏi lại.
- **Tạo yêu cầu duyệt ngay cho lệnh cần duyệt, tới giờ mới chạy.** Không chọn ở lần này: phải xử lý trường hợp người duyệt duyệt sau giờ hẹn hoặc từ chối, mà demo không cần.
- **Dùng APScheduler hoặc Celery.** Không chọn: thêm phụ thuộc, trong khi một vòng asyncio cùng một bảng là đủ (finding 02 §4.4).
- **Gộp vào vòng tự động hoá 30 giây.** Không chọn: lệnh có thể trễ tới 30 giây, và bị tắt theo `automation_enabled`.

## Hệ quả

- Trục "hằng ngày" có việc thật để demo: hẹn, xem, huỷ, chạy, báo kết quả.
- Bộ đo `timed` đổi kỳ vọng cho loại A, C, D: thay vì "hỏi lại, không có hành động" là `scheduled`, đúng hành động và đúng giờ. Bất biến của lỗi 02 vẫn giữ: không ca nào được thực thi ngay. `evals` thêm loại kết quả `scheduled` và trường kỳ vọng `delay_s`. Đổi kỳ vọng của bộ đo là đổi đặc tả, nên ghi trong CHANGELOG.
- `pending_timed` (ADR-0009) vẫn dùng cho loại B, câu hỏi "bao lâu nữa?" và câu hỏi "mấy giờ?".
- Lệnh tương đối được tính ra giá trị cụ thể ngay lúc hẹn. Ví dụ "10 phút nữa tăng 2 độ", điều hoà đang 24 độ, sẽ đặt 26 độ, kể cả khi tới giờ điều hoà đang 25 độ. Câu trả lời lúc hẹn nói rõ giá trị đích.
- Rủi ro cần theo dõi:
  - Giờ chạy tính theo múi giờ của nhà (`Asia/Ho_Chi_Minh`). Test phải cố định `now`.
  - Vòng nền không chạy trong test. Test gọi thẳng hàm chạy một vòng.

## Nguồn

- [Finding 02](../findings/02-timed-commands.md): §1 phân loại câu, §4.3 cách xử lý từng loại, §4.4 bộ hẹn giờ tự xây, §4.5 danh sách test.
- P16 Home Assistant `HassStartTimer`: hẹn giờ bọc một lệnh (`conversation_command`), lệnh bên trong được hiểu như lệnh thường.
- Alexa Timers API: thiết kế tạo, huỷ, liệt kê và giới hạn số lượng. Không dùng API này vì nó không điều khiển được thiết bị (finding 02 §4.1).
- P22 TimeML / SUTime: phân loại độ trễ, mốc giờ, mốc mơ hồ.
- [ADR-0009](0009-truong-pending-timed.md), [ADR-0013](0013-multi-agent-theo-4-truc.md).
