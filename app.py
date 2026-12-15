import os
import time
import streamlit as st
import database as db
import scraper
import analytics
import ai_analyzer
import scheduler

st.set_page_config(page_title="Local YouTube Outlier & VPH Tracker", layout="wide")
db.init_db()


@st.cache_resource
def get_bg_scheduler() -> scheduler.BackgroundScheduler:
    return scheduler.BackgroundScheduler()


bg_scheduler = get_bg_scheduler()

st.title("Local YouTube Outlier & VPH Tracker")
st.caption("Theo dõi kênh đối thủ, tìm video đột biến (Outlier Score), đo VPH liên tục và phân tích Hook/Thumbnail bằng Gemini AI.")

with st.sidebar:
    st.header("1. Thêm kênh đối thủ")
    channel_input = st.text_input("Nhập Handle (@tenkenh) hoặc URL kênh", placeholder="VD: @Kurzgesagt hoặc @AstrumSpace")
    max_videos = st.slider("Số lượng video gần nhất cần quét", min_value=10, max_value=100, value=40, step=10)

    if st.button("Quét & Lưu kênh", type="primary", width="stretch"):
        if not channel_input.strip():
            st.warning("Vui lòng nhập URL hoặc @handle của kênh.")
        else:
            with st.spinner("Đang quét metadata bằng yt-dlp..."):
                try:
                    c_info, vids = scraper.fetch_channel_videos(channel_input, max_videos=max_videos)
                    db.upsert_channel(c_info["channel_id"], c_info["channel_name"], c_info["channel_url"])
                    db.save_scraped_videos(c_info["channel_id"], vids)
                    st.success(f"Đã lưu {len(vids)} video từ kênh **{c_info['channel_name']}**!")
                    time.sleep(0.5)
                    st.rerun()
                except Exception as e:
                    st.error(f"Lỗi khi quét kênh: {e}")

    st.divider()
    st.header("2. Cập nhật VPH & Auto-Scheduler")
    channels = db.get_all_channels()

    if channels:
        if st.button("Quét lại TẤT CẢ kênh ngay", width="stretch"):
            progress = st.progress(0)
            for idx, ch in enumerate(channels):
                try:
                    c_info, vids = scraper.fetch_channel_videos(ch["channel_url"], max_videos=max_videos)
                    db.save_scraped_videos(ch["channel_id"], vids)
                    time.sleep(2)
                except Exception as e:
                    st.warning(f"Bỏ qua {ch['channel_name']}: {e}")
                progress.progress((idx + 1) / len(channels))
            st.success("Đã cập nhật snapshot mới nhất!")
            st.rerun()

        with st.expander("Tự động quét ngầm (Auto-Scheduler)", expanded=True):
            sched_status = bg_scheduler.get_status()
            sched_interval = st.number_input(
                "Chu kỳ quét (phút)",
                min_value=15,
                max_value=720,
                value=int(sched_status["interval_minutes"]),
                step=15,
                help="Mặc định 60 phút/lần để vẽ biểu đồ VPH liên tục."
            )

            if sched_status["running"]:
                bg_scheduler.update_config(sched_interval, max_videos)
                if sched_status["is_scraping"]:
                    st.info("Trạng thái: **Đang quét ngầm các kênh...**")
                else:
                    next_txt = sched_status["next_run_utc"] or "Đang tính..."
                    st.success(f"Đang bật ({sched_interval}p/lần)\n\nLần tới: `{next_txt}`")
                if st.button("Tắt Auto-Scheduler", width="stretch"):
                    bg_scheduler.stop()
                    st.rerun()
            else:
                st.caption("Trạng thái: Đang tắt (hoặc bạn có thể chạy riêng `python scheduler.py`).")
                if st.button("Bật Auto-Scheduler", width="stretch"):
                    bg_scheduler.start(interval_minutes=sched_interval, max_videos=max_videos, run_immediately=False)
                    st.rerun()

            recent_runs = db.get_recent_scheduler_runs(limit=1)
            if recent_runs:
                last_run = recent_runs[0]
                t_disp = (last_run.get("finished_at") or last_run["started_at"])[:16].replace("T", " ")
                st.caption(
                    f"Lần chạy tự động gần nhất: `{t_disp} UTC` "
                    f"({last_run['channels_ok']}/{last_run['channels_total']} kênh, {last_run['status']})"
                )

        st.subheader("Danh sách kênh đang theo dõi")
        for ch in channels:
            col1, col2 = st.columns([4, 1])
            col1.write(f"**{ch['channel_name']}**")
            if col2.button("Xóa", key=f"del_{ch['channel_id']}"):
                db.delete_channel(ch["channel_id"])
                st.rerun()
    else:
        st.info("Chưa có kênh nào. Hãy thêm một kênh ở phía trên.")

    st.divider()
    st.header("3. Cấu hình Gemini AI")
    gemini_api_key = st.text_input(
        "Gemini API Key",
        value=os.environ.get("GEMINI_API_KEY", ""),
        type="password",
        help="Lấy key miễn phí tại Google AI Studio (aistudio.google.com)."
    )
    gemini_model = st.selectbox("Model Gemini", ["gemini-3.8-flash", "gemini-3.5-flash-lite"], index=0)

