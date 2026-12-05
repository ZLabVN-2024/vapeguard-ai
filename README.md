# VapeGuard AI

Hệ thống AI Vision hỗ trợ phát hiện hành vi hút thuốc lá và sử dụng thuốc lá điện tử trong trường học. Pipeline kết hợp YOLO detect, YOLO Pose, ByteTrack, phân tích chuỗi thời gian và đối sánh khuôn mặt tùy chọn. Dashboard lưu ảnh bằng chứng, thời gian, camera/khu vực, mức tin cậy và gợi ý tên + lớp để người quản lý xác minh.

> Đây là hệ thống hỗ trợ rà soát, không phải công cụ tự động kết luận hoặc kỷ luật học sinh. Kết quả hành vi và khuôn mặt đều có thể sai và phải được người có thẩm quyền xác minh.

## Kiến trúc

```text
USB/RTSP -> YOLO thiết bị + khói ----\
          YOLO Pose + ByteTrack ---------> Temporal Fusion -> sự kiện + snapshot
          YOLO vật gây nhiễu --------/                              |
                                                                  v
                               đối sánh khuôn mặt khi có sự kiện -> SQLite
                                                                  |
                                                        FastAPI/WS -> React
```

- Khói/hơi chỉ là tín hiệu hỗ trợ, không tự tạo kết luận.
- Nhận diện khuôn mặt không chạy liên tục; chỉ đối sánh khi bộ phát hiện hành vi tạo sự kiện.
- Kết quả khuôn mặt ban đầu có trạng thái `possible_match`; dashboard yêu cầu xác minh hoặc bác bỏ.
- Ảnh bằng chứng, ảnh đăng ký và SQLite được lưu cục bộ trong `data/`.

