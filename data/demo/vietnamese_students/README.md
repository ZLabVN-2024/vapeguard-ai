# Video kiểm thử lớp học Việt Nam

Tệp `pexels_vietnamese_students_classroom_37777213.mp4` là cảnh lớp học có học sinh mặc đồng phục, do **Kushie In Vietnam** đăng trên Pexels.

- Trang nguồn: <https://www.pexels.com/video/studious-classroom-scene-with-diverse-students-37777213/>
- Giấy phép: <https://www.pexels.com/license/>
- Bản tải về: video dọc 1440 × 1920, khoảng 9 giây, 29,59 FPS.
- Vai trò kiểm thử: mẫu âm tính — sinh hoạt lớp học bình thường không nên bị nhận nhầm thành hành vi sử dụng vape.

Video chỉ dùng để kiểm thử pipeline hành vi. Không dùng khuôn mặt xuất hiện trong video để đăng ký, đối sánh hoặc đánh giá độ chính xác nhận diện danh tính.

Chạy kiểm thử bằng Docker:

```bash
mkdir -p data/demo/results
docker compose run --rm vapeguard python scripts/process_video.py \
  data/demo/vietnamese_students/pexels_vietnamese_students_classroom_37777213.mp4 \
  --output data/demo/results/vietnamese_students_annotated.mp4 \
  --report data/demo/results/vietnamese_students_report.json \
  --threshold 0.60
```

Kết quả mong đợi: báo cáo hoàn tất, video đầu ra đọc được và không có cảnh báo vape sai. Nếu có cảnh báo, lưu lại timestamp/frame để bổ sung vào tập hard-negative.
