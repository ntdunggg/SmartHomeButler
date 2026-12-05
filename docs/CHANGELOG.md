# Nhật ký thay đổi

Ghi lại **mọi thay đổi có ảnh hưởng** tới hành vi, cấu hình, dữ liệu hoặc cách đo của hệ thống.
Định dạng theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/).

**Quy tắc:**
- Commit nào sửa `src/`, `evals/`, `frontend/` hoặc `config/` phải thêm một dòng vào mục **Chưa phát hành**. Bước kiểm tra trước commit (`scripts/check_docs.py`) sẽ chặn nếu thiếu.
- Mỗi dòng nói **cái gì đổi và vì sao**, không chép lại commit message. Thay đổi về **hướng đi** thì ghi thêm một quyết định trong [`docs/decisions/`](decisions/) và dẫn link ở đây.
- Khi chốt một mốc (báo cáo, demo, nộp bài), đổi tên mục **Chưa phát hành** thành phiên bản kèm ngày rồi mở mục mới.

Các nhóm dùng trong mỗi mục: **Thêm**, **Thay đổi**, **Sửa lỗi**, **Gỡ bỏ**, **Đo lường** (số liệu mới), **Lỗi đã biết**.

## [Chưa phát hành]

### Thêm
- **Màn hình luồng thực thi** (yêu cầu 2): tab **Luồng** trên giao diện hiển thị từng lệnh qua các bước câu nói → agent hiểu câu (luật hay LLM) → quyết định và lý do cho từng thiết bị → lệnh tới thiết bị (topic, payload, `request_id`) → thiết bị phản hồi (độ trễ) → kết quả → trả lời. Phản hồi `/agent/command` có trường mới `flow`; bus thiết bị ghi sự kiện qua `src/iot/flow.py` theo từng lượt, ở cả chế độ trong tiến trình và MQTT. Kịch bản TC-14 (thiết bị giả lập tự khai báo qua MQTT, điều khiển bằng lời, xem luồng) có test nghiệm thu.
- **Giả lập thiết bị là tiến trình riêng qua MQTT** ([ADR-0010](decisions/0010-giao-thuc-mqtt-gia-lap.md), yêu cầu 2): `src/devicesim` tự giữ trạng thái và tự khai báo theo MQTT Discovery của Home Assistant; `MqttDeviceBus` (thay `MqttBus`) gửi lệnh kèm `request_id`, chờ xác nhận tối đa 2 giây, nghe Discovery để thêm thiết bị/phòng vào DB, nghe Last Will để đánh dấu offline; thiết bị thêm trên giao diện được giả lập tạo rồi tự khai báo về. Mỗi bước sinh sự kiện luồng cho màn hình luồng. Chạy: `make broker`, `make sim`, `make run-mqtt`. Mặc định vẫn là bus trong tiến trình. 8 test giao thức, có 1 test qua Mosquitto thật.
- Danh mục use case demo `docs/kich-ban-kiem-thu.md` (13 use case có test, 3 use case cho bước ③–⑤), thầy đã duyệt ngày 2026-11-23. Mỗi use case là một test nghiệm thu qua API thật trong `tests/test_usecases/`; use case hỏng do lỗi đã biết được đánh dấu `xfail(strict=True)` kèm mã lỗi, tự báo khi lỗi được sửa.
- Bộ khung đánh giá `evals/` với giao thức khách quan được ép bằng code: tách `dev`/`holdout` tất định, holdout chỉ chạy một lần và ghi sổ, manifest ghi đủ cấu hình, chạy nhiều lần, báo cáo mọi ca sai. Lỗi hạ tầng (hết quota) không bị chấm là sai. Lệnh `make eval-smoke`. Xem [ADR-0003](decisions/0003-giao-thuc-danh-gia.md).
- Sổ quyết định hướng đi `docs/decisions/`, lộ trình `docs/roadmap.md`, nhật ký thay đổi này, và bước kiểm tra trước commit `scripts/check_docs.py`.
- Dataset `evals/datasets/ha_vi.jsonl` từ test tiếng Việt của Home Assistant (CC-BY-4.0, commit `b1e9b989`), sinh bằng `evals/convert_ha_vi.py` với bảng ánh xạ `ha_vi_mapping.yaml`: 253/265 câu, trong đó 48 câu là lệnh tới thiết bị nhà demo không có, giữ lại để đo việc từ chối đúng.
- Bộ ca đo `evals/datasets/timed.jsonl` cho lỗi 02 (31 ca: loại A–E, hội thoại “Ừ / Không”, câu quá khứ, câu nhắc việc không phải lệnh thiết bị, câu hồi quy) và test đỏ `tests/test_agent_v2/test_timed_commands.py`, viết theo hành vi đúng đã chốt trong finding 02, trước khi sửa code.
- Bộ chấm điểm: kỳ vọng không ghi `action` thì chỉ kiểm tra thiết bị; `any_of` cho câu có nhiều cách hiểu hợp lý.
- `docs/research.md`: đưa vào repo danh mục 23 nguồn có đánh giá độ tin cậy, ma trận 22 tính năng ↔ nghiên cứu (cập nhật theo số đo mới), và danh sách số liệu tự đo được theo ba nhóm, gắn với giai đoạn trong kế hoạch. Trước đây chỉ có trong trang artifact và cuộc trò chuyện.
- Kế hoạch thực hiện `docs/plan.md`: quy trình bảy bước từ finding tới đo sau khi sửa, bản đồ finding → bộ đo → lộ trình → ADR, sáu giai đoạn, bảng quyết định đang chờ gom từ finding 01, 02 và các ADR.