if not channels:
    st.info("Bắt đầu bằng cách nhập một kênh YouTube (ví dụ: `@Veritasium`, `@Kurzgesagt`) ở thanh bên trái.")
    st.stop()

filter_col1, filter_col2, filter_col3 = st.columns([2, 1, 1])
channel_options = {"ALL": "Tất cả các kênh"} | {c["channel_id"]: c["channel_name"] for c in channels}

selected_channel = filter_col1.selectbox(
    "Lọc theo kênh",
    options=list(channel_options.keys()),
    format_func=lambda x: channel_options[x]
)
min_outlier = filter_col2.number_input("Outlier Score tối thiểu (x lần)", min_value=0.0, max_value=50.0, value=1.0, step=0.5)
sort_by = filter_col3.selectbox("Sắp xếp theo", ["Outlier Score (Cao -> Thấp)", "Views Per Hour (VPH)", "Tổng lượt xem"])

raw_videos = db.get_videos_with_snapshots(selected_channel)
df = analytics.build_analytics_dataframe(raw_videos)

if df.empty:
    st.warning("Không có dữ liệu video phù hợp.")
    st.stop()

filtered_df = df[df["outlier_score"] >= min_outlier].copy()
if sort_by == "Views Per Hour (VPH)":
    filtered_df = filtered_df.sort_values(by="vph", ascending=False)
elif sort_by == "Tổng lượt xem":
    filtered_df = filtered_df.sort_values(by="views", ascending=False)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Tổng video đang theo dõi", f"{len(filtered_df):,}")
m2.metric("Outlier cao nhất", f"{filtered_df['outlier_score'].max():.2f}x" if not filtered_df.empty else "0x")
m3.metric("VPH cao nhất", f"{filtered_df['vph'].max():,.1f}/h" if not filtered_df.empty else "0")
m4.metric("Trung vị view (Median)", f"{int(filtered_df['channel_median'].median()):,}" if not filtered_df.empty else "0")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Bảng dữ liệu chi tiết",
    "Lưới Thumbnail Outlier",
    "Từ khóa tiêu đề nổi bật",
    "Phân tích Hook & Thumbnail (AI)",
    "Biểu đồ lịch sử VPH"
])

with tab1:
    display_cols = ["channel_name", "title", "outlier_score", "views", "vph_display", "duration_min", "last_scraped", "url"]
    st.dataframe(
        filtered_df[display_cols],
        column_config={
            "channel_name": "Kênh",
            "title": st.column_config.TextColumn("Tiêu đề video", width="large"),
            "outlier_score": st.column_config.NumberColumn("Outlier Score", format="%.2fx"),
            "views": st.column_config.NumberColumn("Lượt xem", format="%d"),
            "vph_display": "VPH (View/giờ)",
            "duration_min": st.column_config.NumberColumn("Phút", format="%.1f"),
            "last_scraped": "Cập nhật lúc (UTC)",
            "url": st.column_config.LinkColumn("Link", display_text="Mở video"),
        },
        width="stretch",
        hide_index=True,
    )

with tab2:
    top_cards = filtered_df.head(18)
    cols = st.columns(3)
    for idx, (_, row) in enumerate(top_cards.iterrows()):
        with cols[idx % 3]:
            st.image(row["thumbnail"], width="stretch")
            st.markdown(f"**{row['outlier_score']:.2f}x Outlier** | `{row['views']:,} views` | VPH: `{row['vph_display']}`")
            st.markdown(f"[{row['title']}]({row['url']})")
            st.caption(f"Kênh: {row['channel_name']}")
            st.divider()

