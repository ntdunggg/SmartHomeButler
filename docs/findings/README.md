# Sổ lỗi

Mọi lỗi phát hiện được đều ghi ở đây **ngay trong phiên tìm ra nó**, kể cả khi chưa sửa. Luật đầy đủ: mục 2 của [`CLAUDE.md`](../../CLAUDE.md).

**Thêm một lỗi:**
1. Lấy mã tiếp theo trong bảng.
2. Ghi một dòng: mô tả ngắn có câu ví dụ, mức, use case bị ảnh hưởng, quyết định, trạng thái.
3. Thêm một dòng vào mục *Lỗi đã biết* của [`CHANGELOG`](../CHANGELOG.md).
4. Nếu đo được: thêm ca vào `evals/datasets/` với tag `known_bug`.
5. Chỉ tạo file chi tiết `NN-ten-ngan.md` (chép [`00-mau.md`](00-mau.md)) khi quyết định sửa hoặc cần điều tra nguyên nhân, rồi dẫn link ở cột *Chi tiết*.

**Mức:** **Cao** = thiết bị chạy sai mà người dùng không yêu cầu, sai phòng, vượt quyền, lộ dữ liệu · **Chặn** = hỏng use case demo hoặc chặn một yêu cầu của thầy · **Trung bình** = sai nhưng vô hại · **Thấp** = trả lời chưa hay.

**Quyết định:** *Bước ②* (sửa sớm) · *Bước ③/④/⑤* (sửa trong bước nó chặn) · *Để sau*.

**Trạng thái:** Ghi nhận · Đã phân tích · Đang sửa · Đã sửa (kèm commit) · Không sửa (kèm lý do).

`scripts/check_docs.py` kiểm tra mỗi file chi tiết có đủ trường bắt buộc và có tên trong bảng này.

