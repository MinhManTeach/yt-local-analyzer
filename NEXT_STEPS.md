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
4. **Video Deep Spy & SEO Scorecard (`view-spy`):**
   - Dán bất kỳ link video YouTube nào để bóc **Tags ẩn (`XXX/500` ký tự)**, **Tam giác vàng Tripled Keywords**, **Chapters**, **Like/View %**, **View/Sub**, **VPH TB**.
   - Chấm điểm **SEO Scorecard (0–100)** qua 5 trụ cột + Checklist 8 hạng mục + **vidIQ AI Boost** viết lại Tiêu đề/Mô tả/Tags vượt mặt đối thủ.
5. **Từ khóa Ngách Outlier (`view-niche-kw`), AI Coach & Vision (`view-ai`), Auto-Scheduler & Biểu đồ VPH (`view-channels`):**
   - Phân tích Hook 30s đầu từ Transcript + chấm điểm Thumbnail bằng **Gemini Vision** (`types.Part.from_bytes`).
   - Tự động quét ngầm theo chu kỳ (`scheduler.py`) lưu vào SQLite chế độ WAL (`yt_tracker.db`) và vẽ biểu đồ VPH lịch sử bằng Chart.js.

---

## 3. Backlog tính năng làm tiếp tối nay (Prompt giao việc cho Agent)

Khi mở dự án ở nhà, bạn chỉ cần copy một trong các lệnh dưới đây gửi cho Agent:

### Tính năng A: Thumbnail Preview & A/B Test Studio (Ưu tiên số 1)
> **Prompt mẫu gửi Agent:**
> *"Hãy đọc `NEXT_STEPS.md` và thêm phân hệ **Thumbnail Preview & A/B Test Studio** vào ứng dụng `yt-local-analyzer` (FastAPI + Tailwind):*
> *1. Cho phép upload 1–2 ảnh Thumbnail nháp (hoặc dán URL) + nhập Tiêu đề nháp & tên kênh của tôi.*
> *2. Hiển thị bản xem trước **YouTube Home Feed Simulator** (có nút chuyển Dark Mode / Light Mode / Mobile Feed) đặt thumbnail của tôi xen kẽ ngẫu nhiên cạnh các video Outlier thật của đối thủ đang lưu trong SQLite để so sánh độ nổi bật.*
> *3. Thêm nút **Chấm điểm A/B bằng Gemini Vision (`gemini-3.8-flash`)**: gửi cả 2 ảnh Thumbnail nháp (hoặc ảnh của tôi vs ảnh Outlier đối thủ) lên Gemini Vision bằng `types.Part.from_bytes` để chọn ra phương án thắng cuộc, dự đoán tỷ lệ CTR và chỉ rõ điểm cần sửa trên ảnh."*

### Tính năng B: Channel Audit (Kiểm toán kênh đối thủ chuyên sâu)
> **Prompt mẫu gửi Agent:**
> *"Hãy thêm phân hệ **Channel Audit** vào `yt-local-analyzer`:*
> *- Thống kê theo từng kênh đối thủ: Khung thời lượng vàng (Short <8p, Medium 8–15p, Long >15p) nào có tỷ lệ Outlier cao nhất.*
> *- Tỷ lệ video thắng/bại (Win rate >= 1.5x Outlier), biểu đồ phân bổ lượt xem và tần suất đăng bài theo ngày trong tuần."*

### Tính năng C: Xuất báo cáo (Export CSV / Markdown)
> **Prompt mẫu gửi Agent:**
> *"Thêm nút **Export CSV / Markdown** ở bảng Outliers, Keyword Inspector và kho Daily Ideas Đã lưu để tải về lưu trữ hoặc đưa vào Notion/Google Sheets."*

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
