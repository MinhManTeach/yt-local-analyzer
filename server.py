import os
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai_analyzer
import analytics
import database as db
import scheduler
import scraper

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

bg_scheduler = scheduler.BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield
    bg_scheduler.stop()


app = FastAPI(
    title="vidIQ Local Studio — YouTube Outlier, VPH & Keyword Inspector",
    version="2.0.0",
    lifespan=lifespan,
)

os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ─── Request Schemas ──────────────────────────────────────────────────────────

class AddChannelRequest(BaseModel):
    channel_input: str
    max_videos: int = 40


class RefreshChannelsRequest(BaseModel):
    max_videos: int = 40


class SchedulerControlRequest(BaseModel):
    action: str  # "start" | "stop" | "update"
    interval_minutes: int = 60
    max_videos: int = 40


class KeywordInspectRequest(BaseModel):
    keyword: str
    max_results: int = 25
    force_refresh: bool = False


class HookAnalyzeRequest(BaseModel):
    video_id: str
    title: str
    channel_name: str
    outlier_score: float = 1.0
    languages: List[str] = ["vi", "en"]
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


class ThumbnailAnalyzeRequest(BaseModel):
    video_id: str
    thumbnail_url: str
    title: str
    channel_name: str
    outlier_score: float = 1.0
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


class GenerateIdeasRequest(BaseModel):
    niche_focus: str = ""
    output_lang: str = "Tiếng Việt"
    count: int = 8
    channel_id: str = "ALL"
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"


class UpdateIdeaStatusRequest(BaseModel):
    status: str  # "new" | "saved" | "dismissed"


class IdeaBlueprintRequest(BaseModel):
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


class VideoSpyInspectRequest(BaseModel):
    video_input: str
    force_refresh: bool = False


class VideoSpyBoostRequest(BaseModel):
    video_id: str
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


class ThumbnailABTestRequest(BaseModel):
    title_a: str
    image_a: str
    label_a: str = "Phương án A (Của bạn)"
    title_b: str
    image_b: str
    label_b: str = "Phương án B"
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"


def _resolve_api_key(provided_key: str) -> str:
    key = (provided_key or "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng nhập Gemini API Key ở nút 'Cấu hình AI' góc trên bên phải.",
        )
    return key


# ─── Frontend Entrypoint ──────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def serve_spa():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if not os.path.exists(index_path):
        raise HTTPException(status_code=404, detail="Chưa tìm thấy giao diện static/index.html")
    return FileResponse(index_path)


# ─── Dashboard & Competitor Outliers API ──────────────────────────────────────

@app.get("/api/overview")
def get_overview(
    channel_id: str = Query("ALL"),
    min_outlier: float = Query(0.0, ge=0.0),
    sort_by: str = Query("outlier"),  # "outlier" | "vph" | "views"
    search: str = Query(""),
):
    channels = db.get_all_channels()
    raw_videos = db.get_videos_with_snapshots(channel_id)
    df = analytics.build_analytics_dataframe(raw_videos)

    if df.empty:
        return {
            "channels": channels,
            "metrics": {
                "total_videos": 0,
                "max_outlier": 0.0,
                "max_vph": 0.0,
                "median_views": 0,
                "channel_count": len(channels),
            },
            "videos": [],
            "top_keywords": [],
            "scheduler": {
                **bg_scheduler.get_status(),
                "recent_runs": db.get_recent_scheduler_runs(limit=5),
            },
            "has_env_api_key": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        }

    kw_df = analytics.extract_top_keywords(df, min_outlier=max(1.2, min_outlier), top_n=15)
    top_keywords = [
        {"keyword": row["Từ khóa"], "count": int(row["Số lần xuất hiện"])}
        for _, row in kw_df.iterrows()
    ]

    filtered = df[df["outlier_score"] >= min_outlier].copy()
    if search.strip():
        q = search.strip().lower()
        filtered = filtered[
            filtered["title"].str.lower().str.contains(q, na=False)
            | filtered["channel_name"].str.lower().str.contains(q, na=False)
        ]

    if sort_by == "vph":
        filtered = filtered.sort_values(by=["vph", "outlier_score"], ascending=False)
    elif sort_by == "views":
        filtered = filtered.sort_values(by="views", ascending=False)
    else:
        filtered = filtered.sort_values(by="outlier_score", ascending=False)

    metrics = {
        "total_videos": int(len(filtered)),
        "max_outlier": round(float(filtered["outlier_score"].max()), 2) if not filtered.empty else 0.0,
        "max_vph": round(float(filtered["vph"].max()), 1) if not filtered.empty else 0.0,
        "median_views": int(filtered["channel_median"].median()) if not filtered.empty else 0,
        "channel_count": len(channels),
    }

    clean_df = filtered.where(filtered.notna(), None)
    videos_list = clean_df.to_dict(orient="records")

    return {
        "channels": channels,
        "metrics": metrics,
        "videos": videos_list,
        "top_keywords": top_keywords,
        "scheduler": {
            **bg_scheduler.get_status(),
            "recent_runs": db.get_recent_scheduler_runs(limit=5),
        },
        "has_env_api_key": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
    }


