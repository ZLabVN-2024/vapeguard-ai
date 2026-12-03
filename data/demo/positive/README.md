# Bộ video kiểm thử dương tính góc rộng / tầm xa (Bối cảnh học đường & Thanh thiếu niên)

Thư mục này chứa 4 video kiểm thử dương tính góc rộng (`1280x720`, cự ly camera giám sát `3m–4.5m`) dùng để mô phỏng và xác minh khả năng phát hiện **hút thuốc lá điện tử (Vape/Pod)**, **hút thuốc lá điếu truyền thống (Cigarette)** và **khói/hơi thở ra (Smoke/Vapor)** trong môi trường học đường.

> **Lưu ý an toàn & đạo đức**: Không sử dụng hình ảnh học sinh thật vi phạm kỷ luật. Tất cả các video dưới đây là cảnh diễn xuất hợp pháp từ nguồn miễn phí bản quyền (Pexels License), được chuẩn hóa để kiểm thử luồng camera AI.

## Danh mục video dương tính tầm xa (`3m–4.5m`)

1. **`student_cigarette_wall_wide_7244634.mp4`** ([Pexels 7244634](https://www.pexels.com/video/young-adult-and-teen-smoking-cigarette-7244634/))
   - **Bối cảnh**: Góc máy trung-rộng (`~3.5m`) ghi hình hai học sinh mặc áo hoodie đứng cạnh nhau trước bức tường sau trường; học sinh bên phải đưa điếu thuốc lá trắng lên miệng hút (`ID 2`), học sinh bên trái đứng cạnh không hút (`ID 1`).
   - **Kết quả kiểm thử (`VisionEngine` Pose-Guided ROI trên GPU RTX 5050)**:
     - Tốc độ xử lý: **79.1 FPS** (`39.6 inference FPS`)
     - `max_score = 0.849` (học sinh hút thuốc `ID 2`), `0.196` (học sinh đứng cạnh `ID 1` — không báo nhầm)
     - `classes = {"cigarette": 122}`, `confirmed_events = 1`

2. **`student_cigarette_stairs_wide_7231659.mp4`** ([Pexels 7231659](https://www.pexels.com/video/female-smoking-while-going-the-stairs-7231659/))
   - **Bối cảnh**: Góc máy toàn thân tầm xa (`~4.5m`) từ chân cầu thang bộ nhìn lên học sinh mặc áo hoodie đen đang bước xuống cầu thang và đưa điếu thuốc lá lên miệng hút.
   - **Kết quả kiểm thử (`VisionEngine` Pose-Guided ROI trên GPU RTX 5050)**:
     - Tốc độ xử lý: **89.3 FPS** (`44.7 inference FPS`)
     - `max_score = 0.872`
     - `classes = {"cigarette": 83}`, `confirmed_events = 1`

3. **`student_vape_park_wide_2340470.mp4`** ([Pexels 2340470](https://www.pexels.com/video/2340470/))
   - **Bối cảnh**: Góc máy rộng (`~4.0m`) ngoài khuôn viên cây xanh sân trường; nam thanh niên vừa đi bộ vừa cầm thiết bị Vape/Pod đưa lên miệng hút và thở làn khói dày.
   - **Kết quả kiểm thử (`VisionEngine` Pose-Guided ROI trên GPU RTX 5050)**:
     - Tốc độ xử lý: **89.1 FPS** (`44.6 inference FPS`)
     - `max_score = 0.970`
     - `classes = {"vape": 37, "smoke": 110}`, `confirmed_events = 2`

4. **`student_vape_backpack_wide_2340431.mp4`** ([Pexels 2340431](https://www.pexels.com/video/2340431/))
   - **Bối cảnh**: Góc máy trung-rộng (`~3.0m`) hành lang ngoài trời; nam học sinh châu Á đeo ba lô đi học đứng tựa tường tòa nhà, đưa thiết bị Vape/Pod lên miệng hút và nhả khói.
   - **Kết quả kiểm thử (`VisionEngine` Pose-Guided ROI trên GPU RTX 5050)**:
     - Tốc độ xử lý: **83.3 FPS** (`41.6 inference FPS`)
     - `max_score = 0.944`
     - `classes = {"vape": 60, "smoke": 106}`, `confirmed_events = 1`

## Đối chứng âm tính (Không báo động giả)

- **`data/demo/vietnamese_students/pexels_vietnamese_students_classroom_37777213.mp4`** ([Pexels 37777213](https://www.pexels.com/video/vietnamese-students-engaged-in-classroom-activity-37777213/))
  - **Bối cảnh**: Học sinh Việt Nam mặc đồng phục học tập, thảo luận, chống cằm và cầm bút ghi bài trong lớp học.
  - **Kết quả kiểm thử (`VisionEngine` Pose-Guided ROI trên GPU RTX 5050)**:
    - Tốc độ xử lý: **26.2 FPS**
    - `classes = {}` (0 khung nhận diện nhầm), `max_score = 0.483`, `confirmed_events = 0` (0 báo động giả).
