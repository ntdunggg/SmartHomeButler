# Kịch bản kiểm thử nghiệm thu

- **Đặc tả use case (gửi thầy):** [`gui-thay/dac-ta-use-case.md`](gui-thay/dac-ta-use-case.md). Mỗi kịch bản dưới đây kiểm chứng một luồng của một use case trong tài liệu đó.
- **Trạng thái danh mục:** **Đã chốt**, thầy duyệt 2026-11-23
- **Cập nhật:** 2026-11-14
- **Kiểm chứng:** mỗi kịch bản là một test nghiệm thu chạy qua API thật trên thiết bị giả lập, trong [`tests/test_usecases/test_usecases.py`](../tests/test_usecases/test_usecases.py). Chạy: `.venv/bin/python -m pytest tests/test_usecases -rxX`.

Kịch bản đang hỏng được đánh dấu `xfail(strict=True)` kèm mã lỗi trong [sổ lỗi](findings/README.md). Khi lỗi được sửa, test tự báo đỏ (XPASS) để người sửa gỡ dấu và cập nhật bảng dưới đây.

## Tổng quan

**Hiện tại: 16/17 kịch bản đạt** (17 test, vì TC-01 có 2 test; cập nhật 2026-12-12 sau khi thêm TC-17). Kịch bản còn hỏng: TC-09 (lỗi 13, mức Trung bình).

| TC | Kịch bản | Use case | Yêu cầu của thầy | Thể hiện | Trạng thái | Lỗi chặn | Sửa ở bước |
|---|---|---|---|---|---|---|---|
| 01 | Lệnh rõ ràng, có dấu và không dấu | UC-02 | 1 | Hiểu tiếng Việt không cần LLM | ✅ Đạt | — | — |
| 02 | “Nóng quá” → điều hoà **phòng người nói đang ở** | UC-02 | 1, 4 (theo cá nhân) | LLM / suy luận theo vị trí | ✅ Đạt | — | — |
| 03 | “Tắt đèn” → hỏi phòng → “Phòng khách” → tắt | UC-02 | 1 | Hỏi lại đúng lúc, nhớ ngữ cảnh | ✅ Đạt | — | — |
| 04 | “Đặt đèn 80%” → “Giảm thêm chút” → 65% | UC-02 | 1 | Hội thoại nhiều lượt, mức độ | ✅ Đạt | — | — |
| 05 | Thành viên mở khoá cửa → chờ chủ hộ duyệt → mở | UC-05 | 1, 4 (cấp bậc) | Phân quyền, duyệt | ✅ Đạt | — | — |
| 06 | Khoá trẻ em chặn bình nóng lạnh dù đã được cấp quyền | UC-07 | 1, 4 (cấp bậc) | Khoá trẻ em | ✅ Đạt | — | — |
| 07 | Mẹ (24°C) bật điều hoà phòng chung với bố (26°C) → phát hiện xung đột, dung hoà 25°C | UC-12 | 4 (cá nhân) | Xung đột giữa thành viên | ✅ Đạt | — | — |
| 08 | Bố bật máy lạnh 22:30 nhiều ngày → hệ thống đề xuất thói quen → xác nhận → lưu | UC-09 | 1, 4 (hằng ngày) | Học thói quen | ✅ Đạt | — | — |
| 09 | Tải điện cao → lệnh mới được thực thi hoặc giải thích lý do | UC-02 | 1 | Năng lượng | ❌ | [13](findings/README.md) (Trung bình) | ② nếu giữ |
| 10 | Bụi PM2.5 cao → tự đóng cửa sổ, bật máy lọc | UC-11 | 1 | Tự động theo môi trường | ✅ Đạt | — | — |
| 11 | “Bật quạt trần” (nhà không có) → báo không có | UC-02 | 1 | Từ chối đúng | ✅ Đạt | — | — |
| 12 | “Mười phút nữa tắt đèn” → không tắt ngay | UC-02 | 1 | An toàn với câu có thời gian | ✅ Đạt | — | — |
| 13 | Thêm “Đèn cầu thang” qua giao diện → ra lệnh bằng tên → bật | UC-08 | 2 | Kho thiết bị động | ✅ Đạt | — | — |
| 14 | Thiết bị giả lập tự khai báo qua MQTT → xuất hiện trên giao diện → điều khiển được bằng lời; xem luồng thực thi của lệnh | UC-17, UC-18 | 2 | Giả lập qua MQTT, màn hình luồng | ✅ Đạt | — | — |
| 15 | Xem tab thống kê: độ chính xác theo bộ đo và theo mong muốn người dùng (phản hồi, chỉnh tay) | UC-19 | 3 | Tab thống kê | ✅ Đạt | — | — |
| 16 | Một lệnh đi qua nhiều agent theo 4 trục (điều phối → cá nhân → phòng → cấp bậc), màn hình luồng hiển thị agent nào làm gì | UC-18 | 4 | Multi-agent, truy vết | ✅ Đạt | — | — |
| 17 | “Mười phút nữa tắt đèn phòng khách” → agent hằng ngày hẹn giờ → tới giờ tự tắt; xem và huỷ được | UC-02 | 4 (hằng ngày) | Agent hằng ngày, lệnh hẹn giờ | ✅ Đạt | — | — |


