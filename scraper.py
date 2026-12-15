import json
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
