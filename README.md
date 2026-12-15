# Local YouTube Outlier & VPH Tracker (vidIQ Alternative)

Ứng dụng chạy trực tiếp trên máy cá nhân (Local App) để phân tích kênh YouTube đối thủ, tìm video đột biến (**Outlier Score**), theo dõi tốc độ tăng trưởng lượt xem theo giờ (**VPH**) liên tục và bóc tách **Hook / Tiêu đề / Thumbnail** bằng **Google Gemini AI** (`gemini-3.8-flash`).

---

## Tính năng chính
- **Outlier Score:** Tự động tính `view_count / channel_median_views` cho riêng từng kênh để phát hiện video đột phá bất kể quy mô kênh.
- **Views Per Hour (VPH) & Biểu đồ lịch sử:** So sánh các mốc snapshot trong SQLite (`ΔViews / ΔHours`) và vẽ biểu đồ đường tăng trưởng VPH / Lượt xem theo thời gian.
- **Auto-Scheduler chạy ngầm:** Tự động quét lại toàn bộ kênh theo chu kỳ (mặc định 60 phút/lần) ngay trên giao diện Web hoặc chạy độc lập qua CLI (`scheduler.py`).
- **Từ khóa tiêu đề nổi bật:** Thống kê top 15 từ khóa xuất hiện nhiều nhất trong nhóm video Outlier.
- **AI Hook, Gợi ý Tiêu đề & Chấm điểm Thumbnail (Gemini Vision):**
  - Tự động tải phụ đề (`youtube-transcript-api`), bóc tách cấu trúc mở đầu 30s đầu và gợi ý 5 tiêu đề CTR cao.
  - Tải ảnh Thumbnail gửi thẳng sang Gemini Vision chấm điểm bố cục, tương phản, chữ trên ảnh và đề xuất công thức thiết kế.
- **SQLite AI Cache:** Lưu toàn bộ kết quả phân tích AI vào SQLite (`yt_tracker.db` ở chế độ WAL) giúp xem lại tức thì không tốn thêm token/lượt gọi API.

---

## Hướng dẫn cài đặt & chạy nhanh (Windows PowerShell)

```powershell
git clone https://github.com/MinhManTeach/yt-local-analyzer.git
cd yt-local-analyzer
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
.\venv\Scripts\streamlit run app.py
```

Sau khi chạy, mở trình duyệt tại địa chỉ: `http://localhost:8501`

### (Tùy chọn) Chạy Auto-Scheduler độc lập bằng dòng lệnh
Ngoài nút **Bật Auto-Scheduler** ngay trên thanh Sidebar của giao diện web, bạn có thể chạy ngầm riêng bằng CLI:

```powershell
# Tự động quét lại tất cả kênh mỗi 60 phút
.\venv\Scripts\python scheduler.py --interval 60 --max-videos 40

# Hoặc chỉ quét 1 lần rồi thoát (dùng cho Windows Task Scheduler / Cron)
.\venv\Scripts\python scheduler.py --once
```

---

## Cấu trúc thư mục
```text
yt-local-analyzer/
├── requirements.txt   # Danh sách thư viện Python
├── database.py        # Quản lý SQLite (channels, videos, view_snapshots, ai_analyses, scheduler_runs)
├── scraper.py         # Quét nhanh metadata kênh bằng yt-dlp (chế độ extract_flat)
├── analytics.py       # Tính Outlier Score, VPH, chuỗi thời gian và trích xuất từ khóa
├── ai_analyzer.py     # Lấy Transcript & gọi Gemini 3.8 Flash phân tích Hook / Thumbnail Vision
├── scheduler.py       # Bộ lập lịch tự động quét VPH chạy ngầm (Thread + CLI)
└── app.py             # Giao diện điều khiển Streamlit (5 Tabs)
```
