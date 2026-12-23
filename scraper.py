import json
import re
import urllib.parse
import urllib.request
from typing import Dict, Tuple, List
import yt_dlp


def normalize_channel_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if not url.startswith("http"):
        if url.startswith("@"):
            url = f"https://www.youtube.com/{url}"
        else:
            url = f"https://www.youtube.com/@{url}"
    if not url.endswith("/videos"):
        url = f"{url}/videos"
    return url


def fetch_channel_videos(channel_input: str, max_videos: int = 50) -> Tuple[Dict, List[Dict]]:
    target_url = normalize_channel_url(channel_input)

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "playlistend": max_videos,
        "ignoreerrors": True,
        "sleep_interval_requests": 1,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(target_url, download=False)

    if not info:
        raise ValueError("Không thể trích xuất dữ liệu từ URL này. Kiểm tra lại đường dẫn kênh.")

    channel_id = info.get("channel_id") or info.get("id") or target_url
    channel_name = info.get("channel") or info.get("uploader") or info.get("title") or "Unknown Channel"
    channel_url = info.get("channel_url") or target_url.replace("/videos", "")

    entries = info.get("entries") or []
    videos = []

    for entry in entries:
        if not entry or not entry.get("id"):
            continue
        vid_id = entry["id"]
        view_count = entry.get("view_count")
        if view_count is None:
            continue

        thumbs = entry.get("thumbnails") or []
        thumb_url = thumbs[-1]["url"] if thumbs else f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"

        videos.append({
            "video_id": vid_id,
            "title": entry.get("title", "No Title"),
            "view_count": int(view_count),
            "upload_date": entry.get("upload_date"),
            "duration": entry.get("duration"),
            "url": f"https://www.youtube.com/watch?v={vid_id}",
            "thumbnail": thumb_url,
        })

    channel_info = {
        "channel_id": channel_id,
        "channel_name": channel_name,
        "channel_url": channel_url,
    }
    return channel_info, videos


def fetch_youtube_autocomplete(keyword: str, max_suggestions: int = 12) -> List[str]:
    """Lấy danh sách từ khóa gợi ý thực tế từ thanh tìm kiếm YouTube."""
    kw = keyword.strip()
    if not kw:
        return []
    encoded = urllib.parse.quote(kw)
    url = f"https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q={encoded}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        if isinstance(payload, list) and len(payload) >= 2 and isinstance(payload[1], list):
            cleaned = [
                str(s).strip()
                for s in payload[1]
                if str(s).strip() and str(s).strip().lower() != kw.lower()
            ]
            return cleaned[:max_suggestions]
    except Exception:
        pass
    return []


def search_youtube_keyword(keyword: str, max_results: int = 25) -> List[Dict]:
    """Quét nhanh Top video trên kết quả tìm kiếm YouTube cho một từ khóa."""
    kw = keyword.strip()
    if not kw:
        raise ValueError("Từ khóa không được để trống.")

    max_results = max(5, min(40, int(max_results)))
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "ignoreerrors": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(f"ytsearch{max_results}:{kw}", download=False)

    entries = (info or {}).get("entries") or []
    results = []
    for idx, entry in enumerate(entries):
        if not entry or not entry.get("id"):
            continue
        vid_id = entry["id"]
        views = entry.get("view_count")
        if views is None:
            continue

        thumbs = entry.get("thumbnails") or []
        thumb_url = thumbs[-1]["url"] if thumbs else f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
        duration = entry.get("duration")

        results.append({
            "rank": idx + 1,
            "video_id": vid_id,
            "title": entry.get("title", "No Title"),
            "views": int(views),
            "duration": int(duration) if duration else None,
            "duration_min": round(duration / 60, 1) if duration else None,
            "channel_name": entry.get("channel") or entry.get("uploader") or "Unknown",
            "channel_id": entry.get("channel_id") or entry.get("uploader_id") or "",
            "channel_url": entry.get("channel_url") or entry.get("uploader_url") or "",
            "channel_is_verified": bool(entry.get("channel_is_verified")),
            "thumbnail": thumb_url,
            "url": f"https://www.youtube.com/watch?v={vid_id}",
        })

    return results


# Bộ lọc "Ngày tải lên" của trang tìm kiếm YouTube (tham số sp)
UPLOAD_FILTERS = {
    "week": "EgIIAw%3D%3D",
    "month": "EgIIBA%3D%3D",
}


def search_youtube_with_dates(keyword: str, max_results: int = 15, upload_filter: str = "") -> List[Dict]:
    """
    Quét kết quả tìm kiếm YouTube kèm ngày đăng ước tính (timestamp) cho từng video.
    upload_filter: "" (mặc định — liên quan nhất), "week" hoặc "month".
    """
    kw = keyword.strip()
    if not kw:
        raise ValueError("Từ khóa không được để trống.")

    max_results = max(5, min(30, int(max_results)))
    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(kw)}"
    sp = UPLOAD_FILTERS.get(upload_filter or "")
    if sp:
        url += f"&sp={sp}"

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "ignoreerrors": True,
        "playlistend": max_results,
        # Cho yt-dlp quy đổi "3 ngày trước" thành timestamp gần đúng
        "extractor_args": {"youtubetab": {"approximate_date": [""]}},
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    results = []
    for entry in ((info or {}).get("entries") or [])[:max_results]:
        if not entry or not entry.get("id") or entry.get("view_count") is None:
            continue
        vid_id = entry["id"]
        thumbs = entry.get("thumbnails") or []
        results.append({
            "video_id": vid_id,
            "title": entry.get("title", "No Title"),
            "views": int(entry["view_count"]),
            "timestamp": entry.get("timestamp"),
            "duration": int(entry["duration"]) if entry.get("duration") else None,
            "channel_name": entry.get("channel") or entry.get("uploader") or "Unknown",
            "channel_url": entry.get("channel_url") or entry.get("uploader_url") or "",
            "thumbnail": thumbs[-1]["url"] if thumbs else f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg",
            "url": f"https://www.youtube.com/watch?v={vid_id}",
        })
    return results