@app.post("/api/channels")
def add_channel(req: AddChannelRequest):
    if not req.channel_input.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập @handle hoặc URL kênh YouTube.")
    try:
        max_v = max(10, min(100, int(req.max_videos)))
        c_info, vids = scraper.fetch_channel_videos(req.channel_input.strip(), max_videos=max_v)
        db.upsert_channel(c_info["channel_id"], c_info["channel_name"], c_info["channel_url"])
        db.save_scraped_videos(c_info["channel_id"], vids)
        return {
            "ok": True,
            "channel": c_info,
            "videos_saved": len(vids),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không thể quét kênh: {exc}") from exc


@app.delete("/api/channels/{channel_id}")
def remove_channel(channel_id: str):
    db.delete_channel(channel_id)
    return {"ok": True}


@app.post("/api/channels/refresh")
def refresh_all_channels(req: RefreshChannelsRequest):
    max_v = max(10, min(100, int(req.max_videos)))
    summary = scheduler.run_scrape_cycle(max_videos=max_v, source="manual-web")
    return {"ok": True, "summary": summary}


# ─── Auto-Scheduler & VPH History API ─────────────────────────────────────────

@app.post("/api/scheduler")
def control_scheduler(req: SchedulerControlRequest):
    action = req.action.lower().strip()
    if action == "start":
        bg_scheduler.start(
            interval_minutes=req.interval_minutes,
            max_videos=req.max_videos,
            run_immediately=False,
        )
    elif action == "stop":
        bg_scheduler.stop()
    elif action == "update":
        bg_scheduler.update_config(req.interval_minutes, req.max_videos)
    else:
        raise HTTPException(status_code=400, detail="Action không hợp lệ.")

    return {
        **bg_scheduler.get_status(),
        "recent_runs": db.get_recent_scheduler_runs(limit=5),
    }


@app.get("/api/videos/{video_id}/history")
def get_video_vph_history(video_id: str):
    snaps = db.get_video_snapshots(video_id, limit=100)
    ts_df = analytics.build_vph_timeseries(snaps)
    points = []
    if not ts_df.empty:
        for _, row in ts_df.iterrows():
            points.append({
                "timestamp": row["Thời điểm (UTC)"],
                "views": int(row["Lượt xem"]),
                "vph": float(row["VPH (View/giờ)"]),
            })
    return {
        "video_id": video_id,
        "points": points,
    }


# ─── Keyword Inspector API (vidIQ Style) ──────────────────────────────────────

@app.get("/api/keywords/recent")
def list_recent_keywords():
    return {"items": db.get_recent_keyword_searches(limit=15)}


@app.post("/api/keywords/inspect")
def inspect_keyword(req: KeywordInspectRequest):
    kw = req.keyword.strip()
    if not kw:
        raise HTTPException(status_code=400, detail="Vui lòng nhập từ khóa cần nghiên cứu.")

    if not req.force_refresh:
        cached = db.get_cached_keyword_search(kw)
        if cached:
            return cached

    try:
        search_vids = scraper.search_youtube_keyword(kw, max_results=req.max_results)
        suggestions = scraper.fetch_youtube_autocomplete(kw, max_suggestions=12)
        report = analytics.build_keyword_inspector_report(kw, search_vids, suggestions)
        db.save_keyword_search(kw, report)
        report["from_cache"] = False
        return report
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi nghiên cứu từ khóa: {exc}") from exc


# ─── Gemini AI Coach & Thumbnail Vision API ───────────────────────────────────

@app.get("/api/ai/{video_id}")
def get_cached_ai(video_id: str):
    cached = db.get_ai_analysis(video_id)
    return {"cached": cached}


@app.post("/api/ai/hook")
def analyze_video_hook(req: HookAnalyzeRequest):
    cached = db.get_ai_analysis(req.video_id)
    if cached and cached.get("analysis_md") and not req.force_refresh:
        return {"cached": cached, "from_cache": True}

    api_key = _resolve_api_key(req.api_key)
    transcript_text: Optional[str] = cached.get("transcript") if (cached and not req.force_refresh) else None

    if not transcript_text:
        try:
            langs = tuple(req.languages) if req.languages else ("vi", "en")
            transcript_text = ai_analyzer.fetch_transcript(req.video_id, languages=langs)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Không lấy được phụ đề (Transcript) của video này: {exc}",
            ) from exc

    try:
        md_result = ai_analyzer.analyze_hook_and_suggest_titles(
            api_key=api_key,
            title=req.title,
            channel_name=req.channel_name,
            outlier_score=float(req.outlier_score),
            transcript_text=transcript_text,
            model_name=req.model_name,
        )
        db.save_hook_analysis(
            video_id=req.video_id,
            transcript=transcript_text,
            analysis_md=md_result,
            model_name=req.model_name,
        )
        return {"cached": db.get_ai_analysis(req.video_id), "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi gọi Gemini API: {exc}") from exc