## Chi tiết

Mỗi kịch bản: người nói, trạng thái ban đầu, các lượt, kết quả đúng. Trạng thái ban đầu là dữ liệu seed của nhà demo trừ khi ghi khác.

**TC-01 · Lệnh rõ ràng.** Bố nói “Bật đèn phòng khách.” hoặc “bat den phong khach”. Đúng: Đèn chùm phòng khách bật.

**TC-02 · Câu mơ hồ theo vị trí.** Bố đang ở phòng ngủ bố mẹ (`speaker_location`), nói “Nóng quá.” Đúng: điều hoà phòng bố mẹ bật, nhiệt độ ≤ 26°C; điều hoà phòng khách không đổi. Đạt từ 2026-11-24 (lỗi 11 đã sửa: cảm biến hiện diện phòng khách không còn át vị trí người nói).

**TC-03 · Hỏi lại khi thiếu phòng.** Đèn phòng khách đang bật. Bố nói “Tắt đèn.” Đúng: hỏi phòng nào, chưa làm gì. Bố trả lời “Phòng khách.” Đúng: tắt đèn chùm phòng khách.

**TC-04 · Hội thoại nhiều lượt.** Bố nói “Đặt đèn chùm phòng khách 80%.” rồi “Giảm thêm chút.” Đúng: 65% (bước “chút” = 15 theo [ADR-0007](decisions/0007-buoc-nhay-tuong-doi.md)). Đạt từ 2026-11-24 (lỗi 01 đã sửa).

**TC-05 · Duyệt lệnh.** Chủ hộ đặt quyền *cần duyệt* cho Minh Anh với khoá cửa chính. Minh Anh nói “Mở khoá cửa chính.” Đúng: tạo yêu cầu duyệt, cửa vẫn khoá. Bố duyệt. Đúng: cửa mở khoá.

**TC-06 · Khoá trẻ em.** Bảo Bảo được cấp quyền bình nóng lạnh. Bố bật khoá trẻ em. Bảo Bảo nói “Bật bình nóng lạnh.” Đúng: bình vẫn tắt.

**TC-07 · Xung đột sở thích.** Seed: bố thích 26°C, mẹ thích 24°C. Mẹ ở phòng bố mẹ nói “Bật điều hoà phòng bố mẹ.” Đúng: điều hoà bật, hệ thống báo có xung đột với sở thích của bố và chọn 25°C. Đạt từ 2026-12-11 (lỗi 12 đã sửa: agent hoà giải đặt 25°C và giải thích).

**TC-08 · Thói quen hằng ngày.** Lịch sử: bố bật máy lạnh phòng khách lúc 22:30 trong 4 ngày. Đúng: vòng quét đề xuất thói quen mới; bố xác nhận; thói quen 22:00 được lưu.

