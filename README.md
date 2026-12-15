# vidIQ Local Studio — YouTube Outlier, VPH & Keyword Inspector

Ứng dụng Web SaaS chạy trực tiếp trên máy cá nhân (**FastAPI + Tailwind CSS + Chart.js + SQLite + Gemini 3.8 Flash**) mô phỏng trọn bộ công cụ phân tích YouTube của **vidIQ** hoàn toàn miễn phí, không giới hạn lượt quét.

---

## Tính năng chính
- **Outliers & Đối thủ (vidIQ Outliers Grid / Table):** Tự động tính `view_count / channel_median_views` cho riêng từng kênh để phát hiện video đột phá bất kể quy mô kênh, hỗ trợ lọc nhanh, tìm kiếm tức thì và chuyển đổi Lưới Thumbnail / Bảng chi tiết.
- **Keyword Inspector (Chấm điểm Từ khóa 0–100):**
  - Quét trực tiếp trang đầu YouTube Search (`yt-dlp`) kết hợp gợi ý thực tế từ **YouTube Autocomplete**.
  - Tính điểm **Tiềm năng Lượt xem (Search Demand 0–100)**, **Độ cạnh tranh (Competition 0–100)** và **Điểm Cơ Hội Tổng Hợp (Overall Score 0–100)** kèm đồng hồ đo trực quan.
  - Bóc tách các **Cụm từ mở rộng kéo View cao**, danh sách **Kênh đang thống trị từ khóa** (theo dõi 1 chạm) và phân tích AI trực tiếp trên bất kỳ video tìm kiếm nào.
- **Daily Ideas & AI Kịch bản / SEO (Giống vidIQ Daily Ideas):**
  - Tự động tổng hợp các video Outlier mạnh nhất của đối thủ + từ khóa đang lên để đề xuất danh sách ý tưởng mới kèm nhãn dự đoán lượt xem (**Very High / High / Medium**).
  - Quản lý kho ý tưởng theo 3 tab **Ý tưởng mới / Đã lưu / Đã ẩn** lưu trực tiếp trong SQLite.
  - Bấm 1 chạm **Viết Kịch bản & SEO** để triển khai lời thoại Hook 45s đầu từng câu chữ, dàn ý giữ chân người xem (Retention Outline), mô tả chuẩn SEO và bộ **18 Tags copy-1-chạm**.
- **Video Deep Spy & SEO Scorecard (0–100 — Giống vidIQ Extension):**
  - Dán link bất kỳ video YouTube nào (hoặc bấm `Soi SEO` trên thẻ video) để bóc toàn bộ **Tags ẩn (XXX/500 ký tự)**, **Tam giác vàng Tripled Keywords**, **Chapters**, **Like/View Ratio**, **View/Sub Ratio** và **VPH trung bình**.
  - Chấm điểm **SEO Scorecard (0–100)** qua 5 trụ cột + **Checklist kiểm toán 8 hạng mục** + nút **Copy toàn bộ Tags đối thủ 1 chạm** + **vidIQ AI Boost** tối ưu lại bộ SEO vượt mặt video gốc.
- **Views Per Hour (VPH) & Auto-Scheduler chạy ngầm:** Tự động quét lại toàn bộ kênh theo chu kỳ (mặc định 60 phút/lần) để vẽ biểu đồ đường **VPH & Tổng lượt xem** theo thời gian thực.
- **Từ khóa Ngách Nổi bật:** Thống kê & vẽ biểu đồ Top 15 từ khóa lặp lại nhiều nhất trong nhóm video Outlier của đối thủ, bấm 1 chạm chuyển sang Keyword Inspector.
- **AI Content Coach & Gemini Vision Thumbnail (`gemini-3.8-flash`):**
  - Tải phụ đề (`youtube-transcript-api`), bóc tách cấu trúc Hook 30s đầu và đề xuất 5 tiêu đề CTR cao.
  - Tải ảnh Thumbnail gửi sang **Gemini Vision** chấm điểm bố cục, tương phản, chữ trên ảnh và công thức tái tạo.
  - **SQLite Cache (chế độ WAL):** Lưu toàn bộ kết quả AI & lịch sử nghiên cứu từ khóa vào `yt_tracker.db`, xem lại tức thì không tốn thêm token.

---

## Hướng dẫn cài đặt & chạy nhanh (Windows PowerShell)

```powershell
git clone https://github.com/MinhManTeach/yt-local-analyzer.git
cd yt-local-analyzer
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
.\venv\Scripts\python server.py
```

Sau khi chạy, mở trình duyệt tại địa chỉ: **`http://localhost:8000`**

*(Tùy chọn: Bản giao diện Streamlit cũ vẫn được giữ lại tại `app.py` nếu muốn chạy bằng `.\venv\Scripts\streamlit run app.py`)*

---

## Cấu trúc thư mục
```text
yt-local-analyzer/
├── server.py          # FastAPI REST Backend & Static Web Server (Cổng 8000)
├── static/
│   ├── index.html     # Giao diện Web SaaS đa phân hệ kiểu vidIQ Studio
│   ├── styles.css     # Hệ thống màu sắc Dark Slate, Badge & Markdown Typography
│   └── app.js         # Logic điều hướng SPA, Chart.js, SVG Gauge & gọi REST API
├── database.py        # Quản lý SQLite WAL (channels, videos, view_snapshots, ai_analyses, keyword_searches)
├── scraper.py         # Quét nhanh kênh, YouTube Search & YouTube Autocomplete bằng yt-dlp
├── analytics.py       # Tính Outlier Score, VPH, Chuỗi thời gian & Chấm điểm Keyword Inspector
├── ai_analyzer.py     # Lấy Transcript & gọi Gemini 3.8 Flash phân tích Hook / Thumbnail Vision
├── scheduler.py       # Bộ lập lịch tự động quét VPH chạy ngầm (Thread + CLI)
├── app.py             # Giao diện Streamlit dự phòng
└── requirements.txt   # Danh sách thư viện Python
```