def discover_competitor_channels(
    niche_query: str,
    max_results: int = 25,
    exclude_channel_id: str = "",
) -> List[Dict]:
    """Tìm các kênh đối thủ nổi bật theo từ khóa/ngách chủ đề trên YouTube."""
    videos = search_youtube_keyword(niche_query, max_results=max_results)
    grouped: Dict[str, Dict] = {}
    for v in videos:
        cid = (v.get("channel_id") or "").strip()
        curl = (v.get("channel_url") or "").strip()
        cname = (v.get("channel_name") or "Unknown").strip()
        key = cid or curl or cname
        if not key or (exclude_channel_id and cid == exclude_channel_id):
            continue
        if not curl and cid.startswith("UC"):
            curl = f"https://www.youtube.com/channel/{cid}"

        if key not in grouped:
            grouped[key] = {
                "channel_id": cid or key,
                "channel_name": cname,
                "channel_url": curl,
                "verified": bool(v.get("channel_is_verified")),
                "hits_in_search": 0,
                "total_views_sample": 0,
                "top_video_views": 0,
                "sample_title": v.get("title", ""),
                "sample_thumbnail": v.get("thumbnail", ""),
            }
        g = grouped[key]
        g["hits_in_search"] += 1
        views = int(v.get("views") or 0)
        g["total_views_sample"] += views
        if views >= g["top_video_views"]:
            g["top_video_views"] = views
            g["sample_title"] = v.get("title", "")
            g["sample_thumbnail"] = v.get("thumbnail", "")

    ranked = sorted(
        grouped.values(),
        key=lambda x: (x["hits_in_search"], x["top_video_views"]),
        reverse=True,
    )
    return ranked[:12]


def extract_video_id(video_input: str) -> str:
    """Trích xuất video_id (11 ký tự) từ mọi dạng link YouTube hoặc ID trực tiếp."""
    s = (video_input or "").strip()
    if not s:
        raise ValueError("Vui lòng nhập đường dẫn hoặc ID video YouTube.")

    if re.fullmatch(r"[\w-]{11}", s):
        return s

    patterns = [
        r"(?:v=)([\w-]{11})",
        r"(?:youtu\.be/)([\w-]{11})",
        r"(?:/shorts/)([\w-]{11})",
        r"(?:/live/)([\w-]{11})",
        r"(?:/embed/)([\w-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            return m.group(1)

    raise ValueError("Không nhận diện được Video ID hợp lệ từ đường dẫn này.")


def fetch_video_deep_metadata(video_input: str) -> Dict:
    """
    Bóc tách sâu toàn bộ Metadata của 1 video YouTube (Tags ẩn, Description,
    Chapters, Like/Comment/Subscriber count, Upload timestamp...) như vidIQ Extension.
    """
    vid_id = extract_video_id(video_input)
    target_url = f"https://www.youtube.com/watch?v={vid_id}"

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(target_url, download=False)

    if not info:
        raise ValueError("Không thể bóc tách metadata của video này.")

    thumbs = info.get("thumbnails") or []
    thumb_url = thumbs[-1]["url"] if thumbs else f"https://i.ytimg.com/vi/{vid_id}/maxresdefault.jpg"
    raw_chapters = info.get("chapters") or []
    chapters = [
        {
            "title": str(ch.get("title", "")).strip(),
            "start_time": int(ch.get("start_time", 0)),
        }
        for ch in raw_chapters
        if isinstance(ch, dict)
    ]

    return {
        "video_id": info.get("id") or vid_id,
        "title": info.get("title") or "No Title",
        "description": info.get("description") or "",
        "tags": [str(t).strip() for t in (info.get("tags") or []) if str(t).strip()],
        "categories": [str(c).strip() for c in (info.get("categories") or []) if str(c).strip()],
        "chapters": chapters,
        "views": int(info.get("view_count") or 0),
        "likes": int(info.get("like_count") or 0),
        "comments": int(info.get("comment_count") or 0),
        "subscribers": int(info.get("channel_follower_count") or 0),
        "upload_date": info.get("upload_date") or "",
        "timestamp": info.get("timestamp") or info.get("release_timestamp"),
        "duration": int(info.get("duration") or 0),
        "thumbnail": thumb_url,
        "channel_name": info.get("channel") or info.get("uploader") or "Unknown Channel",
        "channel_id": info.get("channel_id") or "",
        "channel_url": info.get("channel_url") or info.get("uploader_url") or "",
        "url": f"https://www.youtube.com/watch?v={vid_id}",
    }
