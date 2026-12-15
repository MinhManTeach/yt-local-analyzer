import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import List, Dict, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "yt_tracker.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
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

    cur.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_video ON view_snapshots(video_id, scraped_at)")
    conn.commit()
    conn.close()


def upsert_channel(channel_id: str, channel_name: str, channel_url: str):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cur.execute("""
        INSERT INTO channels (channel_id, channel_name, channel_url, added_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            channel_name = excluded.channel_name,
            channel_url = excluded.channel_url
    """, (channel_id, channel_name, channel_url, now))
    conn.commit()
    conn.close()


def save_scraped_videos(channel_id: str, videos_data: List[Dict]):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()

    for v in videos_data:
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


def get_all_channels() -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM channels ORDER BY added_at DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def delete_channel(channel_id: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM ai_analyses WHERE video_id IN (SELECT video_id FROM videos WHERE channel_id = ?)", (channel_id,))
    cur.execute("DELETE FROM view_snapshots WHERE video_id IN (SELECT video_id FROM videos WHERE channel_id = ?)", (channel_id,))
    cur.execute("DELETE FROM videos WHERE channel_id = ?", (channel_id,))
    cur.execute("DELETE FROM channels WHERE channel_id = ?", (channel_id,))
    conn.commit()
    conn.close()


def get_videos_with_snapshots(channel_id: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    cur = conn.cursor()

    query = """
        SELECT v.*, c.channel_name,
               CASE WHEN a.analysis_md IS NOT NULL OR a.thumbnail_md IS NOT NULL THEN 1 ELSE 0 END AS has_ai_cache
        FROM videos v
        JOIN channels c ON v.channel_id = c.channel_id
        LEFT JOIN ai_analyses a ON v.video_id = a.video_id
    """
    params = []
    if channel_id and channel_id != "ALL":
        query += " WHERE v.channel_id = ?"
        params.append(channel_id)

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