with tab3:
    kw_df = analytics.extract_top_keywords(df, min_outlier=max(1.2, min_outlier))
    if not kw_df.empty:
        col_chart, col_table = st.columns([2, 1])
        with col_chart:
            st.bar_chart(kw_df.set_index("Từ khóa"))
        with col_table:
            st.dataframe(kw_df, width="stretch", hide_index=True)
    else:
        st.info("Chưa đủ dữ liệu từ khóa.")

with tab4:
    st.subheader("Bóc tách Hook, Tiêu đề & Chấm điểm Thumbnail (Có Cache SQLite)")

    if filtered_df.empty:
        st.info("Không có video nào khớp với bộ lọc hiện tại.")
    else:
        video_options = {
            row["video_id"]: (
                f"{'[Đã Cache AI] ' if row['has_ai_cache'] else ''}"
                f"[{row['outlier_score']:.2f}x] {row['title']} ({row['channel_name']})"
            )
            for _, row in filtered_df.head(50).iterrows()
        }

        selected_vid_id = st.selectbox(
            "Chọn video Outlier cần phân tích:",
            options=list(video_options.keys()),
            format_func=lambda vid: video_options[vid]
        )

        selected_row = filtered_df[filtered_df["video_id"] == selected_vid_id].iloc[0]
        cached_ai = db.get_ai_analysis(selected_vid_id)

        col_thumb, col_action = st.columns([1, 2])
        with col_thumb:
            st.image(selected_row["thumbnail"], width="stretch")
            st.caption(f"Views: {selected_row['views']:,} | Outlier: {selected_row['outlier_score']:.2f}x")

        with col_action:
            st.markdown(f"**Tiêu đề:** [{selected_row['title']}]({selected_row['url']})")
            lang_choice = st.multiselect(
                "Ngôn ngữ phụ đề ưu tiên",
                options=["vi", "en", "en-US", "en-GB"],
                default=["vi", "en"]
            )
            force_refresh = st.checkbox(
                "Bỏ qua Cache (gọi lại Gemini để phân tích mới)",
                value=False,
                help="Mặc định kết quả AI sẽ được lưu vào SQLite để xem lại tức thì không tốn lượt gọi API."
            )
            btn_col1, btn_col2 = st.columns(2)
            analyze_btn = btn_col1.button("Phân tích Hook & Tiêu đề", type="primary", width="stretch")
            thumb_btn = btn_col2.button("Chấm điểm Thumbnail (Vision)", width="stretch")

        if analyze_btn:
            if cached_ai and cached_ai.get("analysis_md") and not force_refresh:
                st.toast("Đã tải kết quả phân tích Hook từ SQLite Cache!")
            elif not gemini_api_key.strip():
                st.error("Vui lòng nhập Gemini API Key ở thanh bên trái (Sidebar) trước khi phân tích mới.")
            else:
                transcript_text = cached_ai.get("transcript") if (cached_ai and not force_refresh) else None
                if not transcript_text:
                    with st.spinner("Bước 1/2: Đang tải phụ đề từ YouTube..."):
                        try:
                            transcript_text = ai_analyzer.fetch_transcript(
                                selected_vid_id,
                                languages=tuple(lang_choice) if lang_choice else ("vi", "en")
                            )
                        except Exception as e:
                            st.error(f"Không lấy được phụ đề của video này. Chi tiết: {e}")
                            st.stop()

                with st.spinner(f"Bước 2/2: Đang gửi sang {gemini_model} để phân tích Hook & tạo tiêu đề..."):
                    try:
                        ai_result = ai_analyzer.analyze_hook_and_suggest_titles(
                            api_key=gemini_api_key.strip(),
                            title=selected_row["title"],
                            channel_name=selected_row["channel_name"],
                            outlier_score=float(selected_row["outlier_score"]),
                            transcript_text=transcript_text,
                            model_name=gemini_model,
                        )
                        db.save_hook_analysis(
                            video_id=selected_vid_id,
                            transcript=transcript_text,
                            analysis_md=ai_result,
                            model_name=gemini_model,
                        )
                        cached_ai = db.get_ai_analysis(selected_vid_id)
                        st.success("Đã phân tích xong và lưu vào SQLite Cache!")
                    except Exception as e:
                        st.error(f"Lỗi khi gọi Gemini API: {e}")

        if thumb_btn:
            if cached_ai and cached_ai.get("thumbnail_md") and not force_refresh:
                st.toast("Đã tải kết quả chấm điểm Thumbnail từ SQLite Cache!")
            elif not gemini_api_key.strip():
                st.error("Vui lòng nhập Gemini API Key ở Sidebar trước khi phân tích mới.")
            else:
                with st.spinner(f"Đang tải ảnh & chấm điểm Thumbnail bằng {gemini_model}..."):
                    try:
                        thumb_result = ai_analyzer.analyze_thumbnail_ctr(
                            api_key=gemini_api_key.strip(),
                            thumbnail_url=selected_row["thumbnail"],
                            title=selected_row["title"],
                            channel_name=selected_row["channel_name"],
                            outlier_score=float(selected_row["outlier_score"]),
                            model_name=gemini_model,
                        )
                        db.save_thumbnail_analysis(
                            video_id=selected_vid_id,
                            thumbnail_md=thumb_result,
                            model_name=gemini_model,
                        )
                        cached_ai = db.get_ai_analysis(selected_vid_id)
                        st.success("Đã chấm điểm Thumbnail và lưu vào SQLite Cache!")
                    except Exception as e:
                        st.error(f"Lỗi khi phân tích Thumbnail: {e}")

        if cached_ai:
            saved_time = cached_ai["created_at"][:16].replace("T", " ")
            saved_model = cached_ai.get("model_name") or "Gemini"
            st.caption(f"Dữ liệu lưu trong SQLite Cache | Cập nhật: `{saved_time} UTC` | Model: `{saved_model}`")

            if cached_ai.get("transcript"):
                with st.expander("Xem đoạn mở đầu Transcript đã lưu (2.500 ký tự đầu)"):
                    txt = cached_ai["transcript"]
                    st.write(txt[:2500] + ("..." if len(txt) > 2500 else ""))

            has_hook = bool(cached_ai.get("analysis_md"))
            has_thumb = bool(cached_ai.get("thumbnail_md"))

            if has_hook and has_thumb:
                res_col1, res_col2 = st.columns(2)
                with res_col1:
                    st.markdown("### Phân tích Hook & Gợi ý Tiêu đề")
                    st.markdown(cached_ai["analysis_md"])
                with res_col2:
                    st.markdown("### Đánh giá Thumbnail (Gemini Vision)")
                    st.markdown(cached_ai["thumbnail_md"])
            elif has_hook:
                st.markdown("---")
                st.markdown(cached_ai["analysis_md"])
            elif has_thumb:
                st.markdown("---")
                st.markdown(cached_ai["thumbnail_md"])

