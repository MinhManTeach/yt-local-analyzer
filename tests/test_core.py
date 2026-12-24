import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import analytics
import database as db


class TestAnalyticsFormatSeparation(unittest.TestCase):
    def _sample_videos(self):
        now = datetime.now(timezone.utc).isoformat()
        return [
            {
                "video_id": "s1",
                "channel_id": "ch1",
                "channel_name": "Kenh A",
                "title": "Short 1",
                "duration": 45,
                "url": "https://youtu.be/s1",
                "thumbnail": "",
                "snapshots": [{"view_count": 1000, "scraped_at": now}],
            },
            {
                "video_id": "s2",
                "channel_id": "ch1",
                "channel_name": "Kenh A",
                "title": "Short 2",
                "duration": 55,
                "url": "https://youtu.be/s2",
                "thumbnail": "",
                "snapshots": [{"view_count": 3000, "scraped_at": now}],
            },
            {
                "video_id": "l1",
                "channel_id": "ch1",
                "channel_name": "Kenh A",
                "title": "Long 1",
                "duration": 600,
                "url": "https://youtu.be/l1",
                "thumbnail": "",
                "snapshots": [{"view_count": 10000, "scraped_at": now}],
            },
            {
                "video_id": "l2",
                "channel_id": "ch1",
                "channel_name": "Kenh A",
                "title": "Long 2",
                "duration": 900,
                "url": "https://youtu.be/l2",
                "thumbnail": "",
                "snapshots": [{"view_count": 30000, "scraped_at": now}],
            },
        ]

    def test_shorts_filter_computes_own_median(self):
        df = analytics.build_analytics_dataframe(self._sample_videos(), format_type="shorts")
        self.assertEqual(len(df), 2)
        self.assertTrue(df["is_short"].all())
        self.assertEqual(float(df["channel_median"].iloc[0]), 2000.0)
        self.assertEqual(float(df.iloc[0]["outlier_score"]), 1.5)

    def test_long_filter_computes_own_median(self):
        df = analytics.build_analytics_dataframe(self._sample_videos(), format_type="long")
        self.assertEqual(len(df), 2)
        self.assertFalse(df["is_short"].any())
        self.assertEqual(float(df["channel_median"].iloc[0]), 20000.0)
        self.assertEqual(float(df.iloc[0]["outlier_score"]), 1.5)

    def test_all_format_includes_both(self):
        df = analytics.build_analytics_dataframe(self._sample_videos(), format_type="ALL")
        self.assertEqual(len(df), 4)


class TestDatabaseEnhancements(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db_path = db.DB_PATH
        db.DB_PATH = os.path.join(self._tmp.name, "test_tracker.db")
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self._orig_db_path
        self._tmp.cleanup()

    def test_niche_profile_upsert_and_read(self):
        saved = db.upsert_niche_profile(
            niche_id="UC_TEST",
            default_lang="Tiếng Nhật",
            tone_style="Kể chuyện kịch tính",
            audience="Người thích lịch sử Nhật",
            forbidden_words="clickbait",
            notes="Mở đầu bằng câu hỏi",
        )
        self.assertEqual(saved["default_lang"], "Tiếng Nhật")
        loaded = db.get_niche_profile("UC_TEST")
        self.assertEqual(loaded["tone_style"], "Kể chuyện kịch tính")
        self.assertEqual(len(db.get_all_niche_profiles()), 1)

    def test_outlier_alert_dedup_and_read(self):
        first = db.record_outlier_alert(
            video_id="vid1",
            channel_id="ch1",
            channel_name="Kenh A",
            title="Boom Video",
            url="https://youtu.be/vid1",
            outlier_score=4.2,
            views=100000,
            vph=500.0,
        )
        second = db.record_outlier_alert(
            video_id="vid1",
            channel_id="ch1",
            channel_name="Kenh A",
            title="Boom Video",
            url="https://youtu.be/vid1",
            outlier_score=4.5,
            views=110000,
            vph=520.0,
        )
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(db.count_unread_outlier_alerts(), 1)
        alerts = db.get_outlier_alerts(unread_only=True)
        db.mark_outlier_alert_read(alerts[0]["id"])
        self.assertEqual(db.count_unread_outlier_alerts(), 0)

    def test_alert_settings_roundtrip(self):
        saved = db.save_alert_settings(
            min_outlier=4.0,
            webhook_url="https://discord.com/api/webhooks/test",
            webhook_type="discord",
            enabled=True,
        )
        self.assertEqual(saved["min_outlier"], 4.0)
        self.assertEqual(saved["webhook_type"], "discord")

    def test_packaging_change_detection(self):
        db.upsert_channel("ch1", "Kenh A", "https://youtube.com/@a")
        db.save_scraped_videos("ch1", [{
            "video_id": "v100",
            "title": "Old Title",
            "view_count": 5000,
            "url": "https://youtu.be/v100",
            "thumbnail": "https://img/old.jpg",
        }])
        db.save_scraped_videos("ch1", [{
            "video_id": "v100",
            "title": "New Viral Title",
            "view_count": 12000,
            "url": "https://youtu.be/v100",
            "thumbnail": "https://img/new.jpg",
        }])
        changes = db.get_packaging_changes(video_id="v100")
        self.assertEqual(len(changes), 2)
        fields = {c["field_type"] for c in changes}
        self.assertEqual(fields, {"title", "thumbnail"})


class TestFormulasAndDuplicates(unittest.TestCase):
    def test_winning_title_formulas(self):
        now = datetime.now(timezone.utc).isoformat()
        df = analytics.build_analytics_dataframe([
            {
                "video_id": "f1",
                "channel_id": "ch1",
                "channel_name": "A",
                "title": "Tại sao 5 bí mật này thay đổi tất cả?",
                "duration": 600,
                "url": "https://youtu.be/f1",
                "thumbnail": "",
                "snapshots": [{"view_count": 30000, "scraped_at": now}],
            },
            {
                "video_id": "f2",
                "channel_id": "ch1",
                "channel_name": "A",
                "title": "Video thường",
                "duration": 600,
                "url": "https://youtu.be/f2",
                "thumbnail": "",
                "snapshots": [{"view_count": 10000, "scraped_at": now}],
            },
        ])
        formulas = analytics.extract_winning_title_formulas(df, min_outlier=1.2)
        self.assertTrue(len(formulas) >= 2)
        self.assertEqual(formulas[0]["count"], 1)

    def test_find_duplicate_my_videos(self):
        my_vids = [
            {"video_id": "m1", "title": "Giải mã bí ẩn hố đen vũ trụ", "url": "https://youtu.be/m1", "view_count": 1200},
            {"video_id": "m2", "title": "Cách nấu phở bò Hà Nội", "url": "https://youtu.be/m2", "view_count": 5000},
        ]
        matches = analytics.find_duplicate_my_videos("Bí ẩn hố đen trong vũ trụ", my_vids)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["video_id"], "m1")


if __name__ == "__main__":
    unittest.main()