| Mã | Lỗi | Mức | Ảnh hưởng | Quyết định | Trạng thái | Chi tiết |
|---|---|---|---|---|---|---|
| 01 | Câu tương đối mất mức độ: “giảm một chút” và “giảm nhiều” đều ±10; nhánh LLM luôn về 30%; qua API “giảm thêm chút” từ 80% về 30% | **Chặn** | TC-04 | Bước ② | Đã sửa (commit `d2d3e0e`): TC-04 đạt; hai nhánh cho cùng con số 15/30/50 | [01-relative-magnitude.md](01-relative-magnitude.md) |
| 02 | Lệnh có mốc tương lai chạy ngay: “mười phút nữa tắt đèn” tắt luôn; số đi kèm đơn vị thời gian thành độ sáng (“sau 10 phút” → 10%, “7 giờ tối” → 7%, “30 giây nữa” → 30%, cả câu quá khứ “bật 2 tiếng rồi, tắt đi” → 2%) | **Cao** | Mọi câu có yếu tố thời gian; TC-12 | Bước ② (đợt 1: chặn thực thi ngay); đợt 2 (bộ hẹn giờ thật) ở bước ⑤ phần 4 | Đã sửa đợt 1 (commit `1c24335`): `timed` dev 19.0% → 100%. Đợt 2 xong 2026-12-12 (commit `b528401`, [ADR-0014](../decisions/0014-lenh-hen-gio.md)): agent hằng ngày hẹn giờ thật; `timed` (đặc tả mới) dev 100% | [02-timed-commands.md](02-timed-commands.md) |
| 03 | Agent không nhận thiết bị thêm qua giao diện: 13 file đọc danh sách cố định `DEVICE_SPECS` | **Chặn** | Yêu cầu 2: thiết bị giả lập tự khai báo qua MQTT | Bước ③ | Đã sửa (commit `a17e12e`): TC-13 đạt; agent đọc kho thiết bị + phòng của hộ từ DB theo từng lượt | [03-device-registry-db.md](03-device-registry-db.md) |
| 04 | “Mình sắp đi ngủ rồi” hỏi “Phòng khách hay Phòng bếp” thay vì phòng ngủ | Thấp | — | Để sau | Ghi nhận | — |
| 05 | **“tắt tất cả đèn trong bếp” tắt đèn cả nhà**; “bật tất cả đèn ở đây” bật cả nhà: lệnh nhóm không hiểu nơi chốn (“bếp” trần, “ở đây” khi chưa biết vị trí) thì mặc định cả nhà thay vì hỏi lại | **Cao** | Mọi lệnh “tất cả … trong <phòng>” | Bước ② | Đã sửa (commit `498770e`): `ha_vi` dev 70.5% → 72.2% | [05-all-in-room.md](05-all-in-room.md) |
| 06 | Lệnh tới thiết bị không có trong nhà (van, quạt, cửa garage) bị hỏi lại phòng thay vì báo không có | Trung bình | Nhóm `invalid_target` của `ha_vi` (45%) | Để sau | Ghi nhận | — |
| 07 | “Đặt độ sáng tối đa / thấp nhất” thành bật đèn; không hiểu đổi màu, nhiệt độ màu | Trung bình | — | Để sau | Ghi nhận | — |
| 08 | Câu hỏi ngày giờ, “ai đang ở nhà”, “bỏ qua”, “bắt đầu robot hút bụi”, “đặt táo vào danh sách” bị hiểu thành lệnh thiếu phòng | Thấp | — | Để sau | Ghi nhận | — |
| 09 | “Nhiệt độ phòng khách bao nhiêu” trả nhiệt độ ngoài trời | Trung bình | — | Để sau | Ghi nhận | — |
| 10 | Lệnh media và robot (“tạm dừng TV phòng khách”, “bài tiếp theo trên loa phòng khách”, “robot hút bụi về đế sạc”) bị hỏi lại phòng dù đã nêu thiết bị | Trung bình | Use case media nếu được chọn | Để sau | Ghi nhận | — |
| 11 | **“Nóng quá” khi người nói ở phòng ngủ bố mẹ (`speaker_location`) lại chỉnh điều hoà phòng khách**: Location Resolver coi người khác ở phòng khách (cảm biến hiện diện) là mâu thuẫn và bỏ vị trí người nói; pipeline rồi lấy phòng duy nhất có người làm mặc định | **Cao** | TC-02 | Bước ② | Đã sửa (commit `ab1a606`): TC-02 đạt | [11-speaker-location.md](11-speaker-location.md) |
| 12 | Không phát hiện xung đột sở thích giữa thành viên cùng phòng: mẹ (thích 24°C) bật điều hoà phòng bố mẹ, bố thích 26°C, hệ thống không cảnh báo hay dung hoà | **Chặn** | TC-07 | Bước ⑤ (agent hoà giải, ADR-0006) | Đã sửa (commit `16b2cbc`): TC-07 đạt; bộ 12 xung đột kiểu MAP 12/12 (cách cũ phát hiện 0/12) | [12-preference-conflict.md](12-preference-conflict.md) |
| 13 | Khi nhà đang chạy nhiều thiết bị (3 điều hoà, bình nóng lạnh, máy rửa bát), “bật robot hút bụi” trả “chưa có hành động cụ thể nào”, không giải thích; khi tải thấp thì chạy bình thường | Trung bình | TC-09 | Bước ② nếu giữ TC-09 | Ghi nhận, chưa rõ nguyên nhân (nghi energy optimizer) | — |
| 14 | “Một lúc nữa tắt đèn bếp” vẫn tắt ngay sau bản sửa lỗi 02: bộ nhận diện mốc mơ hồ chỉ có “lát / chút / tí / xíu / chốc nữa” (phát hiện khi thử câu mới ngoài bộ đo, 2026-11-23) | **Cao** | Mọi câu có yếu tố thời gian | Bước ② (bổ sung vào bản sửa lỗi 02) | Đã sửa (commit `1c24335`): thêm “lát/lúc nữa” mọi vị trí, “đợi/chờ một lát rồi”, “vài/mấy/ít/dăm phút”, mốc theo ngày “tối nay / sáng mai / ngày mai” | [02-timed-commands.md](02-timed-commands.md) |
| 15 | “Hạ điều hoà phòng khách thêm 2 độ” → “chưa có hành động cụ thể nào”; có từ trước bản sửa lỗi 02. Cùng lỗi (thấy 2026-12-12 khi làm lệnh hẹn giờ): “tăng / giảm điều hoà phòng khách 2 độ”, “tăng nhiệt độ phòng khách lên 2 độ” (điều hoà đang 26°C); câu “tăng nhiệt độ điều hoà phòng khách” không số thì đúng (28°C) | Trung bình | — | Để sau (xem cùng lỗi 01) | Ghi nhận | — |
| 16 | Câu hỏi “làm ngay không?” giữ từ thừa (“muốn mình **tầm** tắt đèn bếp”, “**hẹn giờ** tắt đèn bếp”); “Tối nay 11 giờ” bị coi là độ trễ thay vì mốc giờ; “bật từ 3 tiếng trước rồi, tắt đi” bị hỏi lại thay vì tắt; “có, tắt luôn đi” không được hiểu là đồng ý (hỏi phòng) | Thấp | — | Để sau | Ghi nhận | — |
| 17 | **“Lạnh quá” lại bật điều hoà làm mát / hạ nhiệt độ**: `repair_environment_goal` thay chiều người dùng nói bằng chiều suy từ cảm biến **ngoài trời** (28°C → “nóng”); đối xứng: trời 20°C thì “nóng quá” lại tăng nhiệt độ | **Cao** | Câu than phiền nhiệt độ; gần TC-02 | Bước ② | Đã sửa (commit `0afd22a`); câu trả lời khi không làm gì còn chung chung (Thấp, để sau) | [17-cold-turns-on-cooling.md](17-cold-turns-on-cooling.md) |
| 18 | “Bật điều hoà.” khi đã gửi `speaker_location` vẫn hỏi lại phòng | Thấp | — | Để sau | Ghi nhận | — |
| 19 | “Giảm độ sáng đèn … 5%” thành **đặt** 5% thay vì giảm 5 (luật “có số thì số thắng” của ADR-0007 chưa áp cho câu có “%” không kèm “xuống/còn”). Chiều tăng cũng vậy, còn ngược chiều: “tăng đèn trần phòng khách thêm 20%” khi đèn đang 50% → đặt 20% (thấy 2026-12-12) | Trung bình | — | Để sau | Ghi nhận (thấy khi đo lỗi 01) | — |
| 20 | Câu không dấu “giam do sang den tran phong khach mot chut” bị hỏi lại thay vì giảm độ sáng | Thấp | — | Để sau | Ghi nhận (thấy khi đo lỗi 01) | — |
| 21 | **Đổi màu thành chỉnh độ sáng (chỉ khi có LLM):** “đặt màu của tất cả đèn trong phòng ngủ bố mẹ sang đỏ”, hai đèn đang bật 70% → Gemini đặt cả hai đèn lên **100%**, không báo là đèn không đổi được màu. Đúng ra: không đổi độ sáng, báo chưa hỗ trợ đổi màu. Chỉ luật thì hỏi lại phòng (lỗi 07). Bộ `ha_vi` vẫn chấm 2 câu này **đúng** vì kỳ vọng chỉ xét thiết bị và `set`, không xét tham số | Trung bình | — | Để sau | Ghi nhận (thấy khi chạy Gemini 2026-12-23). Siết kỳ vọng trong bảng ánh xạ `ha_vi` sau khi lượt Gemini xong, vì đổi dataset thì không chạy tiếp được | — |
| 22 | **Huỷ hẹn giờ bằng lời làm sai ý, thiết bị vẫn chạy.** Có 2 lịch đang chờ: “dừng mọi hẹn giờ” không huỷ lịch nào (chỉ luật: hỏi phòng; có LLM: đáp “Đã huỷ thao tác”); “huỷ toàn bộ hẹn giờ”, “huỷ các lịch hẹn” chỉ huỷ một; “huỷ hẹn giờ tắt đèn trần” huỷ lịch đặt sau cùng chứ không phải lịch được nêu; “đừng huỷ hẹn giờ”, “tạm dừng hẹn giờ”, “cho xem toàn bộ hẹn giờ” lại huỷ | **Cao** | Lệnh hẹn giờ (ADR-0014), TC-17 | Sửa ngay | Đã sửa (commit `d60acba`): 13 test đỏ → xanh; nêu lịch không có thì hỏi lại, không đoán; pipeline đáp “đã huỷ” mà lịch còn thì nói rõ | — |
| 23 | “Tiếp tục TV phòng khách” khi có LLM đáp “Phòng khách hiện đã ở trạng thái phù hợp; không cần thêm thao tác” dù TV không được phát tiếp (cùng nhóm lỗi 10) | Trung bình | — | Để sau | Ghi nhận (thấy khi chạy Gemini 2026-12-24; đo được bằng `ha_vi` `HassMediaUnpause`) | — |
| 24 | Có 2 lịch hẹn đang chờ: “huỷ cả hai hẹn giờ” không huỷ lịch nào, đáp “Đã huỷ thao tác. Lịch hẹn vẫn còn…” (có báo lịch còn nhưng câu tự mâu thuẫn; đúng ra huỷ cả hai). “Dừng đếm ngược”, “đổi hẹn giờ thành 5 phút”, “tiếp tục hẹn giờ” bị hỏi phòng thay vì huỷ hoặc báo chưa hỗ trợ | Trung bình | Lệnh hẹn giờ (ADR-0014) | Để sau | Ghi nhận (thấy khi thử lại lỗi 22, 2026-12-30, chỉ luật) | — |