### Thay đổi
- [ADR-0010](decisions/0010-giao-thuc-mqtt-gia-lap.md) (đã chấp nhận 2026-12-03): giả lập thiết bị thành tiến trình riêng qua MQTT, tự khai báo theo MQTT Discovery, backend chờ xác nhận theo `request_id`.
- Chốt nơi lưu câu hỏi “làm ngay không?” của lỗi 02: **trường mới `pending_timed` trong Ledger**, không dùng chung `pending_clarification` như finding 02 ghi lúc đầu. Lý do: code đọc `pending_clarification` chỉ hiểu câu trả lời là tên phòng/thiết bị và ghép nó vào câu lệnh gốc, nên “10 phút” có thể thành “tắt đèn … 10 phút” rồi lại thành độ sáng 10%; hai loại câu hỏi dùng chung một chỗ thì ghi đè nhau; và tách riêng thì luồng hỏi phòng đang chạy đúng không phải sửa. Xem [ADR-0009](decisions/0009-truong-pending-timed.md).
- Tài liệu use case gửi thầy viết lại theo chuẩn đặc tả use case (`docs/gui-thay/dac-ta-use-case.md` và bản Word): 6 tác nhân, 19 use case, ma trận tác nhân – use case, đặc tả từng use case (tiền điều kiện, luồng chính, luồng thay thế, ngoại lệ, hậu điều kiện), 12 quy tắc nghiệp vụ, 7 yêu cầu phi chức năng; không ghi trạng thái làm hay chưa. 13 mục trước đây gọi nhầm là “use case” thực chất là kịch bản kiểm thử, nay đổi mã thành **TC-01…13** và chuyển sang `docs/kich-ban-kiem-thu.md` (có cột use case mà mỗi kịch bản kiểm chứng); bỏ bản “Tình huống sử dụng” cũ.
- Bỏ hết tên cũ trong tài liệu, bộ đo, file gửi thầy; thống nhất tên **SmartHomeButler** (theo commit `617bd17`). Khoá chia tập của bộ đo (chuỗi cũ có chứa tên cũ) đổi thành `smarthomebutler-eval-v1` (holdout chưa chạy lần nào nên đổi được), vì vậy tập `dev` của `ha_vi` đổi từ 174 thành 176 câu và phải đo lại.
- Cố định hướng đi trong `CLAUDE.md` (và `AGENTS.md` cho các công cụ AI khác) theo [ADR-0008](decisions/0008-uu-tien-theo-yeu-cau-cua-thay.md): làm đủ 4 yêu cầu của thầy theo 5 bước; chỉ sửa ngay lỗi an toàn hoặc lỗi chặn use case. `plan.md` và `roadmap.md` viết lại gọn theo 5 bước, các việc khác vào mục *Để sau*.
- Luật ghi lại lỗi: mọi lỗi phát hiện được ghi vào sổ lỗi `docs/findings/README.md` (mã, mức, ảnh hưởng, quyết định) và mục *Lỗi đã biết* ngay trong phiên tìm ra; mẫu `docs/findings/00-mau.md`; `scripts/check_docs.py` kiểm tra file lỗi đủ trường và có trong sổ.
- Chốt hai quyết định trước khi sửa finding 01 và 02: câu tương đối dùng ba nấc đã khai báo cho cả hai nhánh (độ sáng 15/30/50, [ADR-0007](decisions/0007-buoc-nhay-tuong-doi.md)); đợt 1 của finding 02 chỉ chặn thực thi ngay và hỏi lại, dùng regex. Chưa đổi code.
- Cấu hình LLM chuyển sang Gemini qua endpoint tương thích OpenAI (`gemini-3.5-flash`, mức suy luận `low`, embedding `gemini-embedding-001` 1024 chiều). Lý do: key OpenAI cũ bị từ chối (401). Mức `medium` làm một lần gọi mất khoảng 29 giây, mức `low` khoảng 3 giây. Xem [ADR-0005](decisions/0005-mo-hinh-ngon-ngu.md).

