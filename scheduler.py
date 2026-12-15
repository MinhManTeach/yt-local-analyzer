import argparse
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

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
    return {
        "channels_total": len(channels),
        "channels_ok": channels_ok,
        "videos_saved": videos_saved,
        "errors": errors,
    }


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