with tab5:
    st.subheader("Biểu đồ tăng trưởng Lượt xem & VPH theo thời gian")
    if filtered_df.empty:
        st.info("Không có video nào khớp với bộ lọc hiện tại.")
    else:
        vph_video_options = {
            row["video_id"]: f"[{row['vph_display']}] {row['title']} ({row['channel_name']})"
            for _, row in filtered_df.head(50).iterrows()
        }
        vph_vid_id = st.selectbox(
            "Chọn video để xem lịch sử VPH:",
            options=list(vph_video_options.keys()),
            format_func=lambda vid: vph_video_options[vid],
            key="vph_history_select"
        )
        snaps_history = db.get_video_snapshots(vph_vid_id, limit=100)
        ts_df = analytics.build_vph_timeseries(snaps_history)

        if len(ts_df) < 2:
            st.info(
                "Video này hiện mới có 1 mốc quét hợp lệ. Hãy bật **Auto-Scheduler** ở thanh bên trái "
                "(hoặc chạy `python scheduler.py`) để hệ thống tự động thu thập thêm các mốc thời gian tiếp theo!"
            )
            if not ts_df.empty:
                st.dataframe(ts_df, width="stretch", hide_index=True)
        else:
            c_vph, c_views = st.columns(2)
            with c_vph:
                st.markdown("**Tốc độ tăng trưởng VPH (View/giờ)**")
                st.line_chart(ts_df.set_index("Thời điểm (UTC)")[["VPH (View/giờ)"]])
            with c_views:
                st.markdown("**Tổng lượt xem tích lũy**")
                st.line_chart(ts_df.set_index("Thời điểm (UTC)")[["Lượt xem"]])

            with st.expander("Xem bảng chi tiết các mốc Snapshot"):
                st.dataframe(ts_df.iloc[::-1], width="stretch", hide_index=True)
