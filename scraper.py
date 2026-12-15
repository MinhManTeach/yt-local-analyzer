import yt_dlp
from typing import Dict, Tuple, List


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