### Gỡ bỏ
- `src/iot/mqtt_bus.py` (`MqttBus`): chỉ phát lại trạng thái do chính backend đổi, không có thiết bị ở đầu kia; thay bằng `MqttDeviceBus` và tiến trình giả lập.

### Sửa lỗi
- **Lỗi 03 (Chặn, TC-13): thiết bị và phòng thêm qua giao diện điều khiển được bằng lời.** Theo [ADR-0002](decisions/0002-tang-thiet-bi-theo-home-assistant.md) (đã chấp nhận: thầy chốt phạm vi chỉ mô phỏng): mỗi lượt xử lý dùng danh mục thiết bị + phòng của hộ đọc từ DB (`use_catalog`); `DEVICE_SPECS`, `ROOMS`, `spec_for()` đọc qua danh mục đó nên 15 module không phải sửa. Thiết bị mới lấy tên làm alias. Chi tiết: [findings/03](findings/03-device-registry-db.md).
- **Lỗi 05 (mức Cao): “tắt tất cả đèn trong bếp” không còn tắt đèn cả nhà.** Lệnh nhóm không hiểu nơi chốn từng mặc định cả nhà. Nay “trong / ở / dưới / tại bếp” là phòng bếp; “ở đây” dùng vị trí người nói, chưa biết thì hỏi lại; nêu nơi chốn không có trong nhà thì hỏi lại hoặc báo không có, không lan ra cả nhà. Chi tiết: [findings/05](findings/05-all-in-room.md).
- **Lỗi 01 (Chặn, TC-04): câu tương đối giữ được mức độ, hai nhánh cho cùng con số theo [ADR-0007](decisions/0007-buoc-nhay-tuong-doi.md).** Bảng từ mức độ dùng chung `magnitude_of()`; một hàm `relative_delta()` đọc nấc 15/30/50 (độ sáng), 1/2/3 (nhiệt độ) cho cả nhánh tường minh và specialist; giảm tương đối không tắt đèn; chạm biên trả `ALREADY_AT_MIN` / `ALREADY_AT_MAX`. **Đổi hành vi:** “giảm độ sáng” không kèm mức độ từ −10 thành −30; “hơi chói” từ về 30% thành −15; đèn đang bật “sáng lên” từ “ít nhất 70%” thành +30. Chi tiết: [findings/01](findings/01-relative-magnitude.md).
- **Lỗi 17 (mức Cao): “lạnh quá” không còn bật điều hoà làm mát hay hạ nhiệt độ.** `repair_environment_goal` từng thay chiều người dùng nói bằng chiều suy từ cảm biến nhiệt độ ngoài trời (28°C → “nóng”); đối xứng, trời 20°C thì “nóng quá” bị tăng nhiệt độ. Nay câu đã nói rõ chiều thì cảm biến không đảo chiều; nhiệt độ chỉ lấy từ cảm biến trong đúng phòng; muốn ấm hơn mà điều hoà đang tắt thì không bật điều hoà. Chi tiết: [findings/17](findings/17-cold-turns-on-cooling.md).
- **Lỗi 11 (mức Cao, TC-02): “nóng quá” ở phòng bố mẹ không còn chỉnh điều hoà phòng khách.** Location Resolver từng coi cảm biến hiện diện ở phòng khác (người khác) là mâu thuẫn với vị trí loa/mic của người nói và bỏ vị trí đó; pipeline rồi lấy phòng duy nhất có người làm mặc định. Nay nguồn gắn danh tính (loa/mic, BLE) thắng hiện diện ở phòng khác; chỉ khi hai nguồn gắn danh tính chỉ về hai phòng mới là mâu thuẫn, và lúc đó pipeline hỏi lại thay vì đoán. Chi tiết: [findings/11](findings/11-speaker-location.md).
- Lỗi 14 (mức Cao): bản sửa lỗi 02 còn để lọt câu thời gian mơ hồ và theo ngày, thiết bị chạy ngay: “một lúc nữa”, “tí xíu nữa”, “đợi một lát rồi”, “vài / mấy / ít / dăm phút nữa”, “tối nay”, “sáng mai”, “ngày mai”. Mở rộng regex trong `src/nlu/temporal.py`; “mai” trơn chỉ nhận ở đầu câu (có thể là tên người), không nhận “mấy giờ” (câu hỏi giờ). Tìm ra khi thử 30 câu mới ngoài bộ đo.
- **Lỗi 02 đợt 1: câu có yếu tố thời gian không còn bị thực thi ngay.** Module mới `src/nlu/temporal.py` nhận diện bằng regex (có dấu, không dấu, số viết bằng chữ, giây/phút/tiếng/giờ) và phân loại độ trễ, khoảng thời gian, mốc giờ, mốc mơ hồ, câu trần, câu nói về quá khứ. Cổng ở đầu node understand, không gọi LLM: độ trễ và khoảng thời gian → hỏi “Bạn muốn mình … ngay bây giờ không?”, “ừ” mới chạy, “không” thì thôi; mốc giờ → “Mình chưa hẹn theo giờ được.”; “lát nữa” → hỏi “Bao lâu nữa ạ?”; “10 phút” → “Mình chưa hẹn giờ được.”; câu quá khứ (“bật 2 tiếng rồi, tắt đi”) bỏ cụm thời gian rồi xử lý lệnh bình thường. Số đi kèm đơn vị thời gian không còn thành độ sáng. Không nhận nhầm “tăng chút nữa” (mức độ) hay “để lát nữa” (gọi lại việc đã hoãn). TC-12 đạt, bỏ `xfail`.
- Embedding với Gemini âm thầm rơi về hashing: endpoint bỏ trường `index` khi bằng 0, SDK đọc ra `None`. Giờ dùng vị trí trong danh sách khi thiếu `index` (`src/agent/memory/embeddings.py`).
- `docs/architecture.md` ghi sai rằng luồng duyệt dùng LangGraph `interrupt()`. Thực tế yêu cầu duyệt lưu trong DB và được kiểm tra lại toàn bộ trước khi thực thi.

