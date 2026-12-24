import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "yt_tracker.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS channels (
            channel_id TEXT PRIMARY KEY,
            channel_name TEXT NOT NULL,
            channel_url TEXT NOT NULL,
            added_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            video_id TEXT PRIMARY KEY,
            channel_id TEXT NOT NULL,
            title TEXT NOT NULL,
            upload_date TEXT,
            duration INTEGER,
            url TEXT NOT NULL,
            thumbnail TEXT,
            FOREIGN KEY (channel_id) REFERENCES channels (channel_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS view_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL,
            view_count INTEGER NOT NULL,
            scraped_at TEXT NOT NULL,
            FOREIGN KEY (video_id) REFERENCES videos (video_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS ai_analyses (
            video_id TEXT PRIMARY KEY,
            transcript TEXT,
            analysis_md TEXT,
            thumbnail_md TEXT,
            model_name TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (video_id) REFERENCES videos (video_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS scheduler_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            channels_total INTEGER DEFAULT 0,
            channels_ok INTEGER DEFAULT 0,
            videos_saved INTEGER DEFAULT 0,
            status TEXT NOT NULL,
            note TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS keyword_searches (
            keyword_norm TEXT PRIMARY KEY,
            keyword_display TEXT NOT NULL,
            overall_score INTEGER NOT NULL,
            demand_score INTEGER NOT NULL,
            competition_score INTEGER NOT NULL,
            verdict TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            searched_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS daily_ideas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            prediction TEXT NOT NULL,
            score INTEGER NOT NULL,
            hook_angle TEXT,
            thumbnail_concept TEXT,
            inspired_by TEXT,
            status TEXT NOT NULL DEFAULT 'new',
            blueprint_md TEXT,
            seo_tags TEXT,
            model_name TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS video_seo_audits (
            video_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            channel_name TEXT NOT NULL,
            seo_score INTEGER NOT NULL,
            tag_count INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            boost_json TEXT,
            audited_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS google_auth (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            google_sub TEXT,
            email TEXT,
            name TEXT,
            picture TEXT,
            access_token TEXT,
            refresh_token TEXT,
            expires_at TEXT,
            selected_channel_id TEXT,
            updated_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS my_channels (
            channel_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            custom_url TEXT,
            description TEXT,
            thumbnail TEXT,
            uploads_playlist_id TEXT,
            subscriber_count INTEGER DEFAULT 0,
            view_count INTEGER DEFAULT 0,
            video_count INTEGER DEFAULT 0,
            google_email TEXT,
            synced_at TEXT
        )
    """)

    cur.execute("PRAGMA table_info(my_channels)")
    mc_cols = {r["name"] for r in cur.fetchall()}
    if "google_email" not in mc_cols:
        cur.execute("ALTER TABLE my_channels ADD COLUMN google_email TEXT")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS google_accounts (
            email TEXT PRIMARY KEY,
            google_sub TEXT,
            name TEXT,
            picture TEXT,
            access_token TEXT,
            refresh_token TEXT,
            expires_at TEXT,
            updated_at TEXT NOT NULL
        )
    """)

    # Di trú tài khoản đơn cũ sang bảng google_accounts (nếu chưa có)
    cur.execute("""
        INSERT OR IGNORE INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        SELECT email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        FROM google_auth
        WHERE email IS NOT NULL AND email != ''
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS my_channel_videos (
            video_id TEXT PRIMARY KEY,
            channel_id TEXT NOT NULL,
            title TEXT NOT NULL,
            upload_date TEXT,
            duration INTEGER,
            url TEXT NOT NULL,
            thumbnail TEXT,
            view_count INTEGER DEFAULT 0,
            like_count INTEGER DEFAULT 0,
            comment_count INTEGER DEFAULT 0,
            tags_json TEXT,
            description TEXT,
            scraped_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS channel_optimizations (
            cache_key TEXT PRIMARY KEY,
            my_channel_id TEXT NOT NULL,
            competitor_scope TEXT NOT NULL,
            report_md TEXT NOT NULL,
            model_name TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS keyword_trend_scans (
            seed_norm TEXT PRIMARY KEY,
            seed_display TEXT NOT NULL,
            top_keyword TEXT,
            top_score INTEGER,
            payload_json TEXT NOT NULL,
            scanned_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS keyword_trend_points (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword_norm TEXT NOT NULL,
            median_recent_vpd INTEGER NOT NULL,
            trend_score INTEGER NOT NULL,
            scanned_at TEXT NOT NULL
        )
    """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_video ON view_snapshots(video_id, scraped_at)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_trend_points_kw ON keyword_trend_points(keyword_norm, scanned_at)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_daily_ideas_status ON daily_ideas(status, created_at)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_my_videos_channel ON my_channel_videos(channel_id)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS niche_profiles (
            niche_id TEXT PRIMARY KEY,
            default_lang TEXT NOT NULL DEFAULT 'Tiếng Việt',
            tone_style TEXT DEFAULT '',
            audience TEXT DEFAULT '',
            forbidden_words TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS outlier_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL UNIQUE,
            channel_id TEXT NOT NULL,
            channel_name TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            outlier_score REAL NOT NULL,
            views INTEGER NOT NULL DEFAULT 0,
            vph REAL NOT NULL DEFAULT 0,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_outlier_alerts_read ON outlier_alerts(is_read, created_at)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS video_packaging_changes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL,
            channel_id TEXT NOT NULL,
            channel_name TEXT NOT NULL DEFAULT '',
            field_type TEXT NOT NULL,
            old_value TEXT NOT NULL,
            new_value TEXT NOT NULL,
            views_at_change INTEGER NOT NULL DEFAULT 0,
            detected_at TEXT NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_pkg_changes_detected ON video_packaging_changes(detected_at DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_pkg_changes_video ON video_packaging_changes(video_id)")

    cur.execute("PRAGMA table_info(channels)")
    ch_cols = {r["name"] for r in cur.fetchall()}
    if "owner_my_channel_id" not in ch_cols:
        cur.execute("ALTER TABLE channels ADD COLUMN owner_my_channel_id TEXT")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_channels_owner ON channels(owner_my_channel_id)")

    conn.commit()
    conn.close()


def upsert_channel(
    channel_id: str,
    channel_name: str,
    channel_url: str,
    owner_my_channel_id: str = "",
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    owner_val = (owner_my_channel_id or "").strip()
    cur.execute("""
        INSERT INTO channels (channel_id, channel_name, channel_url, owner_my_channel_id, added_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            channel_name = excluded.channel_name,
            channel_url = excluded.channel_url,
            owner_my_channel_id = CASE
                WHEN excluded.owner_my_channel_id IS NOT NULL AND excluded.owner_my_channel_id != ''
                THEN excluded.owner_my_channel_id
                ELSE channels.owner_my_channel_id
            END
    """, (channel_id, channel_name, channel_url, owner_val or None, now))
    conn.commit()
    conn.close()


def save_scraped_videos(channel_id: str, videos_data: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()

    cur.execute("SELECT channel_name FROM channels WHERE channel_id = ?", (channel_id,))
    ch_row = cur.fetchone()
    ch_name = ch_row["channel_name"] if ch_row else ""

    for v in videos_data:
        cur.execute("SELECT title, thumbnail FROM videos WHERE video_id = ?", (v["video_id"],))
        existing = cur.fetchone()
        new_title = (v.get("title") or "").strip()
        new_thumb = (v.get("thumbnail") or "").strip()
        if existing:
            old_title = (existing["title"] or "").strip()
            old_thumb = (existing["thumbnail"] or "").strip()
            if old_title and new_title and old_title != new_title:
                cur.execute("""
                    INSERT INTO video_packaging_changes
                    (video_id, channel_id, channel_name, field_type, old_value, new_value, views_at_change, detected_at)
                    VALUES (?, ?, ?, 'title', ?, ?, ?, ?)
                """, (v["video_id"], channel_id, ch_name, old_title, new_title, int(v.get("view_count") or 0), now))
            if old_thumb and new_thumb and old_thumb != new_thumb:
                cur.execute("""
                    INSERT INTO video_packaging_changes
                    (video_id, channel_id, channel_name, field_type, old_value, new_value, views_at_change, detected_at)
                    VALUES (?, ?, ?, 'thumbnail', ?, ?, ?, ?)
                """, (v["video_id"], channel_id, ch_name, old_thumb, new_thumb, int(v.get("view_count") or 0), now))

        cur.execute("""
            INSERT INTO videos (video_id, channel_id, title, upload_date, duration, url, thumbnail)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(video_id) DO UPDATE SET
                title = excluded.title,
                upload_date = COALESCE(excluded.upload_date, videos.upload_date),
                duration = COALESCE(excluded.duration, videos.duration),
                thumbnail = COALESCE(excluded.thumbnail, videos.thumbnail)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
        ))

        cur.execute("""
            INSERT INTO view_snapshots (video_id, view_count, scraped_at)
            VALUES (?, ?, ?)
        """, (v["video_id"], v["view_count"], now))

    conn.commit()
    conn.close()


def get_all_channels(owner_my_channel_id: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    owner = (owner_my_channel_id or "").strip()
    if owner and owner != "ALL":
        cur.execute(
            "SELECT * FROM channels WHERE owner_my_channel_id = ? ORDER BY added_at DESC",
            (owner,),
        )
    else:
        cur.execute("SELECT * FROM channels ORDER BY added_at DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def update_channel_owner(channel_id: str, owner_my_channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    owner = (owner_my_channel_id or "").strip() or None
    cur.execute(
        "UPDATE channels SET owner_my_channel_id = ? WHERE channel_id = ?",
        (owner, channel_id),
    )
    conn.commit()
    conn.close()


def get_competitor_sample_titles(limit_per_channel: int = 12) -> Dict[str, List[str]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT channel_id, title FROM videos ORDER BY rowid DESC")
    out: Dict[str, List[str]] = {}
    for r in cur.fetchall():
        cid = r["channel_id"]
        lst = out.setdefault(cid, [])
        if len(lst) < limit_per_channel:
            lst.append(r["title"])
    conn.close()
    return out


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def delete_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM ai_analyses WHERE video_id IN (SELECT video_id FROM videos WHERE channel_id = ?)", (channel_id,))
    cur.execute("DELETE FROM view_snapshots WHERE video_id IN (SELECT video_id FROM videos WHERE channel_id = ?)", (channel_id,))
    cur.execute("DELETE FROM videos WHERE channel_id = ?", (channel_id,))
    cur.execute("DELETE FROM channels WHERE channel_id = ?", (channel_id,))
    conn.commit()
    conn.close()


def get_videos_with_snapshots(
    channel_id: Optional[str] = None,
    owner_my_channel_id: Optional[str] = None,
) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()

    query = """
        SELECT v.*, c.channel_name, c.owner_my_channel_id,
               CASE WHEN a.analysis_md IS NOT NULL OR a.thumbnail_md IS NOT NULL THEN 1 ELSE 0 END AS has_ai_cache
        FROM videos v
        JOIN channels c ON v.channel_id = c.channel_id
        LEFT JOIN ai_analyses a ON v.video_id = a.video_id
    """
    params = []
    if channel_id and channel_id != "ALL":
        query += " WHERE v.channel_id = ?"
        params.append(channel_id)
    elif owner_my_channel_id and owner_my_channel_id != "ALL":
        query += " WHERE c.owner_my_channel_id = ?"
        params.append(owner_my_channel_id)

    cur.execute(query, params)
    videos = [dict(r) for r in cur.fetchall()]

    for v in videos:
        cur.execute("""
            SELECT view_count, scraped_at
            FROM view_snapshots
            WHERE video_id = ?
            ORDER BY scraped_at DESC
            LIMIT 2
        """, (v["video_id"],))
        snaps = [dict(s) for s in cur.fetchall()]
        v["snapshots"] = snaps

    conn.close()
    return videos


def get_video_snapshots(video_id: str, limit: int = 100) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT view_count, scraped_at
        FROM (
            SELECT view_count, scraped_at
            FROM view_snapshots
            WHERE video_id = ?
            ORDER BY scraped_at DESC
            LIMIT ?
        )
        ORDER BY scraped_at ASC
    """, (video_id, limit))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_ai_analysis(video_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM ai_analyses WHERE video_id = ?", (video_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_hook_analysis(video_id: str, transcript: str, analysis_md: str, model_name: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO ai_analyses (video_id, transcript, analysis_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            transcript = excluded.transcript,
            analysis_md = excluded.analysis_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (video_id, transcript, analysis_md, model_name, now))
    conn.commit()
    conn.close()


def save_thumbnail_analysis(video_id: str, thumbnail_md: str, model_name: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO ai_analyses (video_id, thumbnail_md, model_name, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            thumbnail_md = excluded.thumbnail_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (video_id, thumbnail_md, model_name, now))
    conn.commit()
    conn.close()


def log_scheduler_run_start(channels_total: int, note: str = "") -> int:
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO scheduler_runs (started_at, channels_total, status, note)
        VALUES (?, ?, 'running', ?)
    """, (now, channels_total, note))
    run_id = cur.lastrowid
    conn.commit()
    conn.close()
    return run_id


def log_scheduler_run_finish(run_id: int, channels_ok: int, videos_saved: int, status: str = "completed", note: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        UPDATE scheduler_runs
        SET finished_at = ?, channels_ok = ?, videos_saved = ?, status = ?, note = ?
        WHERE id = ?
    """, (now, channels_ok, videos_saved, status, note, run_id))
    conn.commit()
    conn.close()


def get_recent_scheduler_runs(limit: int = 5) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM scheduler_runs ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_keyword_search(keyword_display: str, report: Dict):
    conn = get_connection()
    cur = conn.cursor()
    kw_norm = keyword_display.strip().lower()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO keyword_searches (
            keyword_norm, keyword_display, overall_score, demand_score,
            competition_score, verdict, payload_json, searched_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(keyword_norm) DO UPDATE SET
            keyword_display = excluded.keyword_display,
            overall_score = excluded.overall_score,
            demand_score = excluded.demand_score,
            competition_score = excluded.competition_score,
            verdict = excluded.verdict,
            payload_json = excluded.payload_json,
            searched_at = excluded.searched_at
    """, (
        kw_norm,
        keyword_display.strip(),
        int(report["overall_score"]),
        int(report["demand_score"]),
        int(report["competition_score"]),
        report["verdict"],
        json.dumps(report, ensure_ascii=False),
        now,
    ))
    conn.commit()
    conn.close()


def get_cached_keyword_search(keyword: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    kw_norm = keyword.strip().lower()
    cur.execute("SELECT payload_json, searched_at FROM keyword_searches WHERE keyword_norm = ?", (kw_norm,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    data = json.loads(row["payload_json"])
    data["searched_at"] = row["searched_at"]
    data["from_cache"] = True
    return data


def get_recent_keyword_searches(limit: int = 12) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT keyword_display, overall_score, demand_score, competition_score, verdict, searched_at
        FROM keyword_searches
        ORDER BY searched_at DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def insert_daily_ideas(ideas: List[Dict], model_name: str = "") -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    inserted_ids = []
    for item in ideas:
        cur.execute("""
            INSERT INTO daily_ideas (
                title, prediction, score, hook_angle, thumbnail_concept,
                inspired_by, status, model_name, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'new', ?, ?)
        """, (
            str(item.get("title", "")).strip(),
            str(item.get("prediction", "High")).strip(),
            int(item.get("score", 80)),
            str(item.get("hook_angle", "")).strip(),
            str(item.get("thumbnail_concept", "")).strip(),
            str(item.get("inspired_by", "")).strip(),
            model_name,
            now,
        ))
        inserted_ids.append(cur.lastrowid)
    conn.commit()

    if not inserted_ids:
        conn.close()
        return []

    placeholders = ",".join("?" for _ in inserted_ids)
    cur.execute(f"SELECT * FROM daily_ideas WHERE id IN ({placeholders}) ORDER BY score DESC, id DESC", inserted_ids)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_daily_ideas(status: Optional[str] = None, limit: int = 80) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if status and status != "all":
        cur.execute(
            "SELECT * FROM daily_ideas WHERE status = ? ORDER BY id DESC LIMIT ?",
            (status, limit),
        )
    else:
        cur.execute("SELECT * FROM daily_ideas ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_daily_idea_by_id(idea_id: int) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM daily_ideas WHERE id = ?", (idea_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def update_daily_idea_status(idea_id: int, status: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE daily_ideas SET status = ? WHERE id = ?", (status, idea_id))
    conn.commit()
    conn.close()


def save_daily_idea_blueprint(idea_id: int, blueprint_md: str, seo_tags: str, model_name: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE daily_ideas
        SET blueprint_md = ?, seo_tags = ?, model_name = COALESCE(NULLIF(?, ''), model_name)
        WHERE id = ?
    """, (blueprint_md, seo_tags, model_name, idea_id))
    conn.commit()
    conn.close()


def delete_daily_idea(idea_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM daily_ideas WHERE id = ?", (idea_id,))
    conn.commit()
    conn.close()


def save_video_seo_audit(scorecard: Dict):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO video_seo_audits (
            video_id, title, channel_name, seo_score, tag_count, payload_json, audited_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            title = excluded.title,
            channel_name = excluded.channel_name,
            seo_score = excluded.seo_score,
            tag_count = excluded.tag_count,
            payload_json = excluded.payload_json,
            audited_at = excluded.audited_at
    """, (
        scorecard["video_id"],
        scorecard["title"],
        scorecard["channel_name"],
        int(scorecard["seo_score"]),
        len(scorecard.get("tags") or []),
        json.dumps(scorecard, ensure_ascii=False),
        now,
    ))
    conn.commit()
    conn.close()


def save_video_seo_boost(video_id: str, boost_data: Dict):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE video_seo_audits
        SET boost_json = ?
        WHERE video_id = ?
    """, (json.dumps(boost_data, ensure_ascii=False), video_id))
    conn.commit()
    conn.close()


def get_cached_video_seo_audit(video_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT payload_json, boost_json, audited_at FROM video_seo_audits WHERE video_id = ?",
        (video_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    data = json.loads(row["payload_json"])
    data["ai_boost"] = json.loads(row["boost_json"]) if row["boost_json"] else None
    data["audited_at"] = row["audited_at"]
    data["from_cache"] = True
    return data


def get_recent_video_seo_audits(limit: int = 12) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT video_id, title, channel_name, seo_score, tag_count, audited_at
        FROM video_seo_audits
        ORDER BY audited_at DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── App Settings, Google OAuth & My Channel Helpers ─────────────────────────

def set_app_setting(key: str, value: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = excluded.updated_at
    """, (key, value, now))
    conn.commit()
    conn.close()


def get_app_setting(key: str) -> Optional[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["value"] if row else None


def save_google_auth(
    google_sub: str,
    email: str,
    name: str,
    picture: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    selected_channel_id: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("SELECT refresh_token, selected_channel_id FROM google_auth WHERE id = 1")
    existing = cur.fetchone()
    final_refresh = refresh_token or (existing["refresh_token"] if existing else None)
    final_selected = selected_channel_id or (existing["selected_channel_id"] if existing else None)
    cur.execute("""
        INSERT INTO google_auth (
            id, google_sub, email, name, picture,
            access_token, refresh_token, expires_at, selected_channel_id, updated_at
        )
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            google_sub = excluded.google_sub,
            email = excluded.email,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_auth.refresh_token),
            expires_at = excluded.expires_at,
            selected_channel_id = COALESCE(excluded.selected_channel_id, google_auth.selected_channel_id),
            updated_at = excluded.updated_at
    """, (
        google_sub, email, name, picture,
        access_token, final_refresh, expires_at, final_selected, now,
    ))
    cur.execute("""
        INSERT INTO google_accounts (
            email, google_sub, name, picture, access_token, refresh_token, expires_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET
            google_sub = excluded.google_sub,
            name = excluded.name,
            picture = excluded.picture,
            access_token = excluded.access_token,
            refresh_token = COALESCE(excluded.refresh_token, google_accounts.refresh_token),
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
    """, (email, google_sub, name, picture, access_token, final_refresh, expires_at, now))
    if final_selected:
        cur.execute("""
            INSERT INTO app_settings (key, value, updated_at)
            VALUES ('selected_my_channel_id', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """, (final_selected, now))
    conn.commit()
    conn.close()


def update_google_tokens(
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    email: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    if email:
        cur.execute("""
            UPDATE google_accounts
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE email = ?
        """, (access_token, refresh_token, expires_at, now, email))
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1 AND email = ?
        """, (access_token, refresh_token, expires_at, now, email))
    else:
        cur.execute("""
            UPDATE google_auth
            SET access_token = ?,
                refresh_token = COALESCE(?, refresh_token),
                expires_at = ?,
                updated_at = ?
            WHERE id = 1
        """, (access_token, refresh_token, expires_at, now))
    conn.commit()
    conn.close()


def set_selected_my_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("UPDATE google_auth SET selected_channel_id = ?, updated_at = ? WHERE id = 1", (channel_id, now))
    cur.execute("""
        INSERT INTO app_settings (key, value, updated_at)
        VALUES ('selected_my_channel_id', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
    """, (channel_id, now))
    conn.commit()
    conn.close()


def get_google_accounts() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.email, a.google_sub, a.name, a.picture, a.updated_at,
               (SELECT COUNT(*) FROM my_channels c WHERE c.google_email = a.email) AS channel_count
        FROM google_accounts a
        ORDER BY a.updated_at DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_google_account_by_email(email: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_accounts WHERE email = ?", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def remove_google_account(email: str, delete_channels: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_accounts WHERE email = ?", (email,))
    cur.execute("DELETE FROM google_auth WHERE email = ?", (email,))
    if delete_channels:
        cur.execute("DELETE FROM my_channel_videos WHERE channel_id IN (SELECT channel_id FROM my_channels WHERE google_email = ?)", (email,))
        cur.execute("DELETE FROM my_channels WHERE google_email = ?", (email,))
    conn.commit()
    conn.close()


def get_google_auth() -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM google_auth WHERE id = 1")
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def clear_google_auth():
    """Đăng xuất toàn bộ phiên Google hiện tại nhưng GIỮ NGUYÊN dữ liệu kênh, video và báo cáo AI đã lưu."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM google_auth")
    cur.execute("DELETE FROM google_accounts")
    conn.commit()
    conn.close()


def save_my_channels(channels: List[Dict], google_email: str = ""):
    conn = get_connection()
    cur = conn.cursor()
    for ch in channels:
        cur.execute("""
            INSERT INTO my_channels (
                channel_id, title, custom_url, description, thumbnail,
                uploads_playlist_id, subscriber_count, view_count, video_count, google_email, synced_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                title = excluded.title,
                custom_url = excluded.custom_url,
                description = excluded.description,
                thumbnail = excluded.thumbnail,
                uploads_playlist_id = excluded.uploads_playlist_id,
                subscriber_count = excluded.subscriber_count,
                view_count = excluded.view_count,
                video_count = excluded.video_count,
                google_email = CASE WHEN excluded.google_email != '' THEN excluded.google_email ELSE my_channels.google_email END,
                synced_at = COALESCE(excluded.synced_at, my_channels.synced_at)
        """, (
            ch["channel_id"],
            ch["title"],
            ch.get("custom_url", ""),
            ch.get("description", ""),
            ch.get("thumbnail", ""),
            ch.get("uploads_playlist_id", ""),
            int(ch.get("subscriber_count") or 0),
            int(ch.get("view_count") or 0),
            int(ch.get("video_count") or 0),
            google_email or ch.get("google_email", ""),
            ch.get("synced_at"),
        ))
    conn.commit()
    conn.close()


def get_my_channels(google_email: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if google_email:
        cur.execute(
            "SELECT * FROM my_channels WHERE google_email = ? ORDER BY subscriber_count DESC",
            (google_email,),
        )
    else:
        cur.execute("SELECT * FROM my_channels ORDER BY synced_at DESC, subscriber_count DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_my_channel_by_id(channel_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channels WHERE channel_id = ?", (channel_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def save_my_channel_videos(channel_id: str, videos: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("DELETE FROM my_channel_videos WHERE channel_id = ?", (channel_id,))
    for v in videos:
        cur.execute("""
            INSERT INTO my_channel_videos (
                video_id, channel_id, title, upload_date, duration, url, thumbnail,
                view_count, like_count, comment_count, tags_json, description, scraped_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            v["video_id"],
            channel_id,
            v["title"],
            v.get("upload_date"),
            v.get("duration"),
            v["url"],
            v.get("thumbnail"),
            int(v.get("view_count") or 0),
            int(v.get("like_count") or 0),
            int(v.get("comment_count") or 0),
            json.dumps(v.get("tags") or [], ensure_ascii=False),
            v.get("description") or "",
            now,
        ))
    cur.execute("UPDATE my_channels SET synced_at = ? WHERE channel_id = ?", (now, channel_id))
    conn.commit()
    conn.close()


def get_my_channel_videos_for_analytics(channel_id: str) -> Tuple[List[Dict], List[Dict]]:
    """Trả về (rows_for_build_analytics_df, raw_rows_with_engagement)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT v.*, COALESCE(c.title, 'Kênh của tôi') AS channel_name
        FROM my_channel_videos v
        LEFT JOIN my_channels c ON v.channel_id = c.channel_id
        WHERE v.channel_id = ?
        ORDER BY v.upload_date DESC
    """, (channel_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    analytics_rows = []
    for r in rows:
        r_copy = dict(r)
        r_copy["tags"] = json.loads(r.get("tags_json") or "[]")
        r_copy["has_ai_cache"] = 0
        r_copy["snapshots"] = [{"view_count": r["view_count"], "scraped_at": r["scraped_at"]}]
        analytics_rows.append(r_copy)
    return analytics_rows, rows


def save_channel_optimization(my_channel_id: str, competitor_scope: str, report_md: str, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("""
        INSERT INTO channel_optimizations (cache_key, my_channel_id, competitor_scope, report_md, model_name, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            report_md = excluded.report_md,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (cache_key, my_channel_id, competitor_scope, report_md, model_name, now))
    conn.commit()
    conn.close()


def get_cached_channel_optimization(my_channel_id: str, competitor_scope: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cache_key = f"{my_channel_id}::{competitor_scope}"
    cur.execute("SELECT * FROM channel_optimizations WHERE cache_key = ?", (cache_key,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ─── Chẩn đoán từng video của kênh tôi (cache) ───────────────────────────────

def _ensure_video_diagnosis_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS my_video_diagnoses (
            video_id TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            model_name TEXT,
            created_at TEXT NOT NULL
        )
    """)


def get_my_channel_video(video_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM my_channel_videos WHERE video_id = ?", (video_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    data["tags"] = json.loads(data.get("tags_json") or "[]")
    return data


def get_my_video_diagnosis(video_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    _ensure_video_diagnosis_table(cur)
    cur.execute("SELECT payload_json, model_name, created_at FROM my_video_diagnoses WHERE video_id = ?", (video_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    return {
        "diagnosis": json.loads(row["payload_json"]),
        "model_name": row["model_name"],
        "created_at": row["created_at"],
    }


def save_my_video_diagnosis(video_id: str, payload: Dict, model_name: str):
    conn = get_connection()
    cur = conn.cursor()
    _ensure_video_diagnosis_table(cur)
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO my_video_diagnoses (video_id, payload_json, model_name, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            payload_json = excluded.payload_json,
            model_name = excluded.model_name,
            created_at = excluded.created_at
    """, (video_id, json.dumps(payload, ensure_ascii=False), model_name, now))
    conn.commit()
    conn.close()


# ─── Từ Khóa Đang Xu Hướng Tăng ──────────────────────────────────────────────

def save_trend_scan(seed_display: str, report: Dict) -> str:
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    top = (report.get("keywords") or [{}])[0]
    cur.execute("""
        INSERT INTO keyword_trend_scans (seed_norm, seed_display, top_keyword, top_score, payload_json, scanned_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(seed_norm) DO UPDATE SET
            seed_display = excluded.seed_display,
            top_keyword = excluded.top_keyword,
            top_score = excluded.top_score,
            payload_json = excluded.payload_json,
            scanned_at = excluded.scanned_at
    """, (
        seed_display.strip().lower(),
        seed_display.strip(),
        top.get("keyword"),
        int(top.get("trend_score") or 0),
        json.dumps(report, ensure_ascii=False),
        now,
    ))
    cur.executemany(
        "INSERT INTO keyword_trend_points (keyword_norm, median_recent_vpd, trend_score, scanned_at) VALUES (?, ?, ?, ?)",
        [
            (k["keyword"].strip().lower(), int(k["median_recent_vpd"]), int(k["trend_score"]), now)
            for k in report.get("keywords", [])
        ],
    )
    conn.commit()
    conn.close()
    return now


def get_cached_trend_scan(seed: str, max_age_hours: float = 6.0) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT payload_json, scanned_at FROM keyword_trend_scans WHERE seed_norm = ?", (seed.strip().lower(),))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    scanned_at = datetime.fromisoformat(row["scanned_at"])
    if (datetime.now(timezone.utc) - scanned_at).total_seconds() > max_age_hours * 3600:
        return None
    data = json.loads(row["payload_json"])
    data["scanned_at"] = row["scanned_at"]
    data["from_cache"] = True
    return data


def get_recent_trend_scans(limit: int = 12) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT seed_display, top_keyword, top_score, scanned_at
        FROM keyword_trend_scans
        ORDER BY scanned_at DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_previous_trend_point(keyword: str, min_age_hours: float = 20.0) -> Optional[Dict]:
    """Lần quét gần nhất (cách đây ít nhất min_age_hours) của 1 từ khóa — để đo % tăng/giảm thật theo thời gian."""
    conn = get_connection()
    cur = conn.cursor()
    cutoff = datetime.fromtimestamp(
        datetime.now(timezone.utc).timestamp() - min_age_hours * 3600, tz=timezone.utc
    ).isoformat()
    cur.execute("""
        SELECT median_recent_vpd, trend_score, scanned_at
        FROM keyword_trend_points
        WHERE keyword_norm = ? AND scanned_at <= ?
        ORDER BY scanned_at DESC
        LIMIT 1
    """, (keyword.strip().lower(), cutoff))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ─── Backup & Lịch sử Sửa Video Trực Tiếp Lên YouTube ───────────────────────

def _ensure_video_edit_backups_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS video_edit_backups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL,
            channel_id TEXT NOT NULL,
            old_title TEXT,
            old_description TEXT,
            old_tags_json TEXT,
            old_thumbnail TEXT,
            new_title TEXT,
            new_description TEXT,
            new_tags_json TEXT,
            action_type TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)


def save_video_edit_backup(
    video_id: str,
    channel_id: str,
    old_title: str,
    old_description: str,
    old_tags: List[str],
    old_thumbnail: str,
    new_title: str,
    new_description: str,
    new_tags: List[str],
    action_type: str = "metadata",
):
    conn = get_connection()
    cur = conn.cursor()
    _ensure_video_edit_backups_table(cur)
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO video_edit_backups (
            video_id, channel_id, old_title, old_description, old_tags_json, old_thumbnail,
            new_title, new_description, new_tags_json, action_type, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        video_id,
        channel_id,
        old_title,
        old_description,
        json.dumps(old_tags or [], ensure_ascii=False),
        old_thumbnail or "",
        new_title,
        new_description,
        json.dumps(new_tags or [], ensure_ascii=False),
        action_type,
        now,
    ))
    conn.commit()
    conn.close()


def get_latest_video_edit_backup(video_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    _ensure_video_edit_backups_table(cur)
    cur.execute("""
        SELECT * FROM video_edit_backups
        WHERE video_id = ? AND action_type = 'metadata'
        ORDER BY id DESC
        LIMIT 1
    """, (video_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    data["old_tags"] = json.loads(data.get("old_tags_json") or "[]")
    data["new_tags"] = json.loads(data.get("new_tags_json") or "[]")
    return data


def update_my_channel_video_local(
    video_id: str,
    title: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[List[str]] = None,
    thumbnail: Optional[str] = None,
):
    conn = get_connection()
    cur = conn.cursor()
    fields = []
    params = []
    if title is not None:
        fields.append("title = ?")
        params.append(title)
    if description is not None:
        fields.append("description = ?")
        params.append(description[:1500])
    if tags is not None:
        fields.append("tags_json = ?")
        params.append(json.dumps(tags, ensure_ascii=False))
    if thumbnail is not None:
        fields.append("thumbnail = ?")
        params.append(thumbnail)
    if fields:
        params.append(video_id)
        cur.execute(f"UPDATE my_channel_videos SET {', '.join(fields)} WHERE video_id = ?", params)
        conn.commit()
    conn.close()


# ─── Hồ Sơ Giọng Điệu Kênh (templates/voice.md — youtube-agent-skill) ─────────

def save_voice_profile(channel_id: str, profile: Dict):
    cid = (channel_id or "").strip() or "DEFAULT"
    set_app_setting(f"voice_profile::{cid}", json.dumps(profile, ensure_ascii=False))


def get_voice_profile(channel_id: Optional[str] = None) -> Dict:
    cid = (channel_id or "").strip() or "DEFAULT"
    raw = get_app_setting(f"voice_profile::{cid}") or get_app_setting("voice_profile::DEFAULT")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {
        "target_viewer": "",
        "tone_style": "",
        "banned_words": "",
        "signature_phrases": "",
        "no_claim_rules": "",
    }


# ─── Cấu Hình Mặc Định Theo Từng Ngách (Niche Profiles) ──────────────────────

def upsert_niche_profile(
    niche_id: str,
    default_lang: str = "Tiếng Việt",
    tone_style: str = "",
    audience: str = "",
    forbidden_words: str = "",
    notes: str = "",
) -> Dict:
    nid = (niche_id or "").strip() or "ALL"
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO niche_profiles (niche_id, default_lang, tone_style, audience, forbidden_words, notes, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(niche_id) DO UPDATE SET
            default_lang = excluded.default_lang,
            tone_style = excluded.tone_style,
            audience = excluded.audience,
            forbidden_words = excluded.forbidden_words,
            notes = excluded.notes,
            updated_at = excluded.updated_at
    """, (nid, (default_lang or "Tiếng Việt").strip(), tone_style.strip(), audience.strip(), forbidden_words.strip(), notes.strip(), now))
    conn.commit()
    conn.close()
    return get_niche_profile(nid)


def get_niche_profile(niche_id: Optional[str] = None) -> Dict:
    nid = (niche_id or "").strip() or "ALL"
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM niche_profiles WHERE niche_id = ?", (nid,))
    row = cur.fetchone()
    conn.close()
    if row:
        return dict(row)
    return {
        "niche_id": nid,
        "default_lang": "Tiếng Việt",
        "tone_style": "",
        "audience": "",
        "forbidden_words": "",
        "notes": "",
        "updated_at": "",
    }


def get_all_niche_profiles() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM niche_profiles ORDER BY updated_at DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ─── Cảnh Báo Video Đột Phá (Outlier Alerts) ──────────────────────────────────

def record_outlier_alert(
    video_id: str,
    channel_id: str,
    channel_name: str,
    title: str,
    url: str,
    outlier_score: float,
    views: int,
    vph: float = 0.0,
) -> bool:
    """Lưu cảnh báo mới nếu video chưa từng được cảnh báo. Trả True nếu là cảnh báo mới."""
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT OR IGNORE INTO outlier_alerts
        (video_id, channel_id, channel_name, title, url, outlier_score, views, vph, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
    """, (video_id, channel_id, channel_name, title, url, float(outlier_score), int(views), float(vph), now))
    inserted = cur.rowcount > 0
    conn.commit()
    conn.close()
    return inserted


def get_outlier_alerts(unread_only: bool = False, limit: int = 50) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    if unread_only:
        cur.execute(
            "SELECT * FROM outlier_alerts WHERE is_read = 0 ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        )
    else:
        cur.execute(
            "SELECT * FROM outlier_alerts ORDER BY is_read ASC, created_at DESC LIMIT ?",
            (int(limit),),
        )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def count_unread_outlier_alerts() -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM outlier_alerts WHERE is_read = 0")
    cnt = int(cur.fetchone()[0])
    conn.close()
    return cnt


def mark_outlier_alert_read(alert_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE outlier_alerts SET is_read = 1 WHERE id = ?", (int(alert_id),))
    conn.commit()
    conn.close()


def mark_all_outlier_alerts_read():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE outlier_alerts SET is_read = 1 WHERE is_read = 0")
    conn.commit()
    conn.close()


def get_alert_settings() -> Dict:
    raw_thr = get_app_setting("alert_min_outlier")
    try:
        min_outlier = max(1.5, float(raw_thr)) if raw_thr else 3.0
    except Exception:
        min_outlier = 3.0
    return {
        "min_outlier": min_outlier,
        "webhook_url": (get_app_setting("alert_webhook_url") or "").strip(),
        "webhook_type": (get_app_setting("alert_webhook_type") or "discord").strip().lower(),
        "telegram_chat_id": (get_app_setting("alert_telegram_chat_id") or "").strip(),
        "enabled": (get_app_setting("alert_enabled") or "1").strip() != "0",
    }


def save_alert_settings(
    min_outlier: float = 3.0,
    webhook_url: str = "",
    webhook_type: str = "discord",
    telegram_chat_id: str = "",
    enabled: bool = True,
) -> Dict:
    set_app_setting("alert_min_outlier", str(max(1.5, float(min_outlier))))
    set_app_setting("alert_webhook_url", (webhook_url or "").strip())
    wt = (webhook_type or "discord").strip().lower()
    if wt not in {"discord", "telegram"}:
        wt = "discord"
    set_app_setting("alert_webhook_type", wt)
    set_app_setting("alert_telegram_chat_id", (telegram_chat_id or "").strip())
    set_app_setting("alert_enabled", "1" if enabled else "0")
    return get_alert_settings()


# ─── Lịch Sử Đổi Tiêu Đề & Thumbnail (ViewStats style) ───────────────────────

def get_packaging_changes(
    limit: int = 50,
    channel_id: Optional[str] = None,
    video_id: Optional[str] = None,
) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    clauses = []
    params: List = []
    if channel_id and channel_id != "ALL":
        clauses.append("p.channel_id = ?")
        params.append(channel_id)
    if video_id:
        clauses.append("p.video_id = ?")
        params.append(video_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(int(limit))
    cur.execute(f"""
        SELECT p.*, v.url AS video_url, v.title AS current_title
        FROM video_packaging_changes p
        LEFT JOIN videos v ON v.video_id = p.video_id
        {where_sql}
        ORDER BY p.detected_at DESC
        LIMIT ?
    """, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows
