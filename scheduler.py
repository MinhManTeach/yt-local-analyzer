import argparse
import json
import logging
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import analytics
import database as db
import scraper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("yt_scheduler")


def run_scrape_cycle(max_videos: int = 40, source: str = "auto-scheduler") -> Dict:
    """Quét toàn bộ danh sách kênh đang theo dõi để lưu snapshot VPH mới."""
    db.init_db()
    channels = db.get_all_channels()
    if not channels:
        logger.info("Chưa có kênh nào trong database để quét.")
        return {
            "channels_total": 0,
            "channels_ok": 0,
            "videos_saved": 0,
            "errors": [],
        }

    run_id = db.log_scheduler_run_start(len(channels), note=source)
    channels_ok = 0
    videos_saved = 0
    errors = []

    for idx, ch in enumerate(channels):
        try:
            logger.info("Đang quét (%d/%d): %s", idx + 1, len(channels), ch["channel_name"])
            _, vids = scraper.fetch_channel_videos(ch["channel_url"], max_videos=max_videos)
            db.save_scraped_videos(ch["channel_id"], vids)
            channels_ok += 1
            videos_saved += len(vids)
            if idx < len(channels) - 1:
                time.sleep(2)
        except Exception as exc:
            err_msg = f"{ch['channel_name']}: {exc}"
            logger.warning("Lỗi quét kênh %s", err_msg)
            errors.append(err_msg)

    status = "completed" if not errors else ("partial" if channels_ok > 0 else "failed")
    note = f"{source}" + (f" | Lỗi: {'; '.join(errors)[:200]}" if errors else "")
    db.log_scheduler_run_finish(
        run_id=run_id,
        channels_ok=channels_ok,
        videos_saved=videos_saved,
        status=status,
        note=note,
    )
    logger.info(
        "Hoàn tất chu kỳ quét: %d/%d kênh thành công (%d video snapshots).",
        channels_ok,
        len(channels),
        videos_saved,
    )
    new_alerts = 0
    try:
        new_alerts = check_and_record_outlier_alerts()
    except Exception as exc:
        logger.warning("Lỗi kiểm tra cảnh báo Outlier: %s", exc)
    return {
        "channels_total": len(channels),
        "channels_ok": channels_ok,
        "videos_saved": videos_saved,
        "new_alerts": new_alerts,
        "errors": errors,
    }


def _send_webhook_notification(settings: Dict, alerts: List[Dict]):
    webhook_url = (settings.get("webhook_url") or "").strip()
    if not webhook_url or not alerts:
        return
    lines = ["🔥 **Phát hiện video Outlier mới:**"]
    for a in alerts[:5]:
        lines.append(
            f"- **{a['outlier_score']:.2f}x** | {a['title']} ({a['channel_name']}) — {a['views']:,} views\n  {a['url']}"
        )
    if len(alerts) > 5:
        lines.append(f"...và {len(alerts) - 5} video khác trong Trạm Phân Tích YT.")
    text = "\n".join(lines)

    wtype = (settings.get("webhook_type") or "discord").lower()
    if wtype == "telegram":
        chat_id = (settings.get("telegram_chat_id") or "").strip()
        if not chat_id:
            return
        payload = json.dumps({"chat_id": chat_id, "text": text, "disable_web_page_preview": False}).encode("utf-8")
    else:
        payload = json.dumps({"content": text}).encode("utf-8")

    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "YT-Local-Analyzer/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def check_and_record_outlier_alerts() -> int:
    """Quét bảng video hiện tại, ghi cảnh báo Outlier mới và gửi webhook nếu đã cấu hình."""
    settings = db.get_alert_settings()
    if not settings.get("enabled", True):
        return 0
    threshold = float(settings.get("min_outlier", 3.0))
    raw_videos = db.get_videos_with_snapshots("ALL")
    df = analytics.build_analytics_dataframe(raw_videos)
    if df.empty:
        return 0

    hot = df[df["outlier_score"] >= threshold].sort_values(by="outlier_score", ascending=False).head(30)
    newly_added = []
    for _, row in hot.iterrows():
        is_new = db.record_outlier_alert(
            video_id=str(row["video_id"]),
            channel_id=str(row["channel_id"]),
            channel_name=str(row["channel_name"]),
            title=str(row["title"]),
            url=str(row["url"]),
            outlier_score=float(row["outlier_score"]),
            views=int(row["views"]),
            vph=float(row["vph"]),
        )
        if is_new:
            newly_added.append({
                "video_id": str(row["video_id"]),
                "channel_name": str(row["channel_name"]),
                "title": str(row["title"]),
                "url": str(row["url"]),
                "outlier_score": float(row["outlier_score"]),
                "views": int(row["views"]),
            })

    if newly_added and settings.get("webhook_url"):
        try:
            _send_webhook_notification(settings, newly_added)
        except Exception as exc:
            logger.warning("Gửi webhook cảnh báo thất bại: %s", exc)
    return len(newly_added)


