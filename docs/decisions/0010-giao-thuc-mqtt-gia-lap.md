# ADR-0010: Giả lập thiết bị là tiến trình riêng, nói chuyện với backend qua MQTT

- **Trạng thái:** Đã chấp nhận (nhóm duyệt 2026-12-03)
- **Ngày:** 2026-12-03
- **Người quyết định:** Nhóm G10

## Bối cảnh

Yêu cầu 2 của thầy: giả lập kết nối thiết bị và thể hiện được luồng tới thiết bị giả lập. [ADR-0002](0002-tang-thiet-bi-theo-home-assistant.md) (đã chấp nhận, thầy chốt chỉ mô phỏng) quyết định tách giả lập thành tiến trình riêng, nói chuyện qua MQTT, tự khai báo bằng MQTT Discovery. ADR này chốt **cách làm cụ thể**.

Hiện trạng: `src/iot/simulator.py` (máy trạng thái thiết bị) chạy **trong** backend. `MqttBus` chỉ phát thêm trạng thái lên broker sau khi chính backend đã đổi trạng thái; không có tiến trình thiết bị nào ở đầu kia, không có Discovery, không có xác nhận từ thiết bị.

## Quyết định

1. **Tiến trình giả lập riêng** `python -m src.devicesim` (lệnh `make sim`). Nó tự giữ trạng thái thiết bị như thiết bị thật, **không đọc DB của backend**. Danh sách thiết bị khởi đầu là nhà mẫu (`DEMO_DEVICE_SPECS`); máy trạng thái dùng lại `src/iot/simulator.py`.
2. **Tự khai báo theo MQTT Discovery của Home Assistant:** mỗi thiết bị phát bản tin giữ lại (retained) lên `homeassistant/<loại>/smarthomebutler_<hộ>/<slug>/config` gồm tên, phòng (`suggested_area`), loại, chức năng, topic lệnh, topic trạng thái, topic sẵn sàng. Có Last Will `offline` để backend biết khi giả lập tắt.
3. **Topic lệnh và trạng thái giữ như hiện có:** `home/<hộ>/<slug>/set` và `home/<hộ>/<slug>/state`. Mỗi lệnh mang `request_id`; giả lập trả trạng thái mới kèm đúng `request_id`. Backend chờ xác nhận tối đa 2 giây; quá hạn thì báo "thiết bị không phản hồi", không coi là đã làm.
4. **Backend (`MqttDeviceBus`, thay `MqttBus`):** nghe Discovery → thêm hoặc cập nhật thiết bị trong DB (nối với lỗi 03: thiết bị tự khai báo được agent nhận ngay); nghe trạng thái và sẵn sàng → cập nhật DB, đẩy WebSocket như hiện nay.
5. **Thiết bị thêm trên giao diện khi chạy MQTT:** backend gửi yêu cầu `smarthomebutler/<hộ>/provision`, giả lập tạo thiết bị ảo rồi tự khai báo như mục 2. Thiết bị chỉ được dùng sau khi khai báo về.
6. **Mặc định vẫn là bus trong tiến trình** (`MQTT_ENABLED=false`) để test, bộ đo và người mới clone chạy được ngay. Chế độ MQTT bật khi demo.
7. **Mỗi bước của luồng sinh sự kiện** (lệnh gửi đi, topic, payload, xác nhận, độ trễ) để màn hình luồng (phần sau của bước ③) hiển thị.

## Phương án đã cân nhắc

- **Giữ giả lập trong backend, chỉ thêm Discovery:** ít việc, nhưng không thể hiện được "kết nối tới thiết bị" — lệnh không thật sự đi qua broker tới một bên khác.
- **Dùng Home Assistant thật làm tầng thiết bị:** đúng chuẩn nhất nhưng thêm một hệ thống lớn để cài và demo, vượt phạm vi.
- **Giả lập đọc DB của backend:** dễ đồng bộ nhưng sai mô hình (thiết bị thật không đọc DB của trợ lý).

## Hệ quả

- Demo cần chạy 3 tiến trình: Mosquitto (`make broker`), giả lập (`make sim`), backend (`make run` với `MQTT_ENABLED=true`).
- Thêm test giao thức không cần broker (client MQTT giả trong tiến trình) và một test tích hợp chạy Mosquitto thật, tự bỏ qua khi máy không có Mosquitto.
- Mở đường cho thiết bị thật: thiết bị nào nói đúng Discovery và topic lệnh là cắm vào được.

## Nguồn

- Home Assistant Developer Docs: MQTT Discovery, MQTT Light/Climate (JSON schema), availability.
- [ADR-0002](0002-tang-thiet-bi-theo-home-assistant.md), [finding 03](../findings/03-device-registry-db.md).
