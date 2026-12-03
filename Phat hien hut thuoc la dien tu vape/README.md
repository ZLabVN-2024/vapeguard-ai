# Hệ thống giám sát khói và vape bằng ESP32

## 1. Giới thiệu

Dự án sử dụng ESP32 để giám sát tín hiệu từ hai cảm biến khí analog MP và MQ. Khi một trong hai cảm biến vượt ngưỡng, hệ thống sẽ:

- Bật LED đỏ và tắt LED xanh.
- Kích hoạt buzzer theo nhịp 10 Hz.
- Hiển thị cảnh báo trên LCD 20x4.
- Gửi trạng thái vi phạm lên Firebase Realtime Database bằng HTTPS REST API.

Nếu không kết nối được Wi-Fi, thiết bị tự chuyển sang chế độ offline. Việc đọc cảm biến, cảnh báo bằng LED, buzzer và LCD vẫn hoạt động bình thường.

## 2. Phần cứng

| Thiết bị | Chân ESP32 | Chức năng |
|---|---:|---|
| Cảm biến MP - AO | GPIO32 | Đọc tín hiệu analog MP |
| Cảm biến MQ - AO | GPIO33 | Đọc tín hiệu analog MQ |
| LED xanh | GPIO19 | Báo trạng thái an toàn |
| LED đỏ | GPIO18 | Báo trạng thái vi phạm |
| Buzzer chủ động | GPIO16 | Cảnh báo âm thanh theo nhịp 10 Hz |
| LCD SDA | GPIO21 | Dữ liệu I2C |
| LCD SCL | GPIO22 | Xung nhịp I2C |
| LCD I2C | Địa chỉ `0x27` | Màn hình 20 cột, 4 dòng |

Tất cả thiết bị phải nối chung GND với ESP32.

> **Lưu ý:** Điện áp tại GPIO32 và GPIO33 không được vượt quá mức cho phép của ESP32. Nếu chân AO của module cảm biến có thể lên gần 5 V, cần dùng cầu chia áp trước khi nối vào ESP32.

## 3. Ngưỡng cảnh báo

Hệ thống sử dụng điều kiện OR:

```text
MP >= 3500 HOẶC MQ >= 1800  =>  CẢNH BÁO
```

Các ngưỡng hiện tại trong chương trình:

| Cảm biến | Bật cảnh báo | Cho phép tắt cảnh báo |
|---|---:|---:|
| MP | 3500 | Dưới 3300 |
| MQ | 1800 | Dưới 1600 |

Giá trị phải vượt ngưỡng liên tục 800 ms mới kích hoạt cảnh báo. Sau khi cảnh báo, cả MP và MQ phải xuống dưới ngưỡng tắt liên tục 5 giây thì hệ thống mới trở lại trạng thái an toàn. Cơ chế này giúp tránh LED và buzzer nhấp nháy khi số đo dao động sát ngưỡng.

## 4. Xử lý tín hiệu cảm biến

Mỗi kênh ADC được xử lý qua hai tầng lọc:

1. Lấy trung vị của 21 mẫu để loại bỏ các xung nhiễu bất thường.
2. Dùng bộ lọc EMA để làm mượt giá trị hiển thị và giá trị dùng cho cảnh báo.

ESP32 bỏ lần chuyển đổi đầu tiên sau khi chuyển kênh ADC nhằm giảm ảnh hưởng xuyên nhiễu giữa GPIO32 và GPIO33.

## 5. Trạng thái LED và buzzer

| Trạng thái | LED xanh | LED đỏ | Buzzer |
|---|---|---|---|
| Khởi động | Tắt | Tắt | Tắt |
| An toàn | Bật | Tắt | Tắt |
| Cảnh báo | Tắt | Bật | Nhịp 10 Hz |

Buzzer trong chương trình được điều khiển theo kiểu buzzer chủ động: bật 50 ms và tắt 50 ms, tương ứng 10 chu kỳ mỗi giây.

## 6. Giao diện LCD 20x4

### Khi đang kết nối Wi-Fi

```text
GIAM SAT KHOI & VAPE
  DANG KET NOI WIFI
 DANG THIET LAP MANG
    VUI LONG CHO...
```

Tên và mật khẩu Wi-Fi không được hiển thị trên LCD hoặc Serial.

### Khi hoạt động bình thường

```text
GIAM SAT KHOI & VAPE
MP:2005    NG:3500
MQ: 997    NG:1800
 TRANG THAI: AN TOAN
```

### Khi hoạt động offline

```text
GIAM SAT KHOI & VAPE
MP:2005    NG:3500
MQ: 997    NG:1800
  AN TOAN | OFFLINE
```

### Khi phát hiện vi phạm

```text
GIAM SAT KHOI & VAPE
MP:3600    NG:3500
MQ:1900    NG:1800
PHAT HIEN KHOI/VAPE!
```

## 7. Wi-Fi và chế độ offline

Khi khởi động, ESP32 thử kết nối Wi-Fi trong 10 giây:

