import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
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


def build_analytics_dataframe(videos: List[Dict], format_type: str = "ALL") -> pd.DataFrame:
    if not videos:
        return pd.DataFrame()

    fmt = (format_type or "ALL").strip().lower()
    rows = []
    for v in videos:
        snaps = v.get("snapshots", [])
        if not snaps:
            continue

        raw_dur = v.get("duration")
        dur_sec = int(raw_dur) if raw_dur is not None and int(raw_dur) > 0 else None
        is_short = bool(dur_sec is not None and dur_sec <= 60)

        if fmt == "shorts" and not is_short:
            continue
        if fmt == "long" and is_short:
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
            "duration_sec": dur_sec,
            "duration_min": round(dur_sec / 60, 1) if dur_sec else None,
            "is_short": is_short,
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


# ─── Tìm Từ Khóa Đang Xu Hướng Tăng ──────────────────────────────────────────

def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, val))


def _views_per_day(video: Dict, now_ts: float, min_age_days: float = 0.5) -> float:
    ts = video.get("timestamp")
    if not ts:
        return 0.0
    age_days = max(min_age_days, (now_ts - float(ts)) / 86400.0)
    return float(video.get("views") or 0) / age_days


def score_keyword_trend(
    keyword: str,
    recent_videos: List[Dict],
    relevance_videos: List[Dict],
    previous_point: Dict = None,
) -> Dict:
    """
    Chấm điểm "đang lên" cho 1 từ khóa (0-100) từ 2 lần quét YouTube Search:
    - recent_videos: video đăng trong 30 ngày (bộ lọc "Tháng này")
    - relevance_videos: kết quả mặc định (liên quan nhất)
    Tín hiệu:
      1. Tốc độ view/ngày của video mới (trung vị)  → khán giả đang xem chủ đề này nhiều
      2. Đà tăng = view/ngày video mới ÷ view/ngày video cũ trên trang đầu → nhu cầu đang tăng so với trước
      3. Tỷ lệ video mới chen lên trang đầu → YouTube đang ưu tiên nội dung mới
      4. (Nếu đã quét trước đó) % thay đổi tốc độ view/ngày so với lần quét trước
    """
    now_ts = datetime.now(timezone.utc).timestamp()
    kw = keyword.strip()

    recent_vpd = [_views_per_day(v, now_ts) for v in recent_videos if v.get("timestamp")]
    old_vpd = [
        _views_per_day(v, now_ts, min_age_days=1.0)
        for v in relevance_videos
        if v.get("timestamp") and (now_ts - float(v["timestamp"])) > 30 * 86400
    ]
    dated_rel = [v for v in relevance_videos if v.get("timestamp")]
    fresh_in_top = sum(1 for v in dated_rel if (now_ts - float(v["timestamp"])) <= 30 * 86400)
    fresh_share = (fresh_in_top / len(dated_rel)) if dated_rel else 0.0

    median_recent_vpd = float(np.median(recent_vpd)) if recent_vpd else 0.0
    median_old_vpd = float(np.median(old_vpd)) if old_vpd else 0.0
    if median_old_vpd > 0:
        momentum = median_recent_vpd / median_old_vpd
    else:
        momentum = 4.0 if median_recent_vpd > 0 else 0.0  # Trang đầu toàn video mới = chủ đề mới nổi

    # Điểm thành phần (0-100)
    # ~10 view/ngày → 0đ, ~300 → 42đ, ~3K → 71đ, ~30K+ → 100đ
    vpd_score = _clamp((math.log10(median_recent_vpd + 1) - 1.0) / 3.5 * 100.0)
    # Đà tăng x1 → 40đ, x2 → 60đ, x4 → 80đ, x8+ → 100đ
    momentum_score = _clamp(40.0 + 20.0 * math.log2(momentum)) if momentum > 0 else 0.0
    fresh_score = fresh_share * 100.0
    # Nguồn cung: quá ít video mới = chưa ai làm (cơ hội) nhưng cũng có thể là chủ đề chết → chỉ phạt khi gần như không có
    supply_penalty = 15.0 if len(recent_videos) <= 1 else 0.0

    growth_pct = None
    growth_bonus = 0.0
    if previous_point and previous_point.get("median_recent_vpd", 0) > 0:
        growth_pct = (median_recent_vpd - previous_point["median_recent_vpd"]) / previous_point["median_recent_vpd"] * 100.0
        growth_bonus = _clamp(growth_pct / 10.0, -10.0, 10.0)

    trend_score = 0.45 * vpd_score + 0.35 * momentum_score + 0.20 * fresh_score - supply_penalty + growth_bonus
    trend_score = int(round(_clamp(trend_score, 1, 99)))

    if trend_score >= 70:
        level, label = "explosive", "Bùng nổ"
    elif trend_score >= 55:
        level, label = "rising", "Đang tăng"
    elif trend_score >= 40:
        level, label = "stable", "Ổn định"
    else:
        level, label = "cooling", "Hạ nhiệt"

    hot_videos = sorted(
        ({**v, "views_per_day": int(round(_views_per_day(v, now_ts)))} for v in recent_videos if v.get("timestamp")),
        key=lambda x: x["views_per_day"],
        reverse=True,
    )[:3]
    for hv in hot_videos:
        hv["age_days"] = max(0, int((now_ts - float(hv["timestamp"])) // 86400))

    return {
        "keyword": kw,
        "trend_score": trend_score,
        "trend_level": level,
        "trend_label": label,
        "median_recent_vpd": int(round(median_recent_vpd)),
        "median_old_vpd": int(round(median_old_vpd)),
        "momentum": round(momentum, 2),
        "fresh_share": int(round(fresh_share * 100)),
        "recent_video_count": len(recent_videos),
        "growth_pct": round(growth_pct, 1) if growth_pct is not None else None,
        "previous_scanned_at": previous_point.get("scanned_at") if previous_point else None,
        "components": {
            "velocity": int(round(vpd_score)),
            "momentum": int(round(momentum_score)),
            "freshness": int(round(fresh_score)),
        },
        "hot_videos": hot_videos,
    }


EMERGING_FILLER_BIGRAMS = {
    "thật sự", "thực sự", "toàn bộ", "vì sao", "tại sao", "như thế", "thế nào",
    "đến mức", "mức nào", "là gì", "bạn có", "có thể", "không thể", "full hd", "official video",
}


def extract_emerging_terms(seed: str, recent_videos: List[Dict], exclude: List[str], top_n: int = 10) -> List[Dict]:
    """Cụm 2 từ lặp lại nhiều trong tiêu đề video MỚI (30 ngày) của chủ đề gốc — chủ đề con đang nổi."""
    seed_tokens = set(re.findall(r"\b[\wÀ-ỹ]{2,}\b", seed.lower()))
    excluded = {e.strip().lower() for e in exclude}
    now_ts = datetime.now(timezone.utc).timestamp()
    stats = defaultdict(lambda: {"count": 0, "vpd_sum": 0.0, "channels": set()})

    for v in recent_videos:
        tokens = [
            t for t in re.findall(r"\b[\wÀ-ỹ]{2,}\b", v["title"].lower())
            if t not in STOPWORDS and not t.isdigit()
        ]
        seen = set()
        for i in range(len(tokens) - 1):
            if tokens[i] in seed_tokens or tokens[i + 1] in seed_tokens:
                continue
            bg = f"{tokens[i]} {tokens[i + 1]}"
            if bg in seen or bg in excluded or bg in EMERGING_FILLER_BIGRAMS:
                continue
            seen.add(bg)
            stats[bg]["count"] += 1
            stats[bg]["vpd_sum"] += _views_per_day(v, now_ts)
            stats[bg]["channels"].add(v.get("channel_name") or "")

    terms = [
        {"term": t, "count": s["count"], "avg_views_per_day": int(round(s["vpd_sum"] / s["count"]))}
        for t, s in stats.items() if s["count"] >= 2 and len(s["channels"]) >= 2
    ]
    terms.sort(key=lambda x: (x["count"], x["avg_views_per_day"]), reverse=True)
    return terms[:top_n]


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


def classify_my_videos(my_raw_videos: List[Dict]) -> Dict:
    """
    Phân loại video của kênh theo TUỔI ĐĂNG + HIỆU SUẤT so với mức trung vị cùng định dạng (Shorts / Video dài):
    - new      : đăng < 7 ngày  -> chưa đủ dữ liệu, KHÔNG kết luận hụt hơi
    - watching : 7-27 ngày     -> đang theo dõi, còn cơ hội lên view
    - winner   : view >= 1.5x trung vị (đã qua 7 ngày)
    - flop     : đăng >= 28 ngày mà view < 0.65x trung vị -> hụt hơi thật sự
    - normal   : đăng >= 28 ngày, hiệu suất bình thường
    """
    NEW_DAYS = 7
    MATURE_DAYS = 28
    today = datetime.now(timezone.utc).date()

    items: List[Dict] = []
    for v in my_raw_videos:
        raw_date = str(v.get("upload_date") or "")
        age_days = None
        if len(raw_date) == 8 and raw_date.isdigit():
            try:
                d = datetime.strptime(raw_date, "%Y%m%d").date()
                age_days = max(0, (today - d).days)
            except ValueError:
                age_days = None
        dur = v.get("duration")
        fmt = "short" if (dur is not None and dur <= 61) else "long"
        items.append({
            "video_id": v.get("video_id"),
            "title": v.get("title") or "",
            "url": v.get("url"),
            "thumbnail": v.get("thumbnail"),
            "views": int(v.get("view_count") or 0),
            "likes": int(v.get("like_count") or 0),
            "comments": int(v.get("comment_count") or 0),
            "upload_date": raw_date,
            "age_days": age_days,
            "duration_min": round(dur / 60, 1) if dur else None,
            "format": fmt,
        })

    def _median(vals: List[int]) -> float:
        return float(np.median(vals)) if vals else 0.0

    overall_mature = [i["views"] for i in items if i["age_days"] is not None and i["age_days"] >= MATURE_DAYS]
    overall_all = [i["views"] for i in items]
    baselines: Dict[str, float] = {}
    for fmt in ("short", "long"):
        mature = [i["views"] for i in items if i["format"] == fmt and i["age_days"] is not None and i["age_days"] >= MATURE_DAYS]
        same_fmt = [i["views"] for i in items if i["format"] == fmt]
        if len(mature) >= 3:
            baselines[fmt] = _median(mature)
        elif len(same_fmt) >= 3:
            baselines[fmt] = _median(same_fmt)
        elif overall_mature:
            baselines[fmt] = _median(overall_mature)
        else:
            baselines[fmt] = _median(overall_all)

    labels = {
        "new": "Vừa đăng",
        "watching": "Đang theo dõi",
        "winner": "Đột phá",
        "flop": "Hụt hơi thật sự",
        "normal": "Bình thường",
    }
    for it in items:
        base = baselines.get(it["format"], 0.0)
        ratio = round(it["views"] / base, 2) if base > 0 else 0.0
        age = it["age_days"]
        it["baseline_views"] = int(round(base))
        it["ratio"] = ratio
        fmt_name = "Shorts" if it["format"] == "short" else "video dài"

        if age is None:
            status, reason = "watching", "Không rõ ngày đăng, đang theo dõi."
        elif age < NEW_DAYS:
            status = "new"
            reason = f"Mới đăng {age} ngày, chưa đủ thời gian để YouTube thử nghiệm đề xuất. Chưa nên kết luận."
        elif ratio >= 1.5:
            status = "winner"
            reason = f"{ratio}x so với trung vị {fmt_name} của kênh ({age} ngày tuổi)."
        elif age < MATURE_DAYS:
            status = "watching"
            reason = f"Đăng {age} ngày, đang ở {ratio}x trung vị {fmt_name}. Theo dõi thêm tới ngày {MATURE_DAYS}."
        elif ratio < 0.65:
            status = "flop"
            reason = f"Đăng {age} ngày nhưng chỉ đạt {ratio}x trung vị {fmt_name} ({it['views']:,} so với ~{int(round(base)):,}). Đã đủ lâu để kết luận."
        else:
            status = "normal"
            reason = f"Đăng {age} ngày, hiệu suất {ratio}x trung vị {fmt_name}."
        it["status"] = status
        it["status_label"] = labels[status]
        it["status_reason"] = reason

    items.sort(key=lambda x: x["upload_date"] or "", reverse=True)
    counts = {k: sum(1 for i in items if i["status"] == k) for k in labels}
    return {"items": items, "counts": counts, "thresholds": {"new_days": NEW_DAYS, "mature_days": MATURE_DAYS}}


def score_video_seo_basic(video: Dict) -> Dict:
    """Chấm điểm SEO nhanh (0-100) cho 1 video của chính kênh từ dữ liệu đã đồng bộ (không cần scrape)."""
    title = str(video.get("title") or "")
    desc = str(video.get("description") or "")
    tags = video.get("tags")
    if tags is None:
        try:
            tags = json.loads(video.get("tags_json") or "[]")
        except Exception:
            tags = []
    tags = [str(t).strip() for t in (tags or []) if str(t).strip()]

    score = 0
    issues: List[str] = []

    tl = len(title)
    if 30 <= tl <= 70:
        score += 20
    elif 20 <= tl < 30 or 70 < tl <= 80:
        score += 10
        issues.append(f"Tiêu đề {tl} ký tự, lý tưởng là 30–70.")
    else:
        issues.append(f"Tiêu đề {tl} ký tự, quá {'ngắn' if tl < 20 else 'dài'} (lý tưởng 30–70).")

    n_tags = len(tags)
    if n_tags >= 8:
        score += 25
    elif n_tags >= 4:
        score += 15
        issues.append(f"Chỉ có {n_tags} tag, nên có từ 8 tag trở lên.")
    elif n_tags >= 1:
        score += 8
        issues.append(f"Chỉ có {n_tags} tag, quá ít.")
    else:
        issues.append("Chưa gắn tag nào.")

    dl = len(desc.strip())
    if dl >= 250:
        score += 20
    elif dl >= 100:
        score += 10
        issues.append(f"Mô tả chỉ {dl} ký tự, nên từ 250 trở lên.")
    else:
        issues.append("Mô tả trống hoặc quá ngắn.")

    title_low = title.lower()
    tag_tokens = {w for t in tags for w in re.findall(r"\w+", t.lower()) if len(w) >= 3}
    if any(w in title_low for w in tag_tokens):
        score += 15
    elif tags:
        issues.append("Tiêu đề không chứa từ khóa nào trong tag.")
    else:
        issues.append("Không có tag để đối chiếu từ khóa trong tiêu đề.")

    if re.search(r"https?://|#\w+|\b\d{1,2}:\d{2}\b", desc):
        score += 10
    else:
        issues.append("Mô tả chưa có link, hashtag hay mục lục thời gian.")

    if re.search(r"\d|\?", title):
        score += 10
    else:
        issues.append("Tiêu đề chưa có con số hoặc câu hỏi gây tò mò.")

    return {"seo_score": int(score), "seo_issues": issues, "tag_count": n_tags}


def build_my_channel_health(my_raw_videos: List[Dict], video_status: Dict) -> Dict:
    """
    Sức khỏe kênh kiểu vidIQ Channel Audit: điểm tổng 0-100 từ 4 trụ cột
    (Nhịp đăng, SEO video, Tương tác, Hiệu suất) + lịch đăng tốt nhất + việc cần làm.
    """
    items = video_status.get("items", [])
    today = datetime.now(timezone.utc).date()
    if not my_raw_videos:
        return {"has_data": False}

    raw_by_id = {v.get("video_id"): v for v in my_raw_videos}

    # 1) Nhịp đăng: 8 tuần gần nhất
    dates = []
    for it in items:
        ud = it.get("upload_date") or ""
        if len(ud) == 8 and ud.isdigit():
            try:
                dates.append(datetime.strptime(ud, "%Y%m%d").date())
            except ValueError:
                pass
    dates.sort()
    week_counts = []
    for w in range(7, -1, -1):
        end = today - timedelta(days=7 * w)
        start = end - timedelta(days=6)
        week_counts.append({
            "label": f"{start.strftime('%d/%m')}–{end.strftime('%d/%m')}",
            "count": sum(1 for d in dates if start <= d <= end),
        })
    active_weeks = sum(1 for w in week_counts if w["count"] > 0)
    avg_per_week = round(sum(w["count"] for w in week_counts) / 8.0, 1)
    days_since_last = (today - dates[-1]).days if dates else None
    cadence_score = int(round(active_weeks / 8.0 * 100))
    if days_since_last is not None and days_since_last > 14:
        cadence_score = max(0, cadence_score - 20)

    # 2) SEO từng video
    seo_rows = []
    for it in items:
        raw = raw_by_id.get(it["video_id"], {})
        s = score_video_seo_basic({
            "title": it["title"],
            "description": raw.get("description"),
            "tags_json": raw.get("tags_json"),
        })
        seo_rows.append({
            "video_id": it["video_id"],
            "title": it["title"],
            "thumbnail": it["thumbnail"],
            "views": it["views"],
            "age_days": it["age_days"],
            "status": it["status"],
            **s,
        })
    avg_seo = int(round(sum(r["seo_score"] for r in seo_rows) / len(seo_rows))) if seo_rows else 0
    seo_rows_sorted = sorted(seo_rows, key=lambda r: r["seo_score"])

    # 3) Tương tác
    tot_views = sum(i["views"] for i in items)
    tot_eng = sum(i["likes"] + i["comments"] for i in items)
    eng_rate = round(tot_eng / tot_views * 100.0, 2) if tot_views > 0 else 0.0
    engagement_score = int(min(100, round(eng_rate / 4.0 * 100)))

    # 4) Hiệu suất (chỉ tính video đã qua giai đoạn 'Vừa đăng')
    judged = [i for i in items if i["status"] != "new"]
    n_j = max(1, len(judged))
    winner_pct = round(sum(1 for i in judged if i["status"] == "winner") / n_j * 100.0, 1)
    flop_pct = round(sum(1 for i in judged if i["status"] == "flop") / n_j * 100.0, 1)
    performance_score = int(max(0, min(100, round(100 - 1.2 * flop_pct + 0.5 * winner_pct))))

    health = int(round(cadence_score * 0.25 + avg_seo * 0.30 + engagement_score * 0.20 + performance_score * 0.25))

    # 5) Ngày đăng hiệu quả nhất trong tuần (so theo tỷ lệ với trung vị, bỏ video vừa đăng)
    wd_names = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    wd_bucket: Dict[int, List[float]] = {i: [] for i in range(7)}
    for it in judged:
        ud = it.get("upload_date") or ""
        if len(ud) == 8 and ud.isdigit():
            try:
                wd = datetime.strptime(ud, "%Y%m%d").weekday()
                wd_bucket[wd].append(it["ratio"])
            except ValueError:
                pass
    weekday_stats = []
    for i in range(7):
        vals = wd_bucket[i]
        weekday_stats.append({
            "weekday": wd_names[i],
            "count": len(vals),
            "avg_ratio": round(float(np.mean(vals)), 2) if vals else 0.0,
        })
    eligible = [w for w in weekday_stats if w["count"] >= 2]
    best_day = max(eligible, key=lambda w: w["avg_ratio"]) if eligible else None

    # 6) Việc cần làm
    actions: List[Dict] = []
    if days_since_last is not None and days_since_last >= 10:
        actions.append({"priority": "high", "title": f"Đã {days_since_last} ngày chưa đăng video mới",
                        "detail": "Kênh im lặng lâu sẽ làm YouTube giảm đề xuất. Đăng lại đều đặn dù là Shorts."})
    if avg_per_week < 1:
        actions.append({"priority": "high", "title": f"Nhịp đăng thấp ({avg_per_week} video/tuần)",
                        "detail": f"Chỉ {active_weeks}/8 tuần gần nhất có video. Đặt mục tiêu tối thiểu 1 video/tuần."})
    no_tag = [r for r in seo_rows if r["tag_count"] == 0]
    if no_tag:
        actions.append({"priority": "high", "title": f"{len(no_tag)} video chưa có tag",
                        "detail": "Thêm 8–15 tag sát chủ đề cho các video: " + "; ".join(r["title"][:40] for r in no_tag[:3])})
    low_seo = [r for r in seo_rows_sorted if r["seo_score"] < 60 and r["tag_count"] > 0]
    if low_seo:
        actions.append({"priority": "medium", "title": f"{len(low_seo)} video có điểm SEO dưới 60",
                        "detail": "Ưu tiên sửa mô tả và tiêu đề: " + "; ".join(r["title"][:40] for r in low_seo[:3])})
    flops = [i for i in items if i["status"] == "flop"]
    if flops:
        actions.append({"priority": "medium", "title": f"{len(flops)} video hụt hơi thật sự",
                        "detail": "Mở mục Tình trạng từng video, bấm Phân tích & gợi ý sửa để đổi tiêu đề và ảnh bìa."})
    if eng_rate < 2.0 and tot_views > 0:
        actions.append({"priority": "medium", "title": f"Tương tác thấp ({eng_rate}%)",
                        "detail": "Thêm câu hỏi kêu gọi bình luận ở cuối video và ghim một bình luận mới."})
    if best_day:
        actions.append({"priority": "low", "title": f"Ngày đăng hiệu quả nhất: {best_day['weekday']}",
                        "detail": f"Video đăng vào {best_day['weekday']} đạt trung bình {best_day['avg_ratio']}x trung vị kênh ({best_day['count']} video). Để ý: ngày tính theo giờ UTC."})
    winners = [i for i in items if i["status"] == "winner"]
    if winners:
        actions.append({"priority": "low", "title": f"Nhân bản {len(winners)} video đột phá",
                        "detail": "Làm phần 2 hoặc cùng chủ đề cho: " + "; ".join(w["title"][:40] for w in winners[:3])})

    grade = "Tốt" if health >= 75 else "Khá" if health >= 55 else "Cần cải thiện"
    return {
        "has_data": True,
        "score": health,
        "grade": grade,
        "pillars": [
            {"key": "cadence", "label": "Nhịp đăng video", "score": cadence_score, "note": f"{avg_per_week} video/tuần • {active_weeks}/8 tuần có đăng"},
            {"key": "seo", "label": "SEO video", "score": avg_seo, "note": f"Điểm SEO trung bình {avg_seo}/100"},
            {"key": "engagement", "label": "Tương tác", "score": engagement_score, "note": f"{eng_rate}% (thích + bình luận / lượt xem)"},
            {"key": "performance", "label": "Hiệu suất video", "score": performance_score, "note": f"{winner_pct}% đột phá • {flop_pct}% hụt hơi thật sự"},
        ],
        "cadence": {
            "weeks": week_counts,
            "avg_per_week": avg_per_week,
            "days_since_last": days_since_last,
        },
        "weekday_stats": weekday_stats,
        "best_day": best_day,
        "seo_lowest": seo_rows_sorted[:10],
        "actions": actions,
    }


def build_my_channel_comparison(
    my_channel: Dict,
    my_df: pd.DataFrame,
    my_raw_videos: List[Dict],
    comp_df: pd.DataFrame,
) -> Dict:
    """
    So sánh toàn diện Kênh của tôi vs Kênh đối thủ:
    - KPI trung vị, trung bình, tỷ lệ đột phá, thời lượng TB, độ dài tiêu đề, tương tác
    - So sánh theo khung thời lượng & công thức đặt tiêu đề (tái sử dụng build_channel_audit_report)
    - Phát hiện khoảng trống từ khóa (chủ đề đối thủ ăn đề xuất nhưng kênh bạn chưa làm)
    - Đề xuất tối ưu tức thì dựa trên dữ liệu thực tế
    """
    my_audit = build_channel_audit_report(my_df)
    comp_audit = build_channel_audit_report(comp_df)

    total_views_raw = sum(int(v.get("view_count") or 0) for v in my_raw_videos)
    total_likes_raw = sum(int(v.get("like_count") or 0) for v in my_raw_videos)
    total_comments_raw = sum(int(v.get("comment_count") or 0) for v in my_raw_videos)
    engagement_rate = (
        round(((total_likes_raw + total_comments_raw) / total_views_raw) * 100.0, 2)
        if total_views_raw > 0
        else 0.0
    )

    my_median_views = int(round(float(my_df["views"].median()))) if not my_df.empty else 0
    my_avg_views = int(round(float(my_df["views"].mean()))) if not my_df.empty else 0
    comp_median_views = int(round(float(comp_df["views"].median()))) if not comp_df.empty else 0
    comp_avg_views = int(round(float(comp_df["views"].mean()))) if not comp_df.empty else 0

    # So sánh Khung thời lượng
    my_dur_map = {b["bucket"]: b for b in my_audit.get("duration_buckets", [])}
    comp_dur_map = {b["bucket"]: b for b in comp_audit.get("duration_buckets", [])}
    all_dur_labels = [
        "Ngắn (< 5 phút)",
        "Vừa (5 – 12 phút)",
        "Chuyên sâu (12 – 22 phút)",
        "Dài (> 22 phút)",
    ]
    duration_comparison = []
    for label in all_dur_labels:
        mb = my_dur_map.get(label, {})
        cb = comp_dur_map.get(label, {})
        duration_comparison.append({
            "bucket": label,
            "my_count": mb.get("video_count", 0),
            "my_avg_views": mb.get("avg_views", 0),
            "my_win_rate": mb.get("win_rate", 0.0),
            "comp_count": cb.get("video_count", 0),
            "comp_avg_views": cb.get("avg_views", 0),
            "comp_win_rate": cb.get("win_rate", 0.0),
        })

    # So sánh Công thức tiêu đề
    my_pat_map = {p["pattern"]: p for p in my_audit.get("title_patterns", [])}
    comp_pat_map = {p["pattern"]: p for p in comp_audit.get("title_patterns", [])}
    all_patterns = list(dict.fromkeys(list(my_pat_map.keys()) + list(comp_pat_map.keys())))
    title_pattern_comparison = []
    for pat in all_patterns:
        mp = my_pat_map.get(pat, {})
        cp = comp_pat_map.get(pat, {})
        title_pattern_comparison.append({
            "pattern": pat,
            "my_count": mp.get("video_count", 0),
            "my_avg_views": mp.get("avg_views", 0),
            "my_win_rate": mp.get("win_rate", 0.0),
            "comp_count": cp.get("video_count", 0),
            "comp_avg_views": cp.get("avg_views", 0),
            "comp_win_rate": cp.get("win_rate", 0.0),
        })

    # Phân tích Khoảng trống Từ khóa (Keyword Gap)
    missing_opportunities: List[Dict] = []
    shared_keywords: List[Dict] = []
    if not comp_df.empty:
        comp_kw_df = extract_top_keywords(comp_df, min_outlier=1.1, top_n=30)
        my_titles_lower = [str(t).lower() for t in my_df["title"].tolist()] if not my_df.empty else []
        comp_titles_lower = comp_df["title"].astype(str).str.lower().tolist()

        for _, row in comp_kw_df.iterrows():
            kw = str(row["Từ khóa"]).strip()
            comp_hits = int(row["Số lần xuất hiện"])
            my_hits = sum(1 for t in my_titles_lower if kw in t)

            comp_sub = comp_df[pd.Series(comp_titles_lower, index=comp_df.index).str.contains(re.escape(kw), na=False)]
            comp_kw_views = int(round(float(comp_sub["views"].mean()))) if not comp_sub.empty else 0

            if my_hits == 0:
                missing_opportunities.append({
                    "keyword": kw,
                    "comp_outlier_hits": comp_hits,
                    "comp_avg_views": comp_kw_views,
                    "my_hits": 0,
                })
            else:
                my_sub = my_df[pd.Series(my_titles_lower, index=my_df.index).str.contains(re.escape(kw), na=False)]
                my_kw_views = int(round(float(my_sub["views"].mean()))) if not my_sub.empty else 0
                shared_keywords.append({
                    "keyword": kw,
                    "comp_outlier_hits": comp_hits,
                    "comp_avg_views": comp_kw_views,
                    "my_hits": my_hits,
                    "my_avg_views": my_kw_views,
                })

    # Gợi ý tối ưu tức thì từ dữ liệu (Rule-based)
    recommendations: List[Dict] = []
    if not comp_df.empty and not my_df.empty:
        my_best_dur = my_audit["summary"]["best_duration"]
        comp_best_dur = comp_audit["summary"]["best_duration"]
        if comp_best_dur != "Chưa rõ thời lượng" and comp_best_dur != my_best_dur:
            recommendations.append({
                "type": "duration",
                "priority": "high",
                "title": f"Thử nghiệm khung thời lượng {comp_best_dur}",
                "detail": f"Đối thủ đạt tỷ lệ đột phá cao nhất ở khung '{comp_best_dur}', trong khi kênh bạn đang mạnh/tập trung ở '{my_best_dur}'.",
            })

        my_best_pat = my_audit["summary"]["best_pattern"]
        comp_best_pat = comp_audit["summary"]["best_pattern"]
        if comp_best_pat != my_best_pat:
            recommendations.append({
                "type": "title",
                "priority": "high",
                "title": f"Áp dụng công thức tiêu đề: {comp_best_pat}",
                "detail": f"Trong ngách đối thủ, công thức '{comp_best_pat}' mang lại hiệu quả vượt trội hơn công thức hiện tại của bạn ('{my_best_pat}').",
            })

        if missing_opportunities:
            top_gaps = ", ".join(x["keyword"] for x in missing_opportunities[:5])
            recommendations.append({
                "type": "topic_gap",
                "priority": "high",
                "title": "Khai thác ngay các từ khóa đối thủ đang thắng",
                "detail": f"Kênh bạn chưa có video nào chứa các từ khóa đột phá của đối thủ: {top_gaps}.",
            })

        my_win = my_audit["summary"]["win_rate"]
        comp_win = comp_audit["summary"]["win_rate"]
        if my_win < comp_win:
            recommendations.append({
                "type": "consistency",
                "priority": "medium",
                "title": f"Nâng tỷ lệ video đột phá ({my_win}% vs {comp_win}% của đối thủ)",
                "detail": "Tập trung nhân bản chủ đề của 3 video Top Winner trên kênh bạn kết hợp góc khai thác của đối thủ.",
            })
    elif comp_df.empty and not my_df.empty:
        recommendations.append({
            "type": "setup",
            "priority": "medium",
            "title": "Thêm kênh đối thủ để mở khóa so sánh chuẩn ngách",
            "detail": "Hiện chưa có kênh đối thủ nào trong dữ liệu. Hãy bấm 'Thêm kênh đối thủ' ở góc trên để so sánh trực tiếp.",
        })

    my_clean = my_df.where(my_df.notna(), None) if not my_df.empty else my_df
    my_recent = (
        my_clean.sort_values(by=["views", "outlier_score"], ascending=[False, False]).head(8).to_dict(orient="records")
        if not my_df.empty
        else []
    )
    comp_top = comp_audit.get("top_winners", [])

    now_dt = datetime.now(timezone.utc)
    my_outlier_map = {}
    if not my_df.empty:
        for _, row in my_df.iterrows():
            my_outlier_map[str(row["video_id"])] = {
                "outlier_score": float(row.get("outlier_score") or 0.0),
                "duration_min": float(row["duration_min"]) if pd.notna(row.get("duration_min")) else None,
            }

    my_new_uploads: List[Dict] = []
    my_stale_low_views: List[Dict] = []

    for r in my_raw_videos:
        vid = str(r.get("video_id") or "")
        if not vid:
            continue
        views_val = int(r.get("view_count") or 0)
        up_raw = str(r.get("upload_date") or "").strip()
        age_days = None
        if up_raw:
            try:
                if len(up_raw) == 8 and up_raw.isdigit():
                    pub_dt = datetime.strptime(up_raw, "%Y%m%d").replace(tzinfo=timezone.utc)
                else:
                    pub_dt = datetime.fromisoformat(up_raw.replace("Z", "+00:00"))
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                age_days = max(0, int((now_dt - pub_dt).total_seconds() // 86400))
            except Exception:
                age_days = None

        o_info = my_outlier_map.get(vid, {})
        o_score = o_info.get("outlier_score", 0.0)
        dur_min = o_info.get("duration_min")
        tags_list = json.loads(r.get("tags_json") or "[]") if isinstance(r.get("tags_json"), str) else (r.get("tags") or [])

        item_obj = {
            "video_id": vid,
            "title": r.get("title") or "Không có tiêu đề",
            "views": views_val,
            "likes": int(r.get("like_count") or 0),
            "comments": int(r.get("comment_count") or 0),
            "age_days": age_days,
            "upload_date": up_raw[:10] if up_raw else "",
            "duration_min": dur_min,
            "outlier_score": o_score,
            "thumbnail": r.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "url": r.get("url") or f"https://www.youtube.com/watch?v={vid}",
            "tags": tags_list,
            "description": r.get("description") or "",
        }

        if age_days is not None and age_days < 7:
            my_new_uploads.append(item_obj)
        else:
            # Đã tải lên >= 7 ngày (hoặc không rõ ngày) và lượt xem dưới mức trung vị kênh (hoặc rất thấp)
            low_threshold = max(50, int(my_median_views * 0.9))
            if views_val <= low_threshold or o_score < 0.95:
                my_stale_low_views.append(item_obj)

    video_status = classify_my_videos(my_raw_videos)
    my_new_uploads = [i for i in video_status["items"] if i["status"] == "new"]
    my_stale_low_views = [i for i in video_status["items"] if i["status"] in ("watching", "flop") and (i["age_days"] is None or i["age_days"] >= 7)]
    genuine_flops = sorted(
        [i for i in video_status["items"] if i["status"] == "flop"],
        key=lambda x: x["ratio"],
    )[:5]
    underperformers_for_ai = [
        {"title": i["title"], "views": i["views"], "outlier_score": i["ratio"], "duration_min": i["duration_min"]}
        for i in genuine_flops
    ]

    return {
        "has_my_videos": not my_df.empty,
        "has_competitors": not comp_df.empty,
        "my_channel": my_channel,
        "kpis": {
            "my": {
                "video_count": len(my_raw_videos),
                "median_views": my_median_views,
                "avg_views": my_avg_views,
                "win_rate": my_audit["summary"].get("win_rate", 0.0),
                "avg_duration_min": my_audit["summary"].get("avg_duration_min", 0.0),
                "avg_title_len": my_audit["summary"].get("avg_title_len", 0),
                "best_duration": my_audit["summary"].get("best_duration", "—"),
                "best_pattern": my_audit["summary"].get("best_pattern", "—"),
                "engagement_rate": engagement_rate,
            },
            "competitors": {
                "video_count": int(len(comp_df)) if not comp_df.empty else 0,
                "channel_count": int(comp_df["channel_id"].nunique()) if not comp_df.empty else 0,
                "median_views": comp_median_views,
                "avg_views": comp_avg_views,
                "win_rate": comp_audit["summary"].get("win_rate", 0.0) if comp_audit["has_data"] else 0.0,
                "avg_duration_min": comp_audit["summary"].get("avg_duration_min", 0.0) if comp_audit["has_data"] else 0.0,
                "avg_title_len": comp_audit["summary"].get("avg_title_len", 0) if comp_audit["has_data"] else 0,
                "best_duration": comp_audit["summary"].get("best_duration", "—") if comp_audit["has_data"] else "—",
                "best_pattern": comp_audit["summary"].get("best_pattern", "—") if comp_audit["has_data"] else "—",
            },
        },
        "duration_comparison": duration_comparison,
        "title_pattern_comparison": title_pattern_comparison,
        "missing_opportunities": missing_opportunities[:15],
        "shared_keywords": shared_keywords[:10],
        "recommendations": recommendations,
        "my_top_winners": my_audit.get("top_winners", []),
        "my_underperformers": underperformers_for_ai,
        "my_new_uploads": my_new_uploads[:12],
        "my_stale_low_views": my_stale_low_views[:15],
        "my_video_status": video_status,
        "health": build_my_channel_health(my_raw_videos, video_status),
        "my_recent_videos": my_recent,
        "comp_top_winners": comp_top,
    }


def _detect_script_lang(text: str) -> str:
    s = (text or "").lower()
    if re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", s):
        return "ja"
    if re.search(r"[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]", s):
        return "vi"
    return "en"


def _tokenize_topic(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9\u00C0-\u024F\u1E00-\u1EFF]{2,}", (text or "").lower())
    stop = {"the", "and", "for", "with", "that", "this", "from", "you", "your", "are", "how", "why", "what",
            "của", "và", "cho", "với", "này", "khi", "những", "các", "một", "trong", "tại", "sao", "như", "thế", "nào",
            "shorts", "video", "youtube"}
    return {w for w in words if w not in stop}


def match_competitors_to_my_channels(
    my_channels_profiles: List[Dict],
    competitors_profiles: List[Dict],
) -> Dict[str, str]:
    """
    Tự động gán mỗi kênh đối thủ về đúng kênh của người dùng có chủ đề & ngôn ngữ khớp nhất.
    my_channels_profiles: [{"channel_id", "title", "text"}]
    competitors_profiles: [{"channel_id", "channel_name", "text"}]
    """
    if not my_channels_profiles or not competitors_profiles:
        return {}

    my_feats = []
    for mc in my_channels_profiles:
        txt = f"{mc.get('title', '')} {mc.get('text', '')}"
        my_feats.append({
            "channel_id": mc["channel_id"],
            "lang": _detect_script_lang(txt),
            "tokens": _tokenize_topic(txt),
        })

    mapping: Dict[str, str] = {}
    for comp in competitors_profiles:
        c_txt = f"{comp.get('channel_name', '')} {comp.get('text', '')}"
        c_lang = _detect_script_lang(c_txt)
        c_tokens = _tokenize_topic(c_txt)

        best_cid = my_feats[0]["channel_id"]
        best_score = -1.0
        for mf in my_feats:
            overlap = len(c_tokens & mf["tokens"])
            lang_bonus = 6.0 if c_lang == mf["lang"] else 0.0
            score = overlap + lang_bonus
            if score > best_score:
                best_score = score
                best_cid = mf["channel_id"]
        mapping[comp["channel_id"]] = best_cid
    return mapping


# ─── Nhận Diện Công Thức Tiêu Đề Đang Thắng (1of10 style) ─────────────────────

_TITLE_FORMULA_PATTERNS = [
    ("Con số cụ thể (Top / X điều / năm)", re.compile(r"\b\d+\b")),
    ("Câu hỏi kích thích tò mò (?)", re.compile(r"[?？]")),
    ("Tại sao / Lý do (Why / なぜ)", re.compile(r"(tại sao|vì sao|lý do|\bwhy\b|なぜ|理由)", re.IGNORECASE)),
    ("Cách làm / Hướng dẫn (How / 方法)", re.compile(r"(cách|hướng dẫn|làm sao|\bhow to\b|\bhow\b|方法|やり方)", re.IGNORECASE)),
    ("Sự thật / Bí mật (Secret / Truth / 真実)", re.compile(r"(sự thật|bí mật|ẩn giấu|chưa ai kể|secret|truth|hidden|真実|秘密)", re.IGNORECASE)),
    ("So sánh / Đối đầu (vs / khác biệt)", re.compile(r"(\bvs\.?\b|so với|khác biệt|đối đầu|比較|違い)", re.IGNORECASE)),
    ("Cảnh báo / Đừng / Sai lầm", re.compile(r"(đừng|sai lầm|cảnh báo|nguy hiểm|mistake|never|warning|危険|やってはいけない)", re.IGNORECASE)),
    ("Ngoặc vuông / Nhấn mạnh [] 【】", re.compile(r"[\[\]【】]")),
    ("Liệt kê / Xếp hạng (Top / Best / ランキング)", re.compile(r"(\btop\b|\bbest\b|nhất|hàng đầu|ランキング|最強)", re.IGNORECASE)),
]


def extract_winning_title_formulas(df: pd.DataFrame, min_outlier: float = 1.5) -> List[Dict]:
    """Phân cụm các video Outlier theo mẫu tiêu đề lặp lại để tìm công thức thắng của ngách."""
    if df is None or df.empty:
        return []
    sub = df[df["outlier_score"] >= min_outlier]
    if sub.empty:
        sub = df.head(40)

    results = []
    for label, pattern in _TITLE_FORMULA_PATTERNS:
        matched = sub[sub["title"].fillna("").apply(lambda t: bool(pattern.search(str(t))))]
        if matched.empty:
            continue
        top_row = matched.sort_values(by="outlier_score", ascending=False).iloc[0]
        results.append({
            "formula": label,
            "count": int(len(matched)),
            "avg_outlier": round(float(matched["outlier_score"].mean()), 2),
            "max_outlier": round(float(matched["outlier_score"].max()), 2),
            "example_title": str(top_row["title"]),
            "example_url": str(top_row["url"]),
        })
    results.sort(key=lambda x: (x["avg_outlier"], x["count"]), reverse=True)
    return results


# ─── Kiểm Tra Trùng Lặp Chủ Đề Với Kênh Của Tôi (vidIQ style) ────────────────

def find_duplicate_my_videos(
    idea_title: str,
    my_videos: List[Dict],
    min_overlap: float = 0.35,
    limit: int = 5,
) -> List[Dict]:
    """So khớp token tiêu đề ý tưởng mới với danh sách video cũ của kênh để cảnh báo trùng lặp."""
    if not idea_title or not my_videos:
        return []
    idea_tokens = _tokenize_topic(idea_title)
    if not idea_tokens:
        return []

    matches = []
    for v in my_videos:
        v_title = str(v.get("title") or "")
        v_tokens = _tokenize_topic(v_title)
        if not v_tokens:
            continue
        shared = idea_tokens & v_tokens
        if not shared:
            continue
        score = len(shared) / max(1, min(len(idea_tokens), len(v_tokens)))
        if score >= min_overlap:
            matches.append({
                "video_id": v.get("video_id", ""),
                "title": v_title,
                "url": v.get("url", ""),
                "view_count": int(v.get("view_count") or 0),
                "similarity": round(score * 100, 0),
                "shared_keywords": sorted(shared)[:6],
            })
    matches.sort(key=lambda x: x["similarity"], reverse=True)
    return matches[:limit]