@app.post("/api/ai/thumbnail")
def analyze_video_thumbnail(req: ThumbnailAnalyzeRequest):
    cached = db.get_ai_analysis(req.video_id)
    if cached and cached.get("thumbnail_md") and not req.force_refresh:
        return {"cached": cached, "from_cache": True}

    api_key = _resolve_api_key(req.api_key)
    try:
        thumb_md = ai_analyzer.analyze_thumbnail_ctr(
            api_key=api_key,
            thumbnail_url=req.thumbnail_url,
            title=req.title,
            channel_name=req.channel_name,
            outlier_score=float(req.outlier_score),
            model_name=req.model_name,
        )
        db.save_thumbnail_analysis(
            video_id=req.video_id,
            thumbnail_md=thumb_md,
            model_name=req.model_name,
        )
        return {"cached": db.get_ai_analysis(req.video_id), "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi chấm điểm Thumbnail: {exc}") from exc


# ─── Daily Ideas & SEO Script Blueprint API (vidIQ Style) ─────────────────────

@app.get("/api/ideas")
def list_daily_ideas(status: str = Query("all")):
    all_items = db.get_daily_ideas(status="all", limit=150)
    counts = {
        "new": sum(1 for x in all_items if x["status"] == "new"),
        "saved": sum(1 for x in all_items if x["status"] == "saved"),
        "dismissed": sum(1 for x in all_items if x["status"] == "dismissed"),
    }
    if status != "all":
        filtered = [x for x in all_items if x["status"] == status]
    else:
        filtered = all_items
    return {"items": filtered, "counts": counts}


@app.post("/api/ideas/generate")
def generate_new_daily_ideas(req: GenerateIdeasRequest):
    api_key = _resolve_api_key(req.api_key)

    raw_videos = db.get_videos_with_snapshots(req.channel_id)
    df = analytics.build_analytics_dataframe(raw_videos)

    outlier_videos = []
    top_kws = []
    if not df.empty:
        top_df = df.head(12).where(df.notna(), None)
        outlier_videos = top_df.to_dict(orient="records")
        kw_df = analytics.extract_top_keywords(df, min_outlier=1.3, top_n=12)
        top_kws = [str(r["Từ khóa"]) for _, r in kw_df.iterrows()]

    recent_searches = db.get_recent_keyword_searches(limit=6)
    for rs in recent_searches:
        kw_disp = rs["keyword_display"]
        if kw_disp not in top_kws:
            top_kws.append(kw_disp)

    count = max(4, min(12, int(req.count)))
    try:
        generated = ai_analyzer.generate_daily_ideas(
            api_key=api_key,
            outlier_videos=outlier_videos,
            top_keywords=top_kws,
            niche_focus=req.niche_focus,
            output_lang=req.output_lang,
            count=count,
            model_name=req.model_name,
        )
        saved_rows = db.insert_daily_ideas(generated, model_name=req.model_name)
        return {"ok": True, "generated": saved_rows}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tạo Daily Ideas: {exc}") from exc


@app.patch("/api/ideas/{idea_id}/status")
def change_daily_idea_status(idea_id: int, req: UpdateIdeaStatusRequest):
    st_val = req.status.strip().lower()
    if st_val not in {"new", "saved", "dismissed"}:
        raise HTTPException(status_code=400, detail="Trạng thái không hợp lệ.")
    db.update_daily_idea_status(idea_id, st_val)
    return {"ok": True}


