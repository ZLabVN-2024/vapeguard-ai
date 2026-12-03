# Kế hoạch dự án VapeGuard AI

## 1. Mục tiêu và nguyên tắc

Xây dựng hệ thống cảnh báo sớm hành vi hút thuốc lá và sử dụng vape trong trường học, vận hành được trên máy phổ thông lẫn GPU, có giao diện quản lý bằng chứng và quy trình xác minh rõ ràng. Hệ thống không tự động kết luận vi phạm; AI chỉ ưu tiên sự kiện để con người xem lại.

- Tối thiểu hóa dữ liệu: chỉ đối sánh khuôn mặt khi có sự kiện hành vi.
- Hai bước xác minh: danh tính và hành vi được xác minh độc lập.
- Có thể truy vết: lưu thời gian, camera, khu vực, tín hiệu, snapshot và trạng thái.
- Privacy by default: nhận diện mặc định tắt, chỉ bật sau khi hoàn tất thủ tục phù hợp.
- Chạy cục bộ: không gửi ảnh học sinh lên dịch vụ bên thứ ba.

## 2. Phạm vi phiên bản 0.2

### Đã triển khai

- FastAPI + SQLite + WebSocket cho camera, sự kiện và dashboard realtime.
- YOLO detect, pose, ByteTrack và temporal fusion.
- Lưu snapshot và dữ liệu sự kiện theo retention.
- Cơ sở dữ liệu học sinh: mã, họ tên, lớp, ảnh, embedding và thời điểm đồng thuận.
- Đối sánh khuôn mặt nhẹ trên CPU tại thời điểm có cảnh báo.
- Trạng thái danh tính: chưa biết, gợi ý khớp, đã xác minh, đã bác bỏ hoặc đang tắt.
- Dashboard responsive cho tổng quan, camera, sự kiện, học sinh và huấn luyện.
- Docker CPU mặc định và Docker profile NVIDIA GPU.

### Ngoài phạm vi phiên bản 0.2

- Tự động gửi quyết định kỷ luật.
- Nhận diện người lạ trên toàn bộ luồng camera.
- Đồng bộ cloud hoặc chia sẻ dữ liệu liên trường.
- Phân quyền nhiều vai trò và audit log bất biến.

## 3. Lộ trình

### Giai đoạn A — thử nghiệm kỹ thuật

- Train lại detector ba lớp `vape`, `cigarette`, `smoke`; checkpoint hai lớp hiện tại không đủ phạm vi nghiệp vụ.
- Dùng hai video dương tính vape/thuốc lá và video lớp học âm tính làm smoke test bắt buộc cho mỗi checkpoint.
- Thu 20–50 giờ video từ đúng góc camera dự kiến theo quy trình bảo vệ dữ liệu.
- Bổ sung hard negatives: uống nước, ăn, dùng bút/điện thoại, che miệng, khẩu trang, hơi nước.
- Đo false alarms/camera-hour, recall theo khoảng cách và độ trễ cảnh báo.
- Kiểm thử CPU 4/8 lõi, RAM 8/16 GB và GPU 8 GB.

Tiêu chí qua giai đoạn: chạy ổn định 24 giờ, không rò dữ liệu ngoài LAN, snapshot và sự kiện khớp thời gian, tỷ lệ cảnh báo sai đạt ngưỡng do nhà trường phê duyệt.

### Giai đoạn B — nâng chất lượng nhận diện

- Thay baseline Haar + DCT bằng OpenCV SFace hoặc ArcFace ONNX chạy cục bộ.
- Hỗ trợ 3–5 ảnh đăng ký mỗi học sinh, kiểm tra độ sắc nét/góc mặt và chống ảnh giả cơ bản.
- Hiệu chỉnh threshold trên tập validation riêng của trường, báo cáo ROC/FAR/FRR theo điều kiện ánh sáng.
- Không cho xác minh nếu điểm dưới ngưỡng hoặc ảnh mặt quá nhỏ/mờ.

Tiêu chí qua giai đoạn: FAR/FRR được đo và phê duyệt; mọi kết quả vẫn cần người xác minh.

### Giai đoạn C — vận hành có kiểm soát

- Thêm đăng nhập, RBAC (quản trị, giám sát, chỉ xem) và audit log.
- HTTPS/reverse proxy, mã hóa backup, xoay vòng secret và giám sát dung lượng.
- Chính sách retention riêng cho sự kiện đã bác bỏ, đã xác nhận và hồ sơ sinh trắc học.
- Quy trình khiếu nại/sửa sai và xuất báo cáo minh bạch.

### Giai đoạn D — pilot và đánh giá

- Pilot tại một khu vực giới hạn trong 4–6 tuần.
- Review hàng tuần cảnh báo sai, nhóm học sinh bị ảnh hưởng và tải công việc giám sát.
- Chỉ mở rộng khi các bên có thẩm quyền chấp thuận.

## 4. Mô hình dữ liệu

- `students`: hồ sơ định danh, lớp, ảnh, embedding, thời điểm đồng thuận, trạng thái.
- `events`: camera/khu vực, track tạm, thời gian, điểm hành vi, tín hiệu, snapshot, gợi ý danh tính, điểm khớp và trạng thái xác minh.
- `track_id` chỉ có ý nghĩa tạm thời trong một camera worker, không phải định danh học sinh.

## 5. Kiểm thử bắt buộc trước production

- Unit: temporal fusion, database migration, face encoding/matching và retention.
- API: upload sai định dạng, ảnh nhiều/không có mặt, mã trùng, xóa hồ sơ, xác minh sự kiện.
- UI: bàn phím, focus, 375/768/1024/1440 px, lỗi mạng, danh sách dài, ảnh mất.
- Hiệu năng: 1/2/4 camera, CPU và GPU, theo dõi FPS/RAM/VRAM/nhiệt độ.
- An toàn: upload quá cỡ, CORS, phân quyền, backup/restore, truy cập snapshot.
- Nghiệp vụ: hai người review độc lập một tập sự kiện để đo mức đồng thuận.

## 6. Rủi ro và giảm thiểu

- Nhận nhầm học sinh: threshold bảo thủ, nhiều ảnh đăng ký, `possible_match`, người xác minh.
- Cảnh báo hành vi sai: temporal fusion, hard negatives, hiển thị tín hiệu và snapshot.
- Lộ dữ liệu: chạy LAN, phân quyền thư mục, HTTPS, retention, audit log, backup mã hóa.
- Thiên lệch ánh sáng/góc mặt: đánh giá theo từng camera và dừng triển khai nếu sai lệch cao.
- Quá tải máy: model nhỏ, 416 px, bỏ frame, giới hạn camera và một app worker.

## 7. Tiêu chí hoàn thành production

- Chỉ số chất lượng được đo trên dữ liệu camera thật và đạt ngưỡng đã phê duyệt.
- Có xác thực, RBAC, audit log, HTTPS, backup/restore và tài liệu vận hành.
- Có đánh giá tác động quyền riêng tư, cơ chế thông báo/đồng thuận phù hợp và quy trình khiếu nại.
- Không có quyết định tự động; người quản lý chịu trách nhiệm cho xác minh cuối cùng.