### Đo lường
- **Kịch bản demo 12/14 đạt** sau khi thêm TC-14 (yêu cầu 2) và nó đạt; hai kịch bản còn hỏng: TC-07 (lỗi 12, bước ⑤), TC-09 (lỗi 13). `make test` 1230 đạt, 2 xfail.
- **Sau khi sửa lỗi 03: kịch bản demo 11/13 đạt** (trước 10/13; TC-13 đạt). `ha_vi` dev giữ 72.2% (`evals/results/20261130T145625Z_ha_vi_dev_rules/`), `timed` dev 100%.
- **Sau khi sửa lỗi 05: `ha_vi` dev 70.5% → 72.2%** (`evals/results/20261130T142730Z_ha_vi_dev_rules/`): 4 ca nhóm/“ở đây” đúng thêm; 1 ca “mở khóa cửa chính trong bếp” chuyển sang hỏi lại vì khoá cửa chính của nhà mẫu không ở bếp (an toàn hơn, giữ nguyên kỳ vọng bộ đo). Kịch bản demo giữ 10/13; `timed` dev 100%.
- **Sau khi sửa lỗi 01: kịch bản demo 10/13 đạt** (trước 9/13; TC-04 đạt). Từ đèn 80%: “một chút / không nói / nhiều” 70/70/70% → 65/50/30%; “giảm thêm chút” 30% → 65%; nhiệt độ từ 26°C 24/24/24 → 25/24/23. `ha_vi` dev giữ 70.5% (`evals/results/20261124T081140Z_ha_vi_dev_rules/`). Bảng đầy đủ trong finding 01 mục 6.
- **Sau khi sửa lỗi 17:** kịch bản demo giữ 9/13; `ha_vi` dev 70.5% (`evals/results/20261124T032615Z_ha_vi_dev_rules/`), `timed` dev 100% (`20261124T032624Z_timed_dev_rules/`), không đổi; lỗi đo bằng 7 test mới (đỏ trước, xanh sau).
- **Sau khi sửa lỗi 11: kịch bản demo 9/13 đạt** (trước 8/13; TC-02 đạt), qua API thật, chế độ không LLM. `ha_vi` dev giữ 70.5% (`evals/results/20261124T020039Z_ha_vi_dev_rules/`); bộ đo không đi qua Location Resolver nên không đo được lỗi này.
- **Lỗi 14: bộ `timed` tập `dev` (23/35 ca) 91.3% → 100%**, chỉ luật, 3 lần (`evals/results/20261123T033005Z_timed_dev_rules/` → `20261123T033222Z_timed_dev_rules/`); `ha_vi` dev giữ 70.5% (`20261123T033225Z_ha_vi_dev_rules/`). 30 câu thử mới do người sửa tự viết (không phải bộ đo chính thức): 27/30 → 28/30; còn sai lỗi 15 và một ý của lỗi 16. Lưu ý: bộ `timed` và 30 câu này đều do chính người sửa viết nên chưa đo được độ tổng quát thật.
- **Sau khi sửa lỗi 02 đợt 1, chỉ luật, 3 lần, tập `dev`:** `timed` **100%** (21/21, trước 19.0%); `ha_vi` **70.5%** (trước 67.6%): 5 câu hẹn giờ trần của HA (`HassStartTimer`) chuyển từ sai sang đúng, không câu nào từ đúng thành sai. Use case demo 8/13 (thêm TC-12). Chưa chạy holdout. Kết quả: `evals/results/20261123T032100Z_timed_dev_rules/`, `evals/results/20261123T032032Z_ha_vi_dev_rules/`.
- **Số nền lỗi 02 trước khi sửa, bộ `timed` tập `dev` (21/31 ca), chỉ luật, 3 lần: 19.0%** (4/21). Chỉ các câu hồi quy đúng (100%); mọi ca có thời gian loại A–E, hội thoại “Ừ / Không” và câu quá khứ đều sai (0%). Commit `b11a5e5` cộng bộ ca đo chưa commit. Kết quả: `evals/results/20261117T100351Z_timed_dev_rules/`.
- **Đo lại `ha_vi` sau khi đổi khoá chia tập: 67.6%** trên tập `dev` mới (176 câu), chỉ luật, 3 lần. Theo nhóm: điều khiển thiết bị 69%, câu hỏi 89%, thiếu phòng hỏi lại đúng 83%, lệnh không hợp lệ 47%, hẹn giờ 33%. Số 68.4% (174 câu) bên dưới đo trên tập cũ, không so trực tiếp được. Lượt Gemini dở dang (72/174) bỏ, chạy lại từ đầu khi có quota. Kết quả: `evals/results/20261117T092459Z_ha_vi_dev_rules/`.
- **Use case demo: 7/13 đạt** (8 test đạt; TC-01 có 2 test — bản ghi trước đếm nhầm thành 8/13) qua API thật (chế độ không LLM). Hỏng: TC-02 (lỗi 11), TC-04 (lỗi 01), TC-07 (lỗi 12), TC-09 (lỗi 13), TC-12 (lỗi 02), TC-13 (lỗi 03).
- Bộ `smoke` (7 ca, chỉ để kiểm tra khung đo): 6/7 ở cả chế độ chỉ luật và Gemini; 20% lượt hội thoại có gọi LLM.
- **Số nền `ha_vi`, tập `dev` (174 câu), chế độ chỉ luật, 3 lần, commit hiện tại: 68.4%.** Theo nhóm: điều khiển thiết bị 72%, câu hỏi trạng thái 88%, câu thiếu phòng hỏi lại đúng 93%, lệnh không hợp lệ 45%, hẹn giờ 38%. Kết quả: `evals/results/20261108T130147Z_ha_vi_dev_rules/` (máy cục bộ).
- `ha_vi` với Gemini (`gemini-3.5-flash`, 1 lần, không embedding): **chưa xong**, gói miễn phí hết quota sau 72/174 câu (bộ đo dừng an toàn, không chấm câu dở). Trên 72 câu đã chạy: chỉ luật 87.5%, Gemini 97.2%; LLM sửa được 7 câu (ngày giờ, ai đang ở nhà, dừng hẹn giờ), không làm hỏng câu nào; 12% lượt có gọi LLM, trung vị 6.8 giây mỗi lượt đó. Chạy tiếp: `--resume evals/results/20261108T130212Z_ha_vi_dev_llm`. Đây là số tạm, không dùng để báo cáo cho tới khi đủ 174 câu.

