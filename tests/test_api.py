import os
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    from fastapi.testclient import TestClient
    import database as db
    import server
    HAS_TESTCLIENT = True
except Exception:
    HAS_TESTCLIENT = False


@unittest.skipUnless(HAS_TESTCLIENT, "httpx/TestClient not installed")
class TestRoadmapApiEndpoints(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db_path = db.DB_PATH
        db.DB_PATH = os.path.join(self._tmp.name, "test_api.db")
        db.init_db()
        self.client = TestClient(server.app)

    def tearDown(self):
        db.DB_PATH = self._orig_db_path
        self._tmp.cleanup()

    def test_overview_returns_all_channels_and_unread_alerts(self):
        r = self.client.get("/api/overview?format_type=long")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("channels", data)
        self.assertIn("all_channels", data)
        self.assertIn("unread_alerts", data)

    def test_niche_profile_put_and_get(self):
        put_res = self.client.put(
            "/api/niche-profiles/UC_JP",
            json={
                "default_lang": "Tiếng Nhật",
                "tone_style": "Ngắn gọn",
                "audience": "Người yêu văn hóa Nhật",
                "forbidden_words": "",
                "notes": "Ưu tiên số liệu",
            },
        )
        self.assertEqual(put_res.status_code, 200)
        get_res = self.client.get("/api/niche-profiles/UC_JP")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["profile"]["default_lang"], "Tiếng Nhật")

    def test_idea_pipeline_status_accepts_all_stages(self):
        saved = db.insert_daily_ideas(
            [
                {
                    "title": "Video thử nghiệm pipeline",
                    "prediction": "High",
                    "score": 85,
                    "hook_angle": "Hook test",
                    "thumbnail_concept": "Thumb test",
                    "inspired_by": "Unit test",
                }
            ],
            model_name="test-model",
        )
        idea_id = saved[0]["id"]
        for stage in ("saved", "scripting", "editing", "published", "dismissed"):
            r = self.client.patch(f"/api/ideas/{idea_id}/status", json={"status": stage})
            self.assertEqual(r.status_code, 200, f"Stage {stage} failed: {r.text}")

    def test_exports_return_attachments(self):
        r_ov = self.client.get("/api/overview/export?format_type=ALL")
        self.assertEqual(r_ov.status_code, 200)
        self.assertIn("text/csv", r_ov.headers.get("content-type", ""))

        r_csv = self.client.get("/api/ideas/export?format=csv")
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("text/csv", r_csv.headers.get("content-type", ""))

        r_md = self.client.get("/api/ideas/export?format=md")
        self.assertEqual(r_md.status_code, 200)
        self.assertIn("text/markdown", r_md.headers.get("content-type", ""))

    def test_alerts_endpoints_roundtrip(self):
        r = self.client.get("/api/alerts")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["unread_count"], 0)

        r_cfg = self.client.put(
            "/api/alerts/settings",
            json={
                "min_outlier": 3.5,
                "webhook_url": "",
                "webhook_type": "discord",
                "telegram_chat_id": "",
                "enabled": True,
            },
        )
        self.assertEqual(r_cfg.status_code, 200)
        self.assertEqual(r_cfg.json()["settings"]["min_outlier"], 3.5)


if __name__ == "__main__":
    unittest.main()