class BackgroundScheduler:
    """Bộ lập lịch chạy ngầm (daemon thread) có thể bật/tắt trực tiếp từ Streamlit UI."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.interval_minutes: int = 60
        self.max_videos: int = 40
        self.is_scraping: bool = False
        self.next_run_at: Optional[datetime] = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def start(self, interval_minutes: int = 60, max_videos: int = 40, run_immediately: bool = False):
        with self._lock:
            self.interval_minutes = max(5, int(interval_minutes))
            self.max_videos = int(max_videos)
            if self.is_running:
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop,
                args=(run_immediately,),
                daemon=True,
                name="YTSnapshotScheduler",
            )
            self._thread.start()

    def stop(self):
        with self._lock:
            self._stop_event.set()
            self.next_run_at = None

    def update_config(self, interval_minutes: int, max_videos: int):
        with self._lock:
            self.interval_minutes = max(5, int(interval_minutes))
            self.max_videos = int(max_videos)

    def _loop(self, run_immediately: bool):
        first_iter = True
        while not self._stop_event.is_set():
            if not (first_iter and run_immediately):
                wait_seconds = self.interval_minutes * 60
                self.next_run_at = datetime.now(timezone.utc) + timedelta(seconds=wait_seconds)
                if self._stop_event.wait(timeout=wait_seconds):
                    break
            first_iter = False

            if self._stop_event.is_set():
                break

            self.is_scraping = True
            self.next_run_at = None
            try:
                run_scrape_cycle(
                    max_videos=self.max_videos,
                    source=f"auto-scheduler ({self.interval_minutes}m)",
                )
            except Exception as exc:
                logger.error("Lỗi ngoài dự kiến trong BackgroundScheduler: %s", exc)
            finally:
                self.is_scraping = False

    def get_status(self) -> Dict:
        return {
            "running": self.is_running,
            "is_scraping": self.is_scraping,
            "interval_minutes": self.interval_minutes,
            "max_videos": self.max_videos,
            "next_run_utc": (
                self.next_run_at.strftime("%Y-%m-%d %H:%M UTC")
                if self.next_run_at
                else None
            ),
        }


def main():
    parser = argparse.ArgumentParser(description="Auto-Scheduler cập nhật VPH cho Local YouTube Tracker")
    parser.add_argument("--interval", type=int, default=60, help="Chu kỳ quét tính bằng phút (mặc định: 60)")
    parser.add_argument("--max-videos", type=int, default=40, help="Số video gần nhất cần quét mỗi kênh (mặc định: 40)")
    parser.add_argument("--once", action="store_true", help="Chỉ chạy đúng 1 chu kỳ rồi thoát")
    args = parser.parse_args()

    interval_min = max(5, args.interval)
    logger.info(
        "Khởi động Auto-Scheduler CLI | Chu kỳ: %d phút | Max videos/kênh: %d",
        interval_min,
        args.max_videos,
    )

    while True:
        run_scrape_cycle(max_videos=args.max_videos, source="cli-scheduler")
        if args.once:
            break
        logger.info("Đang chờ %d phút đến lần quét tiếp theo... (Nhấn Ctrl+C để dừng)", interval_min)
        try:
            time.sleep(interval_min * 60)
        except KeyboardInterrupt:
            logger.info("Đã dừng Auto-Scheduler.")
            break


if __name__ == "__main__":
    main()