- Kết nối thành công: thiết bị gửi dữ liệu lên Firebase.
- Kết nối thất bại: thiết bị chuyển sang chế độ offline.
- Trong chế độ offline, chức năng phát hiện và cảnh báo tại chỗ vẫn hoạt động.
- ESP32 tiếp tục thử kết nối lại Wi-Fi sau mỗi 10 giây.
- Khi mạng phục hồi, thiết bị tự gửi lại trạng thái hiện tại lên Firebase.

Sao chép `secrets.example.h` thành `secrets.h` trong cùng thư mục rồi điền Wi-Fi và Firebase của bạn. `secrets.h` chứa cấu hình kết nối hiện tại và được đưa vào repository theo yêu cầu của chủ dự án. Nếu chưa tạo tệp này, firmware dùng các giá trị mẫu trong `secrets.example.h`:

```cpp
constexpr char WIFI_TEN[] = "...";
constexpr char WIFI_MAT_KHAU[] = "...";
```

## 8. Firebase Realtime Database

Dữ liệu được gửi bằng HTTPS REST API, phương thức `PATCH`, không sử dụng token xác thực.

Đường dẫn dữ liệu:

```text
/phong_hoc_1
```

URL REST:

```text
https://YOUR_PROJECT-default-rtdb.asia-southeast1.firebasedatabase.app/phong_hoc_1.json
```

Thiết bị cập nhật Firebase định kỳ mỗi 5 giây. Khi trạng thái `vi_pham` thay đổi, thiết bị ưu tiên gửi trong khoảng 1 giây.

### Cấu trúc dữ liệu

```json
{
  "ten": "Phong hoc 1",
  "vi_pham": false,
  "trang_thai": "AN_TOAN",
  "ly_do": "KHONG_VI_PHAM",
  "mp": 2005,
  "mq": 997,
  "nguong_mp": 3500,
  "nguong_mq": 1800,
  "led_do": false,
  "buzzer": false,
  "wifi_rssi": -50,
  "thoi_gian_chay_ms": 120000,
  "cap_nhat_luc": 0
}
```

Ý nghĩa các trường:

| Trường | Ý nghĩa |
|---|---|
| `ten` | Tên vị trí lắp đặt |
| `vi_pham` | `true` khi có cảnh báo, ngược lại là `false` |
| `trang_thai` | `KHOI_DONG`, `AN_TOAN` hoặc `CANH_BAO` |
| `ly_do` | Mô tả ngắn nguyên nhân trạng thái |
| `mp`, `mq` | Giá trị cảm biến đã lọc |
| `nguong_mp`, `nguong_mq` | Ngưỡng bật cảnh báo |
| `led_do` | Trạng thái cảnh báo LED đỏ |
| `buzzer` | Trạng thái cảnh báo âm thanh |
| `wifi_rssi` | Cường độ tín hiệu Wi-Fi, đơn vị dBm |
| `thoi_gian_chay_ms` | Thời gian ESP32 đã chạy, đơn vị ms |
| `cap_nhat_luc` | Timestamp do máy chủ Firebase tạo |

## 9. Serial Monitor

Mở Serial Monitor ở tốc độ `115200 baud`. Thiết bị in giá trị tức thời, giá trị đã lọc, ngưỡng và trạng thái OR mỗi giây.

Ví dụ:

```text
TRANG_THAI=AN_TOAN | MP tuc_thoi/loc=2010/2005 nguong=3500 | MQ tuc_thoi/loc=1001/997 nguong=1800 | OR=0
```

Có thể gửi ký tự `L` hoặc `l` qua Serial Monitor để khởi tạo lại LCD.

## 10. Biên dịch và nạp chương trình

1. Cài Arduino IDE.
2. Cài board ESP32 trong Boards Manager.
3. Cài thư viện `LiquidCrystal_I2C`.
4. Chọn đúng loại board ESP32 và cổng COM.
5. Sao chép `secrets.example.h` thành `secrets.h`, điền thông tin Wi-Fi và Firebase rồi mở `main.ino`.
6. Nhấn **Verify** để biên dịch.
7. Nhấn **Upload** để nạp chương trình.
8. Mở Serial Monitor ở `115200 baud` để kiểm tra.

Firmware đã được kiểm tra biên dịch với nền tảng ESP32. Việc dùng Wi-Fi, HTTPS và TLS làm dung lượng chương trình lớn hơn đáng kể so với bản chỉ hoạt động offline.

## 11. Lưu ý bảo mật

Thiết lập hiện tại phù hợp cho mô hình thử nghiệm:

- Firebase không sử dụng xác thực, vì vậy Database Rules phải cho phép ghi công khai.
- Bất kỳ ai biết URL đều có thể đọc hoặc sửa dữ liệu nếu Rules cho phép.
- Kết nối dùng HTTPS nhưng firmware đang bỏ bước kiểm tra chứng thư CA bằng `setInsecure()`.
- Tên và mật khẩu Wi-Fi được lưu trực tiếp trong firmware.

Khi triển khai thực tế, nên bật Firebase Authentication, giới hạn Database Rules và xác minh chứng thư TLS.

