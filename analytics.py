import math
import re
from collections import Counter, defaultdict
from datetime import datetime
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
        verdict = "Rất Tiềm Năng (Very High)"
        verdict_level = "very_high"
    elif overall_score >= 56:
        verdict = "Tốt (High)"
        verdict_level = "high"
    elif overall_score >= 42:
        verdict = "Trung Bình (Medium)"
        verdict_level = "medium"
    else:
        verdict = "Cạnh Tranh Gắt (Low)"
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