Kế hoạch phát triển chi tiết: [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## Chạy nhanh bằng Docker — máy phổ thông/CPU

Yêu cầu Docker Engine + Docker Compose v2, RAM khuyến nghị từ 8 GB. Đặt model đã huấn luyện tại `models/vape_best.pt` để có hiệu năng CPU tốt nhất.

```bash
cp .env.example .env
docker compose up --build -d vapeguard
docker compose logs -f vapeguard
```

Mở dashboard tại <http://localhost:8000>, API docs tại <http://localhost:8000/docs> và health check tại <http://localhost:8000/api/health>.

Docker tự build giao diện; không cần cài Node.js hoặc build `frontend/dist` trên máy chủ. Nếu chỉ chạy video thử hoặc camera CCTV, hoặc máy không có thiết bị `/dev/video0`, xóa khối `devices` trong service đang dùng của `docker-compose.yml` trước khi khởi động. Ánh xạ USB hiện tại dành cho Linux có webcam tương ứng.

Nếu cổng `8000` đang được ứng dụng khác sử dụng, đặt `VAPEGUARD_PORT=8010` trong `.env` và truy cập <http://localhost:8010>.

Cấu hình CPU mặc định dùng ảnh 416 px, 4 luồng CPU và một worker ứng dụng để tránh nhân đôi model. Có thể đổi trong `.env`:

```dotenv
CPU_THREADS=4
INFERENCE_IMGSZ=416
STREAM_MAX_SIZE=960
JPEG_QUALITY=78
FACE_RECOGNITION_ENABLED=false
FACE_MATCH_THRESHOLD=0.86
```

Sau khi đã hoàn tất quy trình đồng thuận/căn cứ xử lý dữ liệu, đặt `FACE_RECOGNITION_ENABLED=true`, rồi chạy lại:

```bash
docker compose up -d --force-recreate vapeguard
```

Với USB webcam trên Linux, service `vapeguard` đã map thiết bị thật thông qua cấu hình sau trong `docker-compose.yml`:

```yaml
devices:
  - "${VAPEGUARD_CAMERA_DEVICE:-/dev/video0}:${VAPEGUARD_CAMERA_DEVICE:-/dev/video0}"
```

Repository đã cấu hình sẵn thiết bị qua biến `VAPEGUARD_CAMERA_DEVICE=/dev/video0`. Sau khi đổi hoặc cắm lại webcam, recreate container để Docker cấp thiết bị:

```bash
docker compose up -d --force-recreate vapeguard
```

Nếu máy có nhiều webcam vật lý, thêm từng node capture tương ứng vào `devices`. Backend sẽ tự gộp các node phụ thuộc cùng một webcam và chỉ hiện mỗi thiết bị vật lý một lần.

Dashboard chỉ liệt kê node USB thật đang tồn tại trong `/dev` của tiến trình chạy backend; các cổng 0–3 không còn được tạo giả. Nếu gắn thêm webcam, bấm **Quét lại thiết bị**. Một webcam có nhiều node video sẽ được gộp theo thiết bị vật lý để tránh hiển thị trùng.

RTSP camera không cần map thiết bị. Chọn **Camera CCTV**, nhập URL `rtsp://`, `rtsps://`, `http://` hoặc `https://`, rồi bấm **Kiểm tra kết nối CCTV**. Hệ thống chỉ cho lưu sau khi mở được nguồn và đọc được một khung hình. Đảm bảo container truy cập được cùng VLAN/mạng chứa camera và tài khoản camera có quyền xem luồng.

## Chạy Docker với NVIDIA GPU

Yêu cầu NVIDIA Container Toolkit và driver tương thích CUDA 12.8.

```bash
cp .env.example .env
docker compose --profile gpu up --build -d vapeguard-gpu
docker compose logs -f vapeguard-gpu
```

Profile GPU tự bật suy luận FP16, cuDNN autotuning và TF32 trên card hỗ trợ. Dashboard sẽ hiện nhãn **GPU · tăng tốc AI** cùng mức VRAM; nếu nhãn vẫn là CPU, kiểm tra bằng `python scripts/check_gpu.py` trước khi demo. Các hiệu ứng giao diện cũng chỉ animate `transform/opacity` để trình duyệt dùng compositor GPU, nhưng phần này không thay thế CUDA cho mô hình AI.

Không chạy đồng thời service CPU và GPU vì cùng dùng cổng `8000`. Dừng hệ thống bằng `docker compose down`.

## Chạy phát triển cục bộ bằng GPU

```bash
cp .env.example .env
./scripts/bootstrap.sh
source .venv/bin/activate
python scripts/check_gpu.py
make dev
```

- Frontend Vite: <http://localhost:5173>
- Backend: <http://localhost:8000>

Sau `npm --prefix frontend run build`, FastAPI phục vụ dashboard production tại cổng `8000`.

## Sử dụng dashboard

Dashboard khởi tạo với `config/cameras.yaml` rỗng: không có camera, thumbnail hay luồng demo nào tự xuất hiện. Camera chỉ được tạo sau khi người dùng bấm **Thêm camera**, chọn USB/CCTV thực tế và vượt qua bước kiểm tra kết nối. Sau khi thêm thành công, cấu hình mới được lưu để dùng cho các lần chạy sau.

1. Vào **Camera** → **Thêm nguồn camera**, sau đó chọn rõ một trong ba loại: **USB / Webcam đang kết nối**, **Camera CCTV (RTSP/HTTP)** hoặc **Video thử**. Video trong `data/demo/` được liệt kê tự động.
2. Vào **Học sinh** để đăng ký mã, họ tên, lớp và một ảnh chính diện. Form yêu cầu xác nhận căn cứ/sự đồng thuận.
3. Vào **Sự kiện** để xem ảnh bằng chứng, tín hiệu AI, thời gian và gợi ý danh tính.
4. Xác minh hoặc bác bỏ gợi ý danh tính, sau đó xác nhận/loại bỏ cảnh báo hành vi.
5. Xóa hồ sơ học sinh khi hết mục đích xử lý; ảnh đăng ký và embedding tương ứng sẽ bị xóa.

Ảnh đăng ký nên đủ sáng, chỉ có một khuôn mặt, nhìn gần chính diện. Baseline hiện dùng Haar + đặc trưng DCT nhẹ trên CPU; cần đánh giá thực địa và có thể nâng cấp sang SFace/ArcFace trước khi triển khai quy mô lớn.

Khi chạy Docker với USB camera, thiết bị phải được map vào container trước khi giao diện có thể báo `Sẵn sàng`. RTSP/IP chỉ nên dùng trong mạng nội bộ. Nguồn video thử sẽ tự lặp khi chạy hết, phù hợp để kiểm tra luồng camera mà không cần webcam vật lý. Các camera demo mẫu được giữ riêng tại `config/cameras.demo.yaml` và không được backend tự động nạp.

## Dữ liệu và huấn luyện

1. Đăng ký/lấy `ROBOFLOW_API_KEY`, chấp nhận giấy phép dataset trong Roboflow Universe.
2. Tải dữ liệu: `python scripts/download_data.py`.
3. Trích frame camera trường: `python scripts/extract_frames.py --input data/raw/videos`.
4. Chuẩn hóa/chia tập: `python scripts/prepare_dataset.py`.
5. Kiểm tra: `python scripts/audit_dataset.py`.
6. Train GPU: `python scripts/train.py --epochs 30 --batch 16 --imgsz 640`.
7. Đánh giá: `python scripts/evaluate.py --weights runs/vapeguard/train/weights/best.pt`.
8. Chép model tốt nhất vào `models/vape_best.pt`.

Tiếp tục checkpoint: `python scripts/train.py --resume`. Detect nhanh: `python scripts/detect.py path/to/image-or-video`.

Checkpoint baseline cũ có 19.380 ảnh; 10.229 box vape và 659 box smoke. YOLO11s tại 640 px đạt precision 0,767; recall 0,596; mAP50 0,686; mAP50-95 0,516 trên lớp vape. Lớp smoke còn yếu (mAP50 0,084), vì vậy chỉ được dùng như tín hiệu hỗ trợ. Checkpoint này chưa có lớp `cigarette`; cấu hình dataset mới đã tách thành ba lớp `vape`, `smoke`, `cigarette` và phải train lại trước khi đánh giá thuốc lá truyền thống.

## Camera CCTV góc cao / tầm xa

Với camera hành lang (người cao ~150–250 px, điếu thuốc chỉ ~2×10 px), engine tự chuyển sang chế độ tầm xa:

- ROI quanh miệng–tay có kích thước theo người (`0,7 × chiều cao`, tối đa 320 px) rồi phóng lên đầu vào detector, nên người ở xa được nhìn ở cùng tỉ lệ với người ở gần. Người ở gần giữ nguyên ROI 320 px như trước.
- Khi ROI bị phóng ≥ 1,8×, confidence thô 0,30–0,70 được hiệu chỉnh về thang bằng chứng 0,56–0,95 (detector cho điểm thấp hơn hẳn ngoài miền huấn luyện). Bộ phân tích thời gian vẫn đòi nhiều lần phát hiện liên tiếp trước khi cảnh báo.
- Box lớn hơn `0,6 × độ rộng vai` bị loại (thường là cánh tay, cổ áo, mép cột). Mỗi vật thể chỉ được gán cho một người có miệng/cổ tay gần nhất, để người đứng sau không bị báo nhầm.

Kiểm thử `video test.mp4` (CCTV hành lang 848×480, 2 nữ sinh hút thuốc): trước khi chỉnh là 0 cảnh báo, sau khi chỉnh có 6 cảnh báo, tất cả đều đúng 2 nữ sinh, 0 báo nhầm. Kết quả lưu ở `runs/vapeguard/demo/video_test_*`. Detector vẫn dễ nhầm nút khăn quàng đỏ dưới cằm, nên nếu có dữ liệu CCTV trường thì nên gán nhãn và train bổ sung.

## Tối ưu máy phổ thông

- Ưu tiên model `yolo11n`/model custom nhỏ và `INFERENCE_IMGSZ=416`.
- Đặt `process_every_n=3–5` cho camera 25–30 FPS.
- Trên NVIDIA GPU, giữ `INFERENCE_HALF=true`; nếu card quá cũ không hỗ trợ FP16 ổn định thì chuyển về `false`.
- Giảm `STREAM_MAX_SIZE=960` và `JPEG_QUALITY=78` khi ưu tiên độ mượt của dashboard hơn độ nét luồng xem trước.
- Chỉ bật số camera mà CPU xử lý ổn định; theo dõi FPS trên dashboard.
- Luồng GPU giữa camera được khóa tuần tự để giới hạn VRAM; CPU dùng `CPU_THREADS` để tránh tranh chấp luồng.
- Nhận diện khuôn mặt chỉ chạy lúc phát sinh sự kiện, không chiếm tài nguyên ở mọi frame.
- Production dùng một Uvicorn worker vì mỗi worker sẽ nạp một bản model riêng.

## Lưu trữ, quyền riêng tư và an toàn

- `data/vapeguard.db`: sự kiện, trạng thái xác minh và hồ sơ học sinh.
- `data/snapshots/`: ảnh bằng chứng, tự xóa theo `RETENTION_DAYS`.
- `data/student_faces/`: ảnh đăng ký; chỉ xóa khi xóa hồ sơ.
- Sao lưu và phân quyền thư mục `data/`; không public dashboard ra Internet nếu chưa có reverse proxy, HTTPS và xác thực.
- Chỉ thu thập dữ liệu khi có căn cứ pháp lý, thông báo minh bạch, phân quyền truy cập và chính sách lưu giữ phù hợp. Dữ liệu khuôn mặt của học sinh là dữ liệu đặc biệt nhạy cảm.
- Không dùng điểm tương đồng khuôn mặt hoặc điểm hành vi làm căn cứ duy nhất cho quyết định ảnh hưởng học sinh.

## Kiểm thử

```bash
python -m pytest -q
npm --prefix frontend run build
docker compose config
```

### Bộ video demo hành vi

Dashboard đã có ba nguồn video thử tách biệt để kiểm tra đúng mục tiêu của dự án:

| Nguồn | Vai trò | Tệp |
| --- | --- | --- |
| `DEMO · Phát hiện hành vi vape` | Dương tính — thuốc lá điện tử | `data/demo/positive/pexels_vape_closeup_2340461.mp4` |
| `DEMO · Phát hiện hút thuốc lá` | Dương tính — thuốc lá truyền thống | `data/demo/positive/pexels_cigarette_face_8226144.mp4` |
| `ĐỐI CHỨNG · Lớp học bình thường` | Âm tính — kiểm tra báo nhầm trong lớp học Việt Nam | `data/demo/vietnamese_students/pexels_vietnamese_students_classroom_37777213.mp4` |

Vào **Camera**, chọn nguồn mong muốn rồi bấm **Bắt đầu**. Chỉ chạy một video demo trên máy CPU phổ thông để tránh tranh chấp tài nguyên. Nguồn video tự phát lặp khi chạy hết.

Lệnh kiểm thử đầy đủ, nguồn và giấy phép của mẫu dương tính được ghi tại [data/demo/positive/README.md](data/demo/positive/README.md). Mẫu lớp học âm tính được mô tả tại [data/demo/vietnamese_students/README.md](data/demo/vietnamese_students/README.md).

> Hai video hành vi là cảnh dàn dựng với người trưởng thành, không phải học sinh thật. Video lớp học chỉ là mẫu âm tính và không được dùng để đăng ký hoặc đối sánh khuôn mặt.

Trạng thái kiểm thử checkpoint hiện tại: cả hai mẫu dương tính đã chạy hết video nhưng chưa tạo được sự kiện (`max_device = 0`). Đây là lỗi bỏ sót đã xác định do checkpoint cũ chỉ có nhãn `vape`, `smoke` và pipeline dữ liệu trước đó bỏ nhãn `cigarette`. Không coi demo là đạt cho đến khi train lại detector ba lớp; xem số liệu đầy đủ trong [báo cáo bộ demo](data/demo/positive/README.md).

## Nguồn dữ liệu

- [Cigarette Vape Detection v14](https://universe.roboflow.com/takoyati/cigarette-vape-detection/dataset/14), CC BY 4.0.
- [Smoking_person v3](https://universe.roboflow.com/visionwork/smoking_person/dataset/3), CC BY 4.0.
- [Ultralytics multi-object tracking](https://docs.ultralytics.com/modes/track/), ByteTrack cho camera cố định.

## Nội dung repository

Nội dung chuẩn bị để tải lên gồm mã nguồn backend, dashboard, firmware ESP32, báo cáo Word/PDF, dữ liệu, ảnh, video, model, kết quả chạy và cấu hình camera. Thư viện cài đặt, bộ nhớ đệm, các tệp tải dở và cấu hình bí mật (`.env`, `secrets.h`) được bỏ qua.

Các tệp model, video, Word, PDF và cơ sở dữ liệu được lưu bằng Git LFS. Để tải đầy đủ:

```bash
git lfs install
git clone https://github.com/ZLabVN-2024/vapeguard-ai.git
cd vapeguard-ai
git lfs pull
```

Cấu hình ứng dụng: sao chép `.env.example` thành `.env`. Với ESP32, sao chép `Phat hien hut thuoc la dien tu vape/secrets.example.h` thành `secrets.h` trong cùng thư mục, rồi điền Wi-Fi/Firebase riêng của thiết bị. Hai tệp cấu hình bí mật chỉ được lưu cục bộ. Cấu hình camera nằm trong `config/cameras.yaml`.
