# Handoff & Roadmap Tiếp Theo — vidIQ Local Studio (`yt-local-analyzer`)

Tài liệu này tổng hợp trạng thái hiện tại của dự án và các bước tiếp theo để bạn (hoặc AI Agent) mở lên làm tiếp ngay tại nhà.

---

## 1. Cách tải về & chạy ngay tại nhà (Windows PowerShell)

```powershell
git clone https://github.com/MinhManTeach/yt-local-analyzer.git
cd yt-local-analyzer
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
.\venv\Scripts\python server.py
```

Sau khi chạy xong, mở trình duyệt tại: **`http://localhost:8000`**
- Bấm nút **Cấu hình AI** góc trên bên phải để nhập **Gemini API Key** (lưu cục bộ trên `localStorage` của trình duyệt, không đẩy lên GitHub).
- Nếu đã có repo ở máy nhà từ trước, chỉ cần chạy `git pull origin main` và `.\venv\Scripts\pip install -r requirements.txt`.

---

## 2. Những tính năng ĐÃ HOÀN THÀNH (trên nhánh `main`)

1. **Outliers & Đối thủ (`view-outliers`):**
   - Quét kênh YouTube bằng `yt-dlp` (`extract_flat`), tính `Outlier Score = view_count / channel_median_views` riêng từng kênh.
   - Chuyển đổi chế độ **Lưới Thumbnail** / **Bảng dữ liệu**, lọc theo kênh, ngưỡng Outlier, tìm kiếm tức thì.
2. **Keyword Inspector (`view-keywords`):**
   - Quét Top 25 kết quả YouTube Search + YouTube Autocomplete.
   - Chấm điểm **Overall Opportunity (0–100)**, **Search Demand (0–100)**, **Competition (0–100)**, gợi ý cụm từ mở rộng và top kênh thống trị.
3. **Daily Ideas & Kịch bản SEO (`view-ideas`):**
   - Dùng `gemini-3.8-flash` tổng hợp từ Outlier đối thủ & từ khóa hot để tạo 8 ý tưởng mới kèm nhãn dự đoán (`Very High / High / Medium`).
   - Lưu kho 3 tab (`Ý tưởng mới` / `Đã lưu` / `Đã ẩn`) trong SQLite, triển khai **Kịch bản Hook 45s đầu + Dàn ý + 18 Tags Copy-1-chạm**.
4. **Soi Thẻ Từ Khóa & Điểm SEO (`view-spy`):**
   - Dán bất kỳ link video YouTube nào để bóc **Thẻ từ khóa ẩn (`XXX/500` ký tự)**, **Từ khóa Tam giác vàng khớp 3 nơi**, **Mục lục chia đoạn**, **Tỷ lệ Thích/Xem %**, **Xem/Người đăng ký**, **Tốc độ xem/giờ**.
   - Chấm điểm **SEO (0–100)** qua 5 trụ cột + Danh sách 8 hạng mục + **AI tối ưu lại bộ từ khóa** vượt mặt đối thủ.
5. **Ướm Thử Trang Chủ YouTube & So Sánh Ảnh Bìa A/B (`view-abtest` — ĐÃ XONG):**
   - Tải ảnh bìa nháp từ máy lên (hoặc dán link ảnh) đặt trực tiếp lên **Mô phỏng Trang chủ YouTube** (chuyển đổi **Nền tối / Nền sáng**, **Máy tính 3 cột / Điện thoại**, **Đổi vị trí ngẫu nhiên**) xen kẽ cạnh các video đột phá thật của đối thủ.
   - Chấm điểm đối kháng 2 ảnh bìa bằng **Gemini 3.8 Vision** (`POST /api/ab-test/evaluate`) chọn ảnh thắng cuộc & 3 điểm cần chỉnh sửa.
6. **Việt hóa 100% giao diện & Từ Khóa Xu Hướng (`view-niche-kw`), Phân Tích Mở Đầu & Ảnh Bìa (`view-ai`), Quản Lý Kênh & Quét Tự Động (`view-channels`).**

---

## 3. Backlog tính năng làm tiếp (Prompt giao việc cho Agent)

Khi mở dự án ở nhà, bạn chỉ cần copy một trong các lệnh dưới đây gửi cho Agent:

### Tính năng tiếp theo 1: Kiểm Toán Chuyên Sâu Kênh Đối Thủ (Channel Audit)
> **Prompt mẫu gửi Agent:**
> *"Hãy đọc `NEXT_STEPS.md` và thêm phân hệ **Kiểm Toán Kênh Đối Thủ** (100% tiếng Việt dễ hiểu) vào `yt-local-analyzer`:*
> *- Thống kê theo từng kênh đối thủ: Khung thời lượng vàng (Ngắn <8 phút, Vừa 8–15 phút, Dài >15 phút) nào có tỷ lệ video đột phá cao nhất.*
> *- Tỷ lệ video thắng/bại (tỷ lệ video đạt đột phá >= 1.5 lần), top 3 video kéo kênh đi lên, top 3 video hụt hơi và biểu đồ phân bổ hiệu suất."*

### Tính năng tiếp theo 2: Xuất Báo Cáo Lưu Trữ (Tải file Excel CSV / Markdown)
> **Prompt mẫu gửi Agent:**
> *"Thêm nút **Tải bảng dữ liệu (CSV / Markdown)** ở mục Video Đột Phá, Nghiên Cứu Từ Khóa và kho Ý tưởng Đã lưu để xuất ra Excel hoặc Google Trang tính."*

---

## 4. Bản đồ kiến trúc mã nguồn (Cho Agent đọc nhanh)

```text
yt-local-analyzer/
├── server.py          # FastAPI REST API + Static SPA host (Cổng 8000)
├── static/
│   ├── index.html     # Giao diện Web SaaS Dark Slate (Tailwind CDN + Chart.js + Marked + Lucide)
│   ├── styles.css     # CSS custom tokens, gauge transition, markdown styles
│   └── app.js         # State management, SPA routing, API calls & DOM rendering
├── database.py        # SQLite (WAL mode) - bảng: channels, videos, view_snapshots, ai_analyses, scheduler_runs, keyword_searches, daily_ideas, video_seo_audits
├── scraper.py         # yt-dlp (channel videos, ytsearch, deep video metadata, autocomplete)
├── analytics.py       # Outlier Score, VPH, Time-series, Keyword Inspector scoring, Video SEO Scorecard (0-100)
├── ai_analyzer.py     # Gemini 3.8 Flash (Hook, Vision Thumbnail, Daily Ideas, Script Blueprint, SEO Boost)
├── scheduler.py       # BackgroundScheduler thread + CLI (--interval, --once)
└── requirements.txt   # FastAPI, Uvicorn, yt-dlp, Pandas, NumPy, youtube-transcript-api, google-genai, Streamlit
```
