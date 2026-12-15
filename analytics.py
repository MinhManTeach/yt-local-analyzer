import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import List, Dict
import pandas as pd
import numpy as np

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "is", "are", "was", "were", "be", "been", "this", "that",
    "it", "as", "from", "how", "what", "why", "when", "who", "which", "you",
    "your", "we", "our", "they", "their", "my", "can", "will", "do", "does",
    "của", "và", "là", "có", "trong", "cho", "với", "để", "các", "những",
    "một", "người", "khi", "này", "đã", "được", "tại", "về", "như", "từ"
}


def build_analytics_dataframe(videos: List[Dict]) -> pd.DataFrame:
    if not videos:
        return pd.DataFrame()

    rows = []
    for v in videos:
        snaps = v.get("snapshots", [])
        if not snaps:
            continue

        latest = snaps[0]
        current_views = latest["view_count"]
        vph = 0.0
        vph_status = "Cần quét lần 2"

        if len(snaps) >= 2:
            prev = snaps[1]
            t_latest = datetime.fromisoformat(latest["scraped_at"])
            t_prev = datetime.fromisoformat(prev["scraped_at"])
            hours_diff = (t_latest - t_prev).total_seconds() / 3600.0

            if hours_diff >= 0.05:
                view_diff = max(0, current_views - prev["view_count"])
                vph = round(view_diff / hours_diff, 1)
                vph_status = f"{vph:,.1f}/giờ"
            else:
                vph_status = "Vừa mới quét"

        rows.append({
            "video_id": v["video_id"],
            "channel_id": v["channel_id"],
            "channel_name": v["channel_name"],
            "title": v["title"],
            "views": current_views,
            "vph": vph,
            "vph_display": vph_status,
            "duration_min": round(v["duration"] / 60, 1) if v.get("duration") else None,
            "url": v["url"],
            "thumbnail": v["thumbnail"],
            "last_scraped": latest["scraped_at"][:16].replace("T", " "),
            "has_ai_cache": bool(v.get("has_ai_cache", 0)),
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    channel_medians = df.groupby("channel_id")["views"].transform("median")
    df["channel_median"] = channel_medians
    df["outlier_score"] = np.where(
        df["channel_median"] > 0,
        (df["views"] / df["channel_median"]).round(2),
        0.0
    )

    return df.sort_values(by="outlier_score", ascending=False).reset_index(drop=True)


def build_vph_timeseries(snapshots: List[Dict]) -> pd.DataFrame:
    """Xây dựng bảng chuỗi thời gian Lượt xem & VPH từ danh sách snapshot của 1 video."""
    if not snapshots:
        return pd.DataFrame()

    rows = []
    prev_snap = None
    for snap in snapshots:
        t_curr = datetime.fromisoformat(snap["scraped_at"])
        views_curr = int(snap["view_count"])
        vph_val = 0.0

        if prev_snap is not None:
            t_prev = datetime.fromisoformat(prev_snap["scraped_at"])
            hours_diff = (t_curr - t_prev).total_seconds() / 3600.0
            if hours_diff >= 0.02:
                view_diff = max(0, views_curr - int(prev_snap["view_count"]))
                vph_val = round(view_diff / hours_diff, 1)
                prev_snap = snap
            else:
                # Bỏ qua các snapshot bấm quét trùng sát nhau dưới ~1 phút để không làm nhiễu biểu đồ
                continue
        else:
            prev_snap = snap

        rows.append({
            "Thời điểm (UTC)": snap["scraped_at"][:16].replace("T", " "),
            "Lượt xem": views_curr,
            "VPH (View/giờ)": vph_val,
        })

    return pd.DataFrame(rows)


def extract_top_keywords(df: pd.DataFrame, min_outlier: float = 1.5, top_n: int = 15) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()

    subset = df[df["outlier_score"] >= min_outlier]
    if subset.empty:
        subset = df

    words = []
    for title in subset["title"]:
        tokens = re.findall(r"\b[\wÀ-ỹ]{3,}\b", title.lower())
        words.extend([w for w in tokens if w not in STOPWORDS and not w.isdigit()])

    counts = Counter(words).most_common(top_n)
    return pd.DataFrame(counts, columns=["Từ khóa", "Số lần xuất hiện"])


def build_keyword_inspector_report(
    keyword: str,
    search_videos: List[Dict],
    autocomplete_suggestions: List[str],
) -> Dict:
    """
    Tính toán bộ chỉ số Keyword Inspector chuẩn phong cách vidIQ:
    - Demand Score (Tiềm năng lượt xem: 0-100)
    - Competition Score (Độ cạnh tranh: 0-100, càng thấp càng dễ lên top)
    - Overall Opportunity Score (Điểm cơ hội tổng hợp: 0-100)
    - Từ khóa gợi ý & cụm từ mở rộng có view cao
    - Top kênh đang thống trị từ khóa
    """
    kw_clean = keyword.strip()
    kw_lower = kw_clean.lower()

    if not search_videos:
        return {
            "keyword": kw_clean,
            "overall_score": 0,
            "demand_score": 0,
            "competition_score": 0,
            "verdict": "Không có dữ liệu",
            "verdict_level": "low",
            "stats": {
                "video_count": 0,
                "avg_views": 0,
                "median_views": 0,
                "max_views": 0,
                "verified_ratio": 0,
                "exact_title_ratio": 0,
                "avg_duration_min": 0,
            },
            "autocomplete": autocomplete_suggestions,
            "related_terms": [],
            "top_channels": [],
            "videos": [],
        }

    views_arr = np.array([v["views"] for v in search_videos], dtype=float)
    median_views = float(np.median(views_arr))
    avg_views = float(np.mean(views_arr))
    p75_views = float(np.percentile(views_arr, 75))
    max_views = float(np.max(views_arr))

    # 1. Demand Score (0 - 100): Log-scale dựa trên trung vị và phân vị 75% lượt xem trang đầu
    # ~1K views -> ~22, ~10K -> ~45, ~100K -> ~68, ~500K -> ~83, ~2M+ -> ~95+
    blended_views = max(1.0, 0.6 * median_views + 0.4 * p75_views)
    log_val = math.log10(blended_views)
    demand_raw = (log_val - 2.2) / (6.5 - 2.2) * 100.0
    viral_bonus = (float(np.mean(views_arr >= 250_000)) * 10.0)
    demand_score = int(round(min(98.0, max(5.0, demand_raw + viral_bonus))))

    # 2. Competition Score (0 - 100): Kênh tích xanh, mật độ khớp chính xác tiêu đề, tỷ lệ video triệu view
    total_vids = len(search_videos)
    verified_ratio = sum(1 for v in search_videos if v.get("channel_is_verified")) / total_vids
    exact_title_ratio = sum(1 for v in search_videos if kw_lower in v["title"].lower()) / total_vids
    mega_views_ratio = float(np.mean(views_arr >= 1_000_000))
    unique_channels = len({v["channel_name"] for v in search_videos})
    concentration_ratio = 1.0 - (unique_channels / total_vids)

    comp_raw = (
        verified_ratio * 34.0
        + exact_title_ratio * 30.0
        + mega_views_ratio * 24.0
        + concentration_ratio * 12.0
    )
    competition_score = int(round(min(96.0, max(8.0, comp_raw))))

    # 3. Overall Opportunity Score (0 - 100): Tiềm năng cao + Cạnh tranh vừa/thấp = Cơ hội vàng
    overall_score = int(round(0.55 * demand_score + 0.45 * (100 - competition_score)))
    overall_score = min(99, max(5, overall_score))

    if overall_score >= 70:
        verdict = "Rất Tiềm Năng (Cơ hội lớn)"
        verdict_level = "very_high"
    elif overall_score >= 56:
        verdict = "Khả Quan (Nên làm)"
        verdict_level = "high"
    elif overall_score >= 42:
        verdict = "Trung Bình (Cần khác biệt)"
        verdict_level = "medium"
    else:
        verdict = "Cạnh Tranh Cao (Khó lên top)"
        verdict_level = "low"

    durations = [v["duration_min"] for v in search_videos if v.get("duration_min")]
    avg_duration = round(float(np.mean(durations)), 1) if durations else 0.0

    # 4. Trích xuất cụm từ khóa mở rộng & từ khóa đồng xuất hiện trong tiêu đề Top kết quả
    kw_tokens = set(re.findall(r"\b[\wÀ-ỹ]{2,}\b", kw_lower))
    term_stats = defaultdict(lambda: {"count": 0, "views_sum": 0})

    for v in search_videos:
        tokens = [
            t for t in re.findall(r"\b[\wÀ-ỹ]{3,}\b", v["title"].lower())
            if t not in STOPWORDS and not t.isdigit()
        ]
        seen_in_title = set()
        # Bigrams (cụm 2 từ có nghĩa)
        for i in range(len(tokens) - 1):
            bg = f"{tokens[i]} {tokens[i + 1]}"
            if bg != kw_lower and bg not in seen_in_title:
                seen_in_title.add(bg)
                term_stats[bg]["count"] += 1
                term_stats[bg]["views_sum"] += v["views"]
        # Unigrams (từ đơn nổi bật ngoài từ gốc)
        for t in tokens:
            if t not in kw_tokens and t not in seen_in_title:
                seen_in_title.add(t)
                term_stats[t]["count"] += 1
                term_stats[t]["views_sum"] += v["views"]

    related_terms = []
    for term, st_obj in term_stats.items():
        if st_obj["count"] >= 2:
            related_terms.append({
                "term": term,
                "count": st_obj["count"],
                "avg_views": int(round(st_obj["views_sum"] / st_obj["count"])),
                "suggested_query": term if kw_lower in term else f"{kw_clean} {term}",
            })
    related_terms.sort(key=lambda x: (x["count"], x["avg_views"]), reverse=True)
    related_terms = related_terms[:14]

    # 5. Top kênh thống trị từ khóa này
    ch_map = defaultdict(lambda: {
        "channel_name": "",
        "channel_url": "",
        "is_verified": False,
        "video_count": 0,
        "total_views": 0,
    })
    for v in search_videos:
        cname = v["channel_name"]
        c_item = ch_map[cname]
        c_item["channel_name"] = cname
        c_item["channel_url"] = v.get("channel_url") or ""
        c_item["is_verified"] = c_item["is_verified"] or bool(v.get("channel_is_verified"))
        c_item["video_count"] += 1
        c_item["total_views"] += v["views"]

    top_channels = sorted(
        ch_map.values(),
        key=lambda c: (c["video_count"], c["total_views"]),
        reverse=True,
    )[:8]

    return {
        "keyword": kw_clean,
        "overall_score": overall_score,
        "demand_score": demand_score,
        "competition_score": competition_score,
        "verdict": verdict,
        "verdict_level": verdict_level,
        "stats": {
            "video_count": total_vids,
            "avg_views": int(round(avg_views)),
            "median_views": int(round(median_views)),
            "max_views": int(round(max_views)),
            "verified_ratio": int(round(verified_ratio * 100)),
            "exact_title_ratio": int(round(exact_title_ratio * 100)),
            "avg_duration_min": avg_duration,
        },
        "autocomplete": autocomplete_suggestions,
        "related_terms": related_terms,
        "top_channels": top_channels,
        "videos": search_videos,
    }


def build_video_seo_scorecard(meta: Dict) -> Dict:
    """
    Chấm điểm SEO Scorecard (0-100) chuẩn phong cách vidIQ Extension:
    - 5 Trụ cột SEO (Title, Hidden Tags, Tripled Keywords, Description & Chapters, Engagement)
    - Bóc tách Tripled Keywords (xuất hiện ở cả Title + 200 ký tự đầu Description + Tags)
    - Tính Like/View Ratio, View/Sub Ratio, Tốc độ View/ngày & VPH trung bình
    - Checklist 8 hạng mục đạt/chưa đạt
    """
    title = meta.get("title") or ""
    title_lower = title.lower()
    desc = meta.get("description") or ""
    desc_lower = desc.lower()
    desc_intro_lower = desc_lower[:250]
    tags: List[str] = meta.get("tags") or []
    chapters = meta.get("chapters") or []

    views = max(0, int(meta.get("views") or 0))
    likes = max(0, int(meta.get("likes") or 0))
    comments = max(0, int(meta.get("comments") or 0))
    subs = max(0, int(meta.get("subscribers") or 0))
    duration_sec = max(0, int(meta.get("duration") or 0))

    # Thời gian đăng & Tốc độ tăng trưởng trung bình
    now_ts = datetime.now(timezone.utc).timestamp()
    pub_ts = meta.get("timestamp")
    upload_date_str = meta.get("upload_date") or ""
    formatted_date = ""
    if pub_ts:
        age_hours = max(1.0, (now_ts - float(pub_ts)) / 3600.0)
        formatted_date = datetime.fromtimestamp(float(pub_ts), tz=timezone.utc).strftime("%Y-%m-%d")
    elif len(upload_date_str) == 8 and upload_date_str.isdigit():
        dt_pub = datetime.strptime(upload_date_str, "%Y%m%d").replace(tzinfo=timezone.utc)
        age_hours = max(1.0, (now_ts - dt_pub.timestamp()) / 3600.0)
        formatted_date = dt_pub.strftime("%Y-%m-%d")
    else:
        age_hours = 24.0

    age_days = round(age_hours / 24.0, 1)
    avg_vph = round(views / age_hours, 1)
    views_per_day = int(round(views / max(1.0, age_hours / 24.0)))

    # Khớp Tags trong Title & Description (Tripled Keywords kiểu vidIQ)
    tags_in_title = []
    tags_in_desc = []
    tripled_keywords = []

    for t in tags:
        tl = t.lower()
        in_t = tl in title_lower
        in_d = tl in desc_lower
        in_d_intro = tl in desc_intro_lower
        if in_t:
            tags_in_title.append(t)
        if in_d:
            tags_in_desc.append(t)
        if in_t and (in_d_intro or in_d):
            tripled_keywords.append(t)

    tags_char_len = sum(len(t) for t in tags) + max(0, len(tags) - 1) * 2
    hashtags = re.findall(r"#[\wÀ-ỹ]+", desc)
    links_in_desc = re.findall(r"https?://\S+", desc)

    # ─── Chấm điểm 5 Trụ cột (Mỗi trụ cột tối đa 20đ => Tổng 100đ) ───
    # 1. Title Score (0-20)
    t_len = len(title)
    title_score = 0
    if 38 <= t_len <= 72:
        title_score += 10
    elif 25 <= t_len <= 88:
        title_score += 6
    else:
        title_score += 3

    has_power_hook = bool(re.search(r"(\d+|\?|\!|\(|\)|\[|\])", title))
    if has_power_hook:
        title_score += 5
    if tags_in_title:
        title_score += 5

    # 2. Hidden Tags Score (0-20)
    tag_count = len(tags)
    long_tail_tags = [t for t in tags if len(t.split()) >= 2]
    if tags_char_len >= 320:
        tags_score = 14
    elif tags_char_len >= 180:
        tags_score = 10
    elif tag_count > 0:
        tags_score = 5
    else:
        tags_score = 0
    if len(long_tail_tags) >= 5:
        tags_score += 6
    elif len(long_tail_tags) >= 2:
        tags_score += 3
    tags_score = min(20, tags_score)

    # 3. Tripled Keywords Alignment Score (0-20)
    if len(tripled_keywords) >= 3:
        tripled_score = 20
    elif len(tripled_keywords) == 2:
        tripled_score = 15
    elif len(tripled_keywords) == 1:
        tripled_score = 10
    elif tags_in_title or tags_in_desc:
        tripled_score = 5
    else:
        tripled_score = 0

    # 4. Description & Chapters Score (0-20)
    desc_len = len(desc)
    desc_score = 0
    if desc_len >= 400:
        desc_score += 9
    elif desc_len >= 150:
        desc_score += 5
    elif desc_len > 0:
        desc_score += 2

    has_timestamps = bool(chapters) or bool(re.search(r"\b\d{1,2}:\d{2}\b", desc))
    if has_timestamps:
        desc_score += 7
    if links_in_desc or hashtags:
        desc_score += 4
    desc_score = min(20, desc_score)

    # 5. Engagement & Breakout Performance Score (0-20)
    like_rate = round((likes / views * 100.0), 2) if views > 0 else 0.0
    comment_rate = round((comments / views * 100.0), 3) if views > 0 else 0.0
    views_per_sub = round((views / subs), 2) if subs > 0 else 0.0

    eng_score = 0
    if like_rate >= 3.5:
        eng_score += 10
    elif like_rate >= 2.0:
        eng_score += 7
    elif like_rate > 0:
        eng_score += 4

    if views_per_sub >= 1.0:
        eng_score += 6
    elif views_per_sub >= 0.25:
        eng_score += 4
    elif views > 10_000:
        eng_score += 3

    if comment_rate >= 0.15:
        eng_score += 4
    elif comments > 0:
        eng_score += 2
    eng_score = min(20, eng_score)

    seo_score = int(title_score + tags_score + tripled_score + desc_score + eng_score)
    if seo_score >= 78:
        verdict = "Chuẩn SEO Xuất Sắc"
        verdict_level = "very_high"
    elif seo_score >= 58:
        verdict = "Tối ưu Khá Tốt"
        verdict_level = "high"
    elif seo_score >= 38:
        verdict = "Trung Bình (Còn Lỗ Hổng)"
        verdict_level = "medium"
    else:
        verdict = "SEO Yếu (Thiếu Tags/Mô Tả)"
        verdict_level = "low"

    checklist = [
        {
            "label": "Độ dài tiêu đề vừa đẹp, không bị cắt chữ (38–72 ký tự)",
            "passed": 38 <= t_len <= 72,
            "detail": f"Hiện tại: {t_len} ký tự",
        },
        {
            "label": "Tận dụng tốt ô thẻ từ khóa ẩn (≥ 250/500 ký tự)",
            "passed": tags_char_len >= 250,
            "detail": f"{tag_count} thẻ ({tags_char_len}/500 ký tự)",
        },
        {
            "label": "Có nhiều cụm từ khóa dài sát nhu cầu tìm kiếm (≥ 2 chữ)",
            "passed": len(long_tail_tags) >= 4,
            "detail": f"{len(long_tail_tags)} cụm từ khóa dài",
        },
        {
            "label": "Khớp từ khóa Tam Giác Vàng (Có ở cả Tiêu đề + Mô tả + Thẻ ẩn)",
            "passed": len(tripled_keywords) >= 2,
            "detail": f"{len(tripled_keywords)} từ khóa khớp đủ 3 nơi",
        },
        {
            "label": "Phần mô tả viết đầy đủ thông tin (≥ 300 ký tự)",
            "passed": desc_len >= 300,
            "detail": f"{desc_len:,} ký tự",
        },
        {
            "label": "Có mục lục thời gian chia đoạn video",
            "passed": has_timestamps,
            "detail": f"{len(chapters)} phân đoạn" if chapters else ("Có mốc thời gian" if has_timestamps else "Chưa chia phân đoạn"),
        },
        {
            "label": "Tỷ lệ Lượt thích / Lượt xem tích cực (≥ 2.5%)",
            "passed": like_rate >= 2.5,
            "detail": f"{like_rate}% ({likes:,} lượt thích)",
        },
        {
            "label": "Lượt xem vượt ra ngoài lượng người đăng ký kênh",
            "passed": views_per_sub >= 0.5,
            "detail": f"Gấp {views_per_sub} lần số người đăng ký" if subs > 0 else "Kênh ẩn số người đăng ký",
        },
    ]

    return {
        "video_id": meta["video_id"],
        "title": title,
        "url": meta["url"],
        "thumbnail": meta["thumbnail"],
        "channel_name": meta["channel_name"],
        "channel_id": meta["channel_id"],
        "channel_url": meta["channel_url"],
        "subscribers": subs,
        "published_date": formatted_date,
        "age_days": age_days,
        "duration_min": round(duration_sec / 60.0, 1) if duration_sec else 0.0,
        "categories": meta.get("categories") or [],
        "seo_score": seo_score,
        "verdict": verdict,
        "verdict_level": verdict_level,
        "pillars": {
            "title_score": title_score,
            "tags_score": tags_score,
            "tripled_score": tripled_score,
            "desc_score": desc_score,
            "engagement_score": eng_score,
        },
        "performance": {
            "views": views,
            "likes": likes,
            "comments": comments,
            "like_rate": like_rate,
            "comment_rate": comment_rate,
            "views_per_sub": views_per_sub,
            "views_per_day": views_per_day,
            "avg_vph": avg_vph,
        },
        "tags": tags,
        "tags_char_len": tags_char_len,
        "tripled_keywords": tripled_keywords,
        "tags_in_title": tags_in_title,
        "tags_in_desc": tags_in_desc,
        "hashtags": hashtags[:12],
        "chapters": chapters,
        "description": desc,
        "checklist": checklist,
    }


def build_channel_audit_report(df: pd.DataFrame) -> Dict:
    """
    Kiểm toán chuyên sâu hiệu suất kênh đối thủ (giống vidIQ Channel Audit):
    - Tỷ lệ video thắng lớn (Đột phá >= 1.5 lần) vs video hụt hơi (< 0.7 lần)
    - Khung thời lượng vàng nào dễ tạo video đột phá nhất
    - Công thức đặt tiêu đề (Câu hỏi, Con số, Ngoặc điểm nhấn, Kể chuyện) hiệu quả nhất
    - Top video kéo kênh đi lên vs Top video kém hiệu quả cần tránh
    - Bảng xếp hạng so sánh ngang các kênh đối thủ
    """
    if df.empty:
        return {
            "has_data": False,
            "summary": {},
            "duration_buckets": [],
            "title_patterns": [],
            "channel_leaderboard": [],
            "top_winners": [],
            "underperformers": [],
        }

    total_videos = int(len(df))
    winners_mask = df["outlier_score"] >= 1.5
    win_count = int(winners_mask.sum())
    win_rate = round((win_count / total_videos) * 100.0, 1)

    under_mask = df["outlier_score"] < 0.65
    under_count = int(under_mask.sum())

    # 1. Phân tích Khung Thời Lượng Vàng
    dur_defs = [
        ("Ngắn (< 5 phút)", lambda d: d is not None and d < 5.0),
        ("Vừa (5 – 12 phút)", lambda d: d is not None and 5.0 <= d < 12.0),
        ("Chuyên sâu (12 – 22 phút)", lambda d: d is not None and 12.0 <= d <= 22.0),
        ("Dài (> 22 phút)", lambda d: d is not None and d > 22.0),
    ]
    duration_buckets = []
    for label, cond in dur_defs:
        sub = df[df["duration_min"].apply(lambda x: bool(cond(x)) if pd.notna(x) else False)]
        if sub.empty:
            duration_buckets.append({
                "bucket": label,
                "video_count": 0,
                "avg_outlier": 0.0,
                "avg_views": 0,
                "win_rate": 0.0,
            })
        else:
            b_wins = int((sub["outlier_score"] >= 1.5).sum())
            duration_buckets.append({
                "bucket": label,
                "video_count": int(len(sub)),
                "avg_outlier": round(float(sub["outlier_score"].mean()), 2),
                "avg_views": int(round(float(sub["views"].mean()))),
                "win_rate": round((b_wins / len(sub)) * 100.0, 1),
            })

    valid_dur_buckets = [b for b in duration_buckets if b["video_count"] > 0]
    best_duration = (
        max(valid_dur_buckets, key=lambda b: (b["avg_outlier"], b["win_rate"]))["bucket"]
        if valid_dur_buckets
        else "Chưa rõ thời lượng"
    )

    # 2. Phân tích Công thức Đặt Tiêu đề
    pattern_defs = [
        ("Đặt Câu hỏi gây tò mò (?)", lambda t: "?" in t),
        ("Chứa Con số cụ thể (0-9)", lambda t: bool(re.search(r"\d+", t))),
        ("Có Ngoặc điểm nhấn () / []", lambda t: bool(re.search(r"[\(\)\[\]]", t))),
        ("Tiêu đề Kể chuyện thuần chữ", lambda t: not bool(re.search(r"(\?|\d+|[\(\)\[\]])", t))),
    ]
    title_patterns = []
    for label, matcher in pattern_defs:
        sub = df[df["title"].apply(lambda t: matcher(str(t)))]
        if sub.empty:
            continue
        p_wins = int((sub["outlier_score"] >= 1.5).sum())
        title_patterns.append({
            "pattern": label,
            "video_count": int(len(sub)),
            "avg_outlier": round(float(sub["outlier_score"].mean()), 2),
            "avg_views": int(round(float(sub["views"].mean()))),
            "win_rate": round((p_wins / len(sub)) * 100.0, 1),
        })

    best_pattern = (
        max(title_patterns, key=lambda p: (p["avg_outlier"], p["avg_views"]))["pattern"]
        if title_patterns
        else "Tiêu đề ngắn gọn"
    )

    # 3. Bảng xếp hạng so sánh ngang các kênh
    channel_leaderboard = []
    for cid, grp in df.groupby("channel_id"):
        c_total = int(len(grp))
        c_wins = int((grp["outlier_score"] >= 1.5).sum())
        durs = grp["duration_min"].dropna()
        channel_leaderboard.append({
            "channel_id": cid,
            "channel_name": str(grp["channel_name"].iloc[0]),
            "video_count": c_total,
            "median_views": int(round(float(grp["views"].median()))),
            "avg_views": int(round(float(grp["views"].mean()))),
            "max_outlier": round(float(grp["outlier_score"].max()), 2),
            "win_rate": round((c_wins / c_total) * 100.0, 1),
            "avg_duration_min": round(float(durs.mean()), 1) if not durs.empty else 0.0,
        })
    channel_leaderboard.sort(key=lambda x: (x["win_rate"], x["max_outlier"]), reverse=True)

    # 4. Top 5 Video Kéo Kênh Đi Lên vs Top 5 Video Hụt Hơi cần tránh
    clean_df = df.where(df.notna(), None)
    sorted_desc = clean_df.sort_values(by=["outlier_score", "views"], ascending=False)
    top_winners = sorted_desc.head(5).to_dict(orient="records")

    sorted_asc = clean_df.sort_values(by=["outlier_score", "views"], ascending=True)
    underperformers = sorted_asc.head(5).to_dict(orient="records")

    durs_all = df["duration_min"].dropna()
    avg_dur_all = round(float(durs_all.mean()), 1) if not durs_all.empty else 0.0

    return {
        "has_data": True,
        "summary": {
            "total_videos": total_videos,
            "win_count": win_count,
            "win_rate": win_rate,
            "under_count": under_count,
            "best_duration": best_duration,
            "best_pattern": best_pattern,
            "avg_duration_min": avg_dur_all,
            "avg_title_len": int(round(float(df["title"].str.len().mean()))),
        },
        "duration_buckets": duration_buckets,
        "title_patterns": title_patterns,
        "channel_leaderboard": channel_leaderboard,
        "top_winners": top_winners,
        "underperformers": underperformers,
    }
