import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import database as db

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v2/userinfo"
YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def get_oauth_config() -> Dict[str, str]:
    """Lấy Google OAuth Client ID/Secret từ env hoặc SQLite app_settings."""
    client_id = (
        os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        or (db.get_app_setting("google_client_id") or "").strip()
    )
    client_secret = (
        os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
        or (db.get_app_setting("google_client_secret") or "").strip()
    )
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "configured": bool(client_id and client_secret),
    }


def parse_client_secret_json(raw_json: str) -> Tuple[str, str]:
    """Parse nội dung file client_secret_*.json tải từ Google Cloud Console."""
    data = json.loads(raw_json)
    section = data.get("web") or data.get("installed") or data
    client_id = (section.get("client_id") or "").strip()
    client_secret = (section.get("client_secret") or "").strip()
    if not client_id or not client_secret:
        raise ValueError("File JSON không chứa client_id và client_secret hợp lệ.")
    return client_id, client_secret


def build_auth_url(redirect_uri: str, state: str) -> str:
    cfg = get_oauth_config()
    if not cfg["configured"]:
        raise ValueError("Chưa cấu hình Google OAuth Client ID và Client Secret.")
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "select_account consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urllib.parse.urlencode(params)}"


def _http_json(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    form_data: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict] = None,
    timeout: int = 20,
) -> Dict:
    req_headers = {"User-Agent": "yt-local-analyzer/2.0"}
    if headers:
        req_headers.update(headers)

    body = None
    if json_body is not None:
        body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
    elif form_data is not None:
        body = urllib.parse.urlencode(form_data).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(err_body)
            msg = (
                err_json.get("error_description")
                or (err_json.get("error", {}).get("message") if isinstance(err_json.get("error"), dict) else None)
                or err_json.get("error")
                or err_body
            )
        except Exception:
            msg = err_body or str(exc)
        raise RuntimeError(f"Google API lỗi ({exc.code}): {msg}") from exc


def exchange_code_for_tokens(code: str, redirect_uri: str) -> Dict:
    cfg = get_oauth_config()
    if not cfg["configured"]:
        raise ValueError("Chưa cấu hình Google OAuth Client ID và Client Secret.")
    return _http_json(
        GOOGLE_TOKEN_ENDPOINT,
        method="POST",
        form_data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
    )


def refresh_access_token(refresh_token: str) -> Dict:
    cfg = get_oauth_config()
    if not cfg["configured"]:
        raise ValueError("Chưa cấu hình Google OAuth Client ID và Client Secret.")
    return _http_json(
        GOOGLE_TOKEN_ENDPOINT,
        method="POST",
        form_data={
            "refresh_token": refresh_token,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "grant_type": "refresh_token",
        },
    )


def compute_expires_at(expires_in: Optional[int]) -> str:
    secs = int(expires_in or 3600)
    return (datetime.now(timezone.utc) + timedelta(seconds=max(60, secs))).isoformat()


def get_valid_access_token(google_email: Optional[str] = None) -> str:
    auth = (
        db.get_google_account_by_email(google_email)
        if google_email
        else db.get_google_auth()
    )
    if not auth or not auth.get("access_token"):
        raise RuntimeError(
            f"Tài khoản Google {google_email or ''} chưa đăng nhập hoặc đã hết phiên. Hãy thêm lại tài khoản Google."
        )

    expires_at_str = auth.get("expires_at")
    needs_refresh = False
    if expires_at_str:
        try:
            exp_dt = datetime.fromisoformat(expires_at_str)
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) >= (exp_dt - timedelta(seconds=60)):
                needs_refresh = True
        except Exception:
            needs_refresh = True

    if not needs_refresh:
        return auth["access_token"]

    refresh_tok = (auth.get("refresh_token") or "").strip()
    if not refresh_tok:
        return auth["access_token"]

    token_resp = refresh_access_token(refresh_tok)
    new_access = token_resp.get("access_token")
    if not new_access:
        raise RuntimeError("Không thể làm mới phiên đăng nhập Google. Vui lòng đăng nhập lại.")

    new_exp = compute_expires_at(token_resp.get("expires_in"))
    db.update_google_tokens(
        new_access,
        token_resp.get("refresh_token") or refresh_tok,
        new_exp,
        email=auth.get("email") or google_email,
    )
    return new_access


def fetch_google_userinfo(access_token: str) -> Dict:
    return _http_json(
        GOOGLE_USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}"},
    )


def _parse_iso8601_duration(duration_str: str) -> Optional[int]:
    if not duration_str:
        return None
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", duration_str.strip())
    if not m:
        return None
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def _pick_thumbnail(thumbnails: Dict) -> str:
    for key in ("maxres", "standard", "high", "medium", "default"):
        item = thumbnails.get(key)
        if item and item.get("url"):
            return item["url"]
    return ""