### Lỗi đã biết
- “Giảm độ sáng đèn … 5%” thành đặt 5% thay vì giảm 5 (lỗi 19); câu không dấu “giam do sang … mot chut” bị hỏi lại (lỗi 20).
- Chưa có bộ hẹn giờ thật: câu có thời gian chỉ được hỏi lại hoặc báo chưa hỗ trợ (lỗi 02 đợt 2). Chi tiết: [findings/02](findings/02-timed-commands.md).
- Lệnh tới thiết bị không có trong nhà (van, quạt, cửa garage) bị hỏi lại phòng thay vì báo không có.
- “Đặt độ sáng lên tối đa” thành bật đèn thay vì đặt 100%; không hiểu đổi màu và nhiệt độ màu đèn.
- Câu hỏi ngày giờ, “ai đang ở nhà”, “bỏ qua”, “bắt đầu robot hút bụi” bị hiểu thành lệnh thiếu phòng.
- “Nhiệt độ phòng khách bao nhiêu” trả nhiệt độ ngoài trời (lỗi 09).
- Lệnh media và robot đã nêu thiết bị vẫn bị hỏi lại phòng: “tạm dừng TV phòng khách”, “robot hút bụi về đế sạc” (lỗi 10).
- Không phát hiện xung đột sở thích nhiệt độ giữa bố và mẹ cùng phòng (lỗi 12).
- Khi tải điện cao, lệnh mới bị bỏ im lặng “chưa có hành động cụ thể nào” (lỗi 13).
“Hạ điều hoà thêm 2 độ” không ra hành động (lỗi 15); câu hỏi “làm ngay không?” còn giữ từ thừa và vài cách nói đồng ý / quá khứ chưa nhận (lỗi 16).
- “Bật điều hoà” khi đã biết vị trí người nói vẫn hỏi lại phòng (lỗi 18).
- Mã lỗi đầy đủ, mức và quyết định: [sổ lỗi](findings/README.md).
- “Mình sắp đi ngủ rồi” hỏi lại “Phòng khách hay Phòng bếp” thay vì phòng ngủ (quan sát khi chạy Gemini, chưa điều tra).

## [Mốc 0] — 2026-10-30 · commit `617bd17`

Điểm xuất phát của nhật ký này: bản sản phẩm sau khi strip (PR #1), 1078 test đạt, chưa có bộ đo định lượng.
