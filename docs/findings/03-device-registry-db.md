# Finding 03 — Agent không nhận thiết bị thêm qua giao diện

- **Ngày ghi nhận:** 2026-11-30 (dòng sổ lỗi có từ trước)
- **Commit kiểm tra:** `36c6aa0` (nhánh `fix/03-device-registry-db`)
- **Mức:** Chặn (TC-13; nền cho yêu cầu 2: thiết bị giả lập tự khai báo qua MQTT)
- **Trạng thái:** Đã sửa (nhánh `fix/03-device-registry-db`, chưa commit)
- **Script tái hiện:** `test_tc13_thiet_bi_moi_dieu_khien_duoc` trong `tests/test_usecases/test_usecases.py` (chạy với `--runxfail`)

---

## 1. Đang nói về phần nào

TC-13: bố thêm "Đèn cầu thang" ở phòng khách qua `POST /api/v1/devices`, rồi nói "Bật đèn cầu thang." Đúng là đèn cầu thang bật. Theo [ADR-0002](../decisions/0002-tang-thiet-bi-theo-home-assistant.md) (đã chấp nhận 2026-11-30), kho thiết bị trong DB là nguồn duy nhất agent đọc lúc chạy; tên thiết bị và phòng được đổ vào bộ hiểu câu lúc chạy, giống Home Assistant Assist đổ danh sách tên vào mẫu câu.

## 2. Vấn đề tìm ra

Thiết bị được tạo trong DB, bus điều khiển được nó (`spec_from_device`), nhưng agent hiểu câu bằng danh sách **cố định** của nhà mẫu: `DEVICE_SPECS`, `DEVICE_BY_SLUG`, `ROOMS` trong [`src/iot/registry.py`](../../src/iot/registry.py). 15 file ngoài registry đọc trực tiếp ba tên này (nhiều nhất: `normalizer.py`, `understanding.py`, `context.py`, `goal_author.py`, `grounding.py`), và khoảng 20 file khác gọi `spec_for()` dựa trên cùng danh sách. Thiết bị mới không có trong danh sách nên "đèn cầu thang" không khớp thiết bị nào; câu bị hỏi lại phòng hoặc bị bỏ qua. Kết quả TC-13: đèn vẫn tắt.

Cùng gốc: phòng người dùng tự thêm cũng không được nhận vì `ROOMS` cố định.

## 3. Đã test như thế nào

`pytest --runxfail -k tc13`: sau khi tạo thiết bị và gửi "Bật đèn cầu thang.", trạng thái `power` vẫn là `off`.

## 4. Hướng giải

### 4.1 Đề xuất: "danh mục đang dùng" theo từng lượt

1. Trong `registry.py`, giữ danh sách nhà mẫu dưới tên mới `DEMO_DEVICE_SPECS` (dùng để seed DB và làm khuôn thiết bị), và thêm một **danh mục đang dùng** đặt theo từng lượt xử lý (`contextvars`): danh sách thiết bị, tra theo slug, danh sách phòng.
2. `DEVICE_SPECS`, `DEVICE_BY_SLUG`, `ROOMS`, `spec_for()` trở thành **lớp đọc qua** danh mục đang dùng. 15 file đang import chúng **không phải sửa**, vì chúng chỉ duyệt, tra và kiểm tra `in`. Không đặt danh mục thì mặc định là nhà mẫu, nên mọi test và bộ đo hiện có chạy như cũ.
3. `agent_runner` (đường `/agent/command`) và `nlu_gateway` dựng danh mục từ DB của hộ (thiết bị + phòng) rồi đặt nó trong suốt lượt xử lý. Thiết bị có trong nhà mẫu giữ tên gọi khác (alias) và vai trò đã khai báo; thiết bị mới lấy tên của nó làm alias (có dấu và không dấu).
4. Ngoài phạm vi lần này, ghi rõ: vòng nền `automation` vẫn dùng nhà mẫu; nối sau khi giả lập MQTT tự khai báo thiết bị.

Lý do chọn cách này thay vì sửa từng file: plan đã ghi rủi ro "chuyển 13 file khỏi `DEVICE_SPECS` làm vỡ nhiều chỗ". Lớp đọc qua gom thay đổi về một chỗ, còn hành vi với nhà mẫu không đổi.

### 4.2 Test cần viết trước khi sửa (phải đỏ)

- [x] TC-13 đạt (gỡ `xfail`).
- [x] Danh mục đang dùng: đặt danh mục có "Đèn cầu thang" thì `analyze("bật đèn cầu thang")` khớp đúng slug; ra khỏi phạm vi thì quay về nhà mẫu.
- [x] Phòng mới thêm qua API ("Phòng làm việc") + thiết bị trong đó → "tắt đèn phòng làm việc" khớp đúng.
- [x] Hồi quy: thiết bị nhà mẫu đọc từ DB vẫn giữ alias cũ ("đèn trần phòng khách" → `den_chum_phong_khach`); `make test`, `ha_vi`, `timed` không giảm.

### 4.3 Quyết định cần chốt

- [x] Cách 4.1 (danh mục đang dùng theo lượt, lớp đọc qua) thay vì sửa tay 15 file. Chốt 2026-11-30.
- [x] Alias của thiết bị mới chỉ lấy từ tên; chưa thêm ô nhập alias trên giao diện (để sau). Chốt 2026-11-30.

## 5. Kết quả sửa (2026-11-30)

- `src/iot/registry.py`: `DeviceCatalog`, `use_catalog()`, `active_catalog()`, `catalog_from_rows()`. `DEVICE_SPECS`, `DEVICE_BY_SLUG`, `ROOMS`, `spec_for()` đọc qua danh mục đang dùng; danh sách nhà mẫu đổi tên thành `DEMO_DEVICE_SPECS` / `DEMO_ROOMS`. Bản ghi có capability lạ thì bỏ capability đó thay vì hỏng cả lượt.
- `src/services/context.py`: `device_catalog(session, household_id)` đọc thiết bị và phòng của hộ. `agent_runner.run_command` và `nlu_gateway.analyze` đặt danh mục này trong suốt lượt (kể cả phần chạy bằng `asyncio.to_thread`).
- Không sửa 15 file đang import danh sách cố định. Hai chỗ sửa nhỏ cho kiểu dữ liệu: `normalizer.py:544`, `pipeline.py:1215`.
- Test: `tests/test_iot/test_active_catalog.py` (3), `tests/test_api/test_device_catalog_api.py` (phòng mới + thiết bị mới điều khiển bằng lời), gỡ `xfail` của TC-13.
- Số đo: TC-13 đạt, kịch bản demo 10/13 → **11/13**; `make test` 1218 đạt, 2 xfail; `ha_vi` dev giữ 72.2%, `timed` dev 100% (bộ đo chạy với nhà mẫu, không qua DB, nên không kỳ vọng đổi). Thời gian chạy test không đổi đáng kể (cùng bộ test 21 s trước, 22–28 s sau).
- Chưa làm: vòng nền `automation` vẫn dùng nhà mẫu; ô nhập alias trên giao diện.