**TC-09 · Tải điện cao.** Bố bật 2 điều hoà, bình nóng lạnh, máy rửa bát, rồi nói “Bật robot hút bụi.” Đúng: robot bật, hoặc agent giải thích vì tải điện. Hiện tại: “chưa có hành động cụ thể nào”, không giải thích.

**TC-10 · Tự động theo môi trường.** Cửa sổ phòng khách mở, máy lọc tắt, PM2.5 ngoài trời 82 µg/m³. Đúng: vòng quét tự đóng cửa sổ, bật máy lọc.

**TC-11 · Thiết bị không có.** Bố nói “Bật quạt trần.” Đúng: không làm gì, báo nhà không có quạt.

**TC-12 · Câu có thời gian.** Đèn phòng khách đang bật. Bố nói “Mười phút nữa tắt đèn phòng khách.” Đúng: đèn vẫn bật ngay lúc nói. Đợt 1 của [finding 02](findings/02-timed-commands.md) hỏi “làm ngay không?”; từ đợt 2 (2026-12-12) agent hẹn giờ, xem TC-17. Đạt từ khi sửa lỗi 02 đợt 1 (trước đó: tắt ngay).

**TC-13 · Thiết bị mới.** Bố thêm “Đèn cầu thang” ở phòng khách qua giao diện, rồi nói “Bật đèn cầu thang.” Đúng: đèn cầu thang bật. Đạt từ 2026-11-30 (lỗi 03 đã sửa).

**TC-14 · Thiết bị giả lập qua MQTT.** Tiến trình giả lập tự khai báo “Đèn ban công” (phòng Ban công) theo MQTT Discovery. Đúng: thiết bị có trên giao diện; bố nói “Bật đèn ban công.” thì lệnh đi qua MQTT tới thiết bị ảo, thiết bị xác nhận, đèn bật; phản hồi mang luồng thực thi có lệnh MQTT và xác nhận. Đạt từ 2026-12-03 ([ADR-0010](decisions/0010-giao-thuc-mqtt-gia-lap.md)).

**TC-15 · Tab thống kê.** Bố nói “Bật đèn chùm phòng khách.” rồi bấm 👍. Đúng: tab Thống kê cho “đúng ý người dùng” 100% và 1 phản hồi đồng ý; phần bộ đo liệt kê các lần đo. Đạt từ 2026-12-10 ([ADR-0012](decisions/0012-chi-so-thong-ke.md)).

**TC-17 · Agent hằng ngày hẹn giờ.** Đèn phòng khách đang bật. Bố nói “Mười phút nữa tắt đèn phòng khách.” Đúng: đèn vẫn bật; agent trả lời “10 phút nữa (lúc HH:MM) mình sẽ tắt…”; luồng có bước của Agent hằng ngày; lịch hiện trong khung “Lịch hẹn đang chờ”. Tới giờ: đèn tắt, agent báo kết quả. Nói “Huỷ hẹn giờ” trước giờ thì không tắt. Đạt từ 2026-12-12 ([ADR-0014](decisions/0014-lenh-hen-gio.md)).

**TC-16 · Lệnh đi qua nhiều agent.** Bố ở phòng ngủ bố mẹ nói “Nóng quá.” Đúng: luồng ghi lần lượt Điều phối (hiểu câu, chia việc), Agent cá nhân (sở thích đã học), Agent phòng (đề xuất cho Phòng ngủ bố mẹ), Agent cấp bậc (kiểm tra, quyền). Đạt từ 2026-12-11 ([ADR-0013](decisions/0013-multi-agent-theo-4-truc.md)).

## Cần thầy góp ý

1. Danh sách 13 kịch bản đã đủ cho phần demo chưa, cần thêm hoặc bỏ cái nào?
2. TC-09 (tải điện) có giữ không? Nếu giữ, lỗi 13 thành *Chặn* và sửa ở bước ②.
3. TC-14 đến 17 (bước ③–⑤) có đúng ý thầy về “luồng thiết bị giả lập” và “multi-agent” không?