@app.delete("/api/ideas/{idea_id}")
def remove_daily_idea(idea_id: int):
    db.delete_daily_idea(idea_id)
    return {"ok": True}


@app.post("/api/ideas/{idea_id}/blueprint")
def create_or_get_idea_blueprint(idea_id: int, req: IdeaBlueprintRequest):
    idea = db.get_daily_idea_by_id(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="Không tìm thấy ý tưởng này.")

    if idea.get("blueprint_md") and not req.force_refresh:
        return {"idea": idea, "from_cache": True}

    api_key = _resolve_api_key(req.api_key)
    try:
        blueprint_md, seo_tags = ai_analyzer.generate_idea_blueprint(
            api_key=api_key,
            title=idea["title"],
            hook_angle=idea.get("hook_angle") or "",
            thumbnail_concept=idea.get("thumbnail_concept") or "",
            model_name=req.model_name,
        )
        db.save_daily_idea_blueprint(
            idea_id=idea_id,
            blueprint_md=blueprint_md,
            seo_tags=seo_tags,
            model_name=req.model_name,
        )
        return {"idea": db.get_daily_idea_by_id(idea_id), "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tạo Kịch bản & SEO: {exc}") from exc


# ─── Video Deep Spy & SEO Scorecard API (vidIQ Extension Style) ───────────────

@app.get("/api/spy/recent")
def list_recent_spied_videos():
    return {"items": db.get_recent_video_seo_audits(limit=12)}


@app.post("/api/spy/inspect")
def inspect_video_seo(req: VideoSpyInspectRequest):
    try:
        vid_id = scraper.extract_video_id(req.video_input)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not req.force_refresh:
        cached = db.get_cached_video_seo_audit(vid_id)
        if cached:
            return cached

    try:
        meta = scraper.fetch_video_deep_metadata(vid_id)
        scorecard = analytics.build_video_seo_scorecard(meta)
        db.save_video_seo_audit(scorecard)
        result = db.get_cached_video_seo_audit(vid_id) or scorecard
        result["from_cache"] = False
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi bóc tách metadata video: {exc}") from exc


@app.post("/api/spy/boost")
def boost_video_seo_with_ai(req: VideoSpyBoostRequest):
    cached = db.get_cached_video_seo_audit(req.video_id)
    if not cached:
        raise HTTPException(status_code=404, detail="Hãy bấm 'Soi Video' trước khi chạy AI SEO Boost.")

    if cached.get("ai_boost") and not req.force_refresh:
        return {"ai_boost": cached["ai_boost"], "from_cache": True}

    api_key = _resolve_api_key(req.api_key)
    try:
        boost_data = ai_analyzer.optimize_video_seo_pack(
            api_key=api_key,
            scorecard=cached,
            model_name=req.model_name,
        )
        db.save_video_seo_boost(req.video_id, boost_data)
        return {"ai_boost": boost_data, "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi chạy AI SEO Boost: {exc}") from exc


# ─── Thumbnail Preview & A/B Vision Battle API ────────────────────────────────

@app.post("/api/ab-test/evaluate")
def evaluate_thumbnail_ab_battle(req: ThumbnailABTestRequest):
    api_key = _resolve_api_key(req.api_key)
    if not req.image_a.strip() or not req.image_b.strip():
        raise HTTPException(
            status_code=400,
            detail="Vui lòng cung cấp đủ 2 ảnh bìa (Phương án A và Phương án B hoặc chọn 1 video đối thủ để so sánh).",
        )
    try:
        result = ai_analyzer.compare_thumbnails_ab(
            api_key=api_key,
            title_a=req.title_a.strip() or "Video dự kiến",
            image_a_source=req.image_a.strip(),
            label_a=req.label_a.strip() or "Phương án A",
            title_b=req.title_b.strip() or "Phương án đối chiếu",
            image_b_source=req.image_b.strip(),
            label_b=req.label_b.strip() or "Phương án B",
            model_name=req.model_name,
        )
        return {"ok": True, "result": result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi chấm điểm so sánh 2 ảnh bìa: {exc}") from exc


# ─── Channel Audit API (Kiểm Toán Kênh Đối Thủ) ──────────────────────────────

@app.get("/api/audit")
def get_channel_audit(channel_id: str = Query("ALL")):
    raw_videos = db.get_videos_with_snapshots(channel_id)
    df = analytics.build_analytics_dataframe(raw_videos)
    report = analytics.build_channel_audit_report(df)
    return report


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
