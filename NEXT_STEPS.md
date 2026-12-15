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
6. **Kiểm Toán Chuyên Sâu Kênh Đối Thủ (`view-audit` — ĐÃ XONG):**
   - Chẩn đoán **Khung thời lượng vàng**, **Công thức đặt tiêu đề ăn khách**, **Tỷ lệ video thắng (`≥ 1.5 lần`)**, bảng so sánh ngang giữa các kênh và đối chiếu 5 video thành công nhất vs 5 video hụt hơi cần tránh.
7. **Xuất Báo Cáo Tệp Excel CSV & Markdown (`ĐÃ XONG`) + Việt hóa 100% giao diện 9 phân hệ.**

---

## 3. Gợi ý Mở rộng Nâng cao Tương lai (Tùy chọn khi muốn phát triển thành sản phẩm lớn)

Toàn bộ 5/5 tính năng cốt lõi của **vidIQ Web** đã hoàn thiện trọn vẹn trên nhánh `main`! Nếu sau này bạn muốn mở rộng thêm cho nhiều người cùng dùng:

1. **Quản lý Đa Hồ Sơ / Đa Ngách (Workspaces):** Tạo nhiều nhóm kênh theo từng chủ đề riêng (VD: *Ngách Vũ trụ*, *Ngách Lịch sử*, *Ngách Tài chính*) trên cùng một ứng dụng.
2. **So Sánh Kịch Bản Pacing & Giữ Chân Người Xem Toàn Video:** Vẽ biểu đồ mật độ thông tin & điểm cao trào xuyên suốt toàn bộ phụ đề video dài 20 phút của đối thủ.
3. **Đóng gói thành file chạy `.bat` / `.exe` 1 chạm:** Tạo file `chay_ung_dung.bat` tự động kích hoạt `venv` và mở trình duyệt `http://localhost:8000` cho người không rành kỹ thuật.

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
