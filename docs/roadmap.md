# Lộ trình

Cập nhật lần cuối: 2026-11-08. Hướng đi cố định trong [`CLAUDE.md`](../CLAUDE.md) và [ADR-0008](decisions/0008-uu-tien-theo-yeu-cau-cua-thay.md). Chi tiết từng việc: [`plan.md`](plan.md). Khi đổi **thứ tự hoặc phạm vi** các bước, viết ADR mới.

## Yêu cầu của thầy (họp tháng 11/2026)

1. Phần mềm chạy được các use case.
2. Giả lập kết nối thiết bị, thể hiện được luồng tới thiết bị giả lập.
3. Thống kê được độ chính xác của agent so với mong muốn người dùng.
4. Multi-agent, chia theo cá nhân, hằng ngày, theo phòng, theo cấp bậc.

## Các bước

Trạng thái: ✅ xong · 🔄 đang làm · ⏳ chưa bắt đầu.

| Bước | Việc | Yêu cầu | Trạng thái | Liên quan |
|---|---|---|---|---|
| Nền | Kết nối LLM, bộ khung đo, số nền `ha_vi` 67.6% (chỉ luật) | 3 | ✅ | [0003](decisions/0003-giao-thuc-danh-gia.md), [0005](decisions/0005-mo-hinh-ngon-ngu.md) |
| ① | Chốt use case demo, thầy duyệt, viết thành test nghiệm thu | 1 | ✅ 13 use case + test nghiệm thu, thầy đã duyệt 2026-11-23; 15/16 đạt ([kich-ban-kiem-thu.md](kich-ban-kiem-thu.md)) | [0008](decisions/0008-uu-tien-theo-yeu-cau-cua-thay.md) |
| ② | Sửa lỗi an toàn (02, 05, 11) và lỗi chặn use case (01) | 1 | ✅ Xong 2026-11-30: lỗi 02/14, 11, 17, 01, 05; kịch bản 7/13 → 10/13 | [sổ lỗi](findings/README.md), [0007](decisions/0007-buoc-nhay-tuong-doi.md) |
| ③ | Kho thiết bị đọc từ DB (lỗi 03); giả lập qua MQTT; màn hình luồng | 2 | ✅ Xong 2026-12-10: lỗi 03, giả lập MQTT, màn hình luồng (12/14); `ha_vi` không ánh xạ ngang bản ánh xạ | [0002](decisions/0002-tang-thiet-bi-theo-home-assistant.md) |
| ④ | Tab thống kê độ chính xác (offline + online) | 3 | 🔄 Tab xong 2026-12-10 (TC-15 đạt, 13/15; [ADR-0012](decisions/0012-chi-so-thong-ke.md)); còn lượt Gemini của `ha_vi` (đang đo đủ 3 lần, dự kiến xong 03–06/01) | [0003](decisions/0003-giao-thuc-danh-gia.md) |
| ⑤ | Multi-agent theo 4 trục (cá nhân, hằng ngày, phòng, cấp bậc), agent hoà giải | 4 | ✅ Xong 2026-12-12: khung agent, truy vết (TC-16), agent phòng, hoà giải (TC-07; 12/12 xung đột kiểu MAP) 2026-12-11; agent hằng ngày hẹn giờ (TC-17) 2026-12-12; 16/17; chờ thầy góp ý | [0013](decisions/0013-multi-agent-theo-4-truc.md), [0006](decisions/0006-hoa-giai-xung-dot.md), [0014](decisions/0014-lenh-hen-gio.md) |

## Lịch dự kiến

Lập ngày 17/11/2026 khi **chưa biết hạn nộp**; chỉnh lại khi thầy cho hạn chính thức. Đã gửi thầy cùng trang kế hoạch.

| Bước | Thời gian | Kết quả dự kiến |
|---|---|---|
| ① | Xong, thầy đã duyệt (2026-11-23) | 16 tình huống, 15/16 đạt |
| ② | 18/11 – 29/11 | 10/13 đạt |
| ③ | 30/11 – 13/12 | Yêu cầu 2; 11/13 đạt |
| ④ | 14/12 – 20/12 | Yêu cầu 3 |
| ⑤ | 21/12 – 10/01 | Yêu cầu 4; 12/13 đạt |

Nếu thời gian ngắn hơn, bước ⑤ làm phần chính trước: agent hoà giải và màn hình luồng.

Sau 4 yêu cầu (đã gửi thầy trong trang kế hoạch toàn bộ đồ án, 17/11/2026):

| Giai đoạn | Thời gian | Việc chính |
|---|---|---|
| C · Hoàn thiện và đánh giá | 11/01 – 31/01 | Bộ hẹn giờ thật và lệnh “khi … thì …”; bộ nhớ dài hạn lưu DB; lỗi mức trung bình còn lại; chạy holdout một lần; tập con HomeBench, một phần SimuHome; so 3 cấu hình model; test prompt injection; khảo sát 8–12 người dùng |
| D · Báo cáo và bảo vệ | 01/02 – 14/02 | Báo cáo cuối kỳ, slide, kịch bản demo theo 16 use case |

Nếu thời gian ngắn hơn: giữ ②–④, rút ⑤ về phần chính, rút C về đánh giá cuối.

Các việc khác: mục *Để sau* trong [`plan.md`](plan.md).

## Không làm trong đồ án này

- Kết nối thiết bị thật (để hướng phát triển qua MQTT Discovery).
- Tự huấn luyện model ngôn ngữ ([0005](decisions/0005-mo-hinh-ngon-ngu.md)).
- Multi-agent học tăng cường cho năng lượng.