def fetch_my_youtube_channels(access_token: str) -> List[Dict]:
    params = urllib.parse.urlencode({
        "part": "snippet,statistics,contentDetails",
        "mine": "true",
        "maxResults": 50,
    })
    data = _http_json(
        f"{YOUTUBE_API_BASE}/channels?{params}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    items = data.get("items") or []
    channels: List[Dict] = []
    for item in items:
        snippet = item.get("snippet") or {}
        stats = item.get("statistics") or {}
        content = item.get("contentDetails") or {}
        related = content.get("relatedPlaylists") or {}
        channels.append({
            "channel_id": item.get("id", ""),
            "title": snippet.get("title") or "Kênh YouTube",
            "custom_url": snippet.get("customUrl") or "",
            "description": snippet.get("description") or "",
            "thumbnail": _pick_thumbnail(snippet.get("thumbnails") or {}),
            "uploads_playlist_id": related.get("uploads") or "",
            "subscriber_count": int(stats.get("subscriberCount") or 0),
            "view_count": int(stats.get("viewCount") or 0),
            "video_count": int(stats.get("videoCount") or 0),
        })
    return channels


def fetch_channel_videos_youtube_api(
    access_token: str,
    uploads_playlist_id: str,
    max_videos: int = 50,
) -> List[Dict]:
    """Lấy danh sách video của kênh qua YouTube Data API v3 (kèm view, like, comment, tags, duration)."""
    if not uploads_playlist_id:
        return []

    video_ids: List[str] = []
    page_token = None
    while len(video_ids) < max_videos:
        batch_size = min(50, max_videos - len(video_ids))
        query = {
            "part": "contentDetails",
            "playlistId": uploads_playlist_id,
            "maxResults": batch_size,
        }
        if page_token:
            query["pageToken"] = page_token
        pl_data = _http_json(
            f"{YOUTUBE_API_BASE}/playlistItems?{urllib.parse.urlencode(query)}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        for item in pl_data.get("items") or []:
            vid = (item.get("contentDetails") or {}).get("videoId")
            if vid and vid not in video_ids:
                video_ids.append(vid)
        page_token = pl_data.get("nextPageToken")
        if not page_token:
            break

    if not video_ids:
        return []

    videos: List[Dict] = []
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i + 50]
        v_query = urllib.parse.urlencode({
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(chunk),
        })
        v_data = _http_json(
            f"{YOUTUBE_API_BASE}/videos?{v_query}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        for item in v_data.get("items") or []:
            vid = item.get("id")
            snippet = item.get("snippet") or {}
            stats = item.get("statistics") or {}
            content = item.get("contentDetails") or {}
            published_raw = snippet.get("publishedAt") or ""
            upload_date = published_raw[:10].replace("-", "") if len(published_raw) >= 10 else None
            thumb = _pick_thumbnail(snippet.get("thumbnails") or {}) or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            videos.append({
                "video_id": vid,
                "title": snippet.get("title") or "Untitled",
                "upload_date": upload_date,
                "duration": _parse_iso8601_duration(content.get("duration") or ""),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "thumbnail": thumb,
                "view_count": int(stats.get("viewCount") or 0),
                "like_count": int(stats.get("likeCount") or 0),
                "comment_count": int(stats.get("commentCount") or 0),
                "tags": snippet.get("tags") or [],
                "description": (snippet.get("description") or "")[:1500],
            })
    return videos


def update_youtube_video_metadata(
    access_token: str,
    video_id: str,
    title: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> Tuple[Dict, Dict]:
    """
    Cập nhật trực tiếp Tiêu đề / Mô tả / Tags lên YouTube qua videos.update.
    Trả về (old_snippet, updated_snippet) để hệ thống tự lưu backup hoàn tác.
    """
    auth_headers = {"Authorization": f"Bearer {access_token}"}
    cur_data = _http_json(
        f"{YOUTUBE_API_BASE}/videos?{urllib.parse.urlencode({'part': 'snippet', 'id': video_id})}",
        headers=auth_headers,
    )
    items = cur_data.get("items") or []
    if not items:
        raise RuntimeError("Không tìm thấy video trên YouTube hoặc tài khoản này không sở hữu video.")

    old_snippet = dict(items[0].get("snippet") or {})
    new_snippet = {
        "title": (title.strip() if title is not None and title.strip() else old_snippet.get("title", ""))[:100],
        "description": description if description is not None else old_snippet.get("description", ""),
        "categoryId": old_snippet.get("categoryId") or "22",
    }
    if tags is not None:
        cleaned_tags = [str(t).strip() for t in tags if str(t).strip()]
        # YouTube giới hạn tổng độ dài tags ~500 ký tự
        kept = []
        total_len = 0
        for t in cleaned_tags:
            add_len = len(t) + (1 if kept else 0)
            if total_len + add_len > 490:
                break
            kept.append(t)
            total_len += add_len
        new_snippet["tags"] = kept
    elif old_snippet.get("tags"):
        new_snippet["tags"] = old_snippet["tags"]

    if old_snippet.get("defaultLanguage"):
        new_snippet["defaultLanguage"] = old_snippet["defaultLanguage"]
    if old_snippet.get("defaultAudioLanguage"):
        new_snippet["defaultAudioLanguage"] = old_snippet["defaultAudioLanguage"]

    updated = _http_json(
        f"{YOUTUBE_API_BASE}/videos?part=snippet",
        method="PUT",
        headers=auth_headers,
        json_body={"id": video_id, "snippet": new_snippet},
    )
    return old_snippet, (updated.get("snippet") or new_snippet)


def upload_youtube_video_thumbnail(
    access_token: str,
    video_id: str,
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
) -> Dict:
    """Đẩy trực tiếp ảnh bìa (thumbnail <= 2MB) lên video YouTube qua thumbnails.set."""
    if not image_bytes:
        raise ValueError("Dữ liệu ảnh bìa trống.")
    if len(image_bytes) > 2 * 1024 * 1024:
        raise ValueError("Ảnh bìa vượt quá giới hạn 2MB của YouTube. Hãy chọn ảnh nhẹ hơn hoặc nén JPEG.")

    upload_url = f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?{urllib.parse.urlencode({'videoId': video_id, 'uploadType': 'media'})}"
    req = urllib.request.Request(
        upload_url,
        data=image_bytes,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": mime_type or "image/jpeg",
            "User-Agent": "yt-local-analyzer/2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(err_body)
            msg = (
                (err_json.get("error", {}).get("message") if isinstance(err_json.get("error"), dict) else None)
                or err_json.get("error_description")
                or err_body
            )
        except Exception:
            msg = err_body or str(exc)
        raise RuntimeError(f"Google API lỗi ({exc.code}): {msg}") from exc
