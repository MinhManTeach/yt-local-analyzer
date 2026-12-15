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
  - Dán link bất kỳ video YouTube nào (hoặc bấm `Soi từ khóa` trên thẻ video) để bóc toàn bộ **Thẻ từ khóa ẩn (XXX/500 ký tự)**, **Tam giác vàng khớp 3 nơi**, **Mục lục chia đoạn**, **Tỷ lệ Thích/Xem**, **Xem/Người đăng ký** và **Tốc độ xem/giờ**.
  - Chấm điểm **SEO (0–100)** qua 5 trụ cột + **Danh sách 8 hạng mục kiểm tra** + nút **Sao chép thẻ đối thủ 1 chạm** + **AI tối ưu lại bộ từ khóa** vượt mặt video gốc.
- **Ướm Thử Trang Chủ YouTube & So Sánh Ảnh Bìa A/B:**
  - Tải ảnh bìa nháp từ máy lên (hoặc dán link ảnh) để đặt thử trực tiếp lên **Mô phỏng Trang chủ YouTube** (chuyển đổi **Nền tối / Nền sáng**, **Máy tính 3 cột / Điện thoại**, **Đổi vị trí ngẫu nhiên**) xen kẽ giữa các video đột phá thật của đối thủ.
  - **Chấm điểm đối kháng 2 ảnh bìa bằng AI (`Gemini 3.8 Vision`)**: Đấu giữa 2 thiết kế A vs B của bạn hoặc đấu trực tiếp với ảnh bìa triệu view của đối thủ để chọn ảnh thắng cuộc và chỉ rõ 3 điểm cần chỉnh sửa.
- **Kiểm Toán Chuyên Sâu Kênh Đối Thủ & Xuất Báo Cáo (Mới):**
  - Tìm ra **Khung thời lượng vàng** (`<5 phút`, `5–12 phút`, `12–22 phút`, `>22 phút`), **Công thức đặt tiêu đề ăn khách nhất** (Câu hỏi, Con số, Ngoặc điểm nhấn, Kể chuyện) và **Tỷ lệ video đột phá (`≥ 1.5 lần`)** của từng kênh.
  - Bảng xếp hạng so sánh ngang các kênh đối thủ + đối chiếu **5 Video kéo kênh lên mạnh nhất** với **5 Video hụt hơi nên tránh**.
  - Nút **Tải bảng Excel (`.csv` chuẩn tiếng Việt không lỗi font)** và **Tải tệp Ý tưởng & Kịch bản (`.md`)** 1 chạm.
- **Giao diện 100% Tiếng Việt trực quan:** Toàn bộ tên tính năng, chỉ số và hướng dẫn đều được Việt hóa tự nhiên, dễ hiểu cho mọi người sáng tạo nội dung sử dụng.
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
