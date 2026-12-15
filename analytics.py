import re
from collections import Counter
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
