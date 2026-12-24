import csv
import io
import json
import os
import secrets
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai_analyzer
import analytics
import database as db
import google_auth
import scheduler
import scraper
import yt_skill_standards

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

@app.middleware("http")
async def disable_browser_cache(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store, must-revalidate"
    return response


os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ─── Request Schemas ──────────────────────────────────────────────────────────

class DiscoverModelsRequest(BaseModel):
    api_key: str = ""


class AddChannelRequest(BaseModel):
    channel_input: str
    max_videos: int = 40
    owner_my_channel_id: str = ""


class UpdateChannelOwnerRequest(BaseModel):
    owner_my_channel_id: str = ""


class AutoGroupChannelsRequest(BaseModel):
    reclassify_all: bool = False
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"


class DiscoverChannelsRequest(BaseModel):
    niche: str
    max_results: int = 25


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


class RisingKeywordsRequest(BaseModel):
    seed: str
    max_candidates: int = 10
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


class GoogleOAuthConfigRequest(BaseModel):
    client_id: str = ""
    client_secret: str = ""
    client_secret_json: str = ""


class SelectMyChannelRequest(BaseModel):
    channel_id: str
    max_videos: int = 50


class SyncMyChannelRequest(BaseModel):
    my_channel_id: Optional[str] = None
    max_videos: int = 50


class OptimizeMyChannelRequest(BaseModel):
    competitor_channel_id: str = "ALL"
    my_channel_id: Optional[str] = None
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


class DiagnoseVideoRequest(BaseModel):
    video_id: str
    my_channel_id: Optional[str] = None
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


class ListModelsRequest(BaseModel):
    api_key: str = ""


class AiDiscoverCompetitorsRequest(BaseModel):
    my_channel_id: Optional[str] = None
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"


class OptimizeSingleMyVideoRequest(BaseModel):
    video_id: str
    competitor_channel_id: str = "ALL"
    my_channel_id: Optional[str] = None
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"
    force_refresh: bool = False


def _resolve_api_key(provided_key: str) -> str:
    key = (provided_key or "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng nhập Gemini API Key ở nút 'Cấu hình AI' góc trên bên phải.",
        )
    return key


@app.post("/api/ai/models")
def list_gemini_models(req: ListModelsRequest):
    """Liệt kê toàn bộ model Gemini mà API key này gọi được (hỗ trợ generateContent)."""
    from google import genai

    api_key = _resolve_api_key(req.api_key)
    try:
        client = genai.Client(api_key=api_key)
        items = []
        for m in client.models.list():
            actions = getattr(m, "supported_actions", None) or []
            if actions and "generateContent" not in actions:
                continue
            name = (getattr(m, "name", "") or "").replace("models/", "")
            if not name:
                continue
            items.append({
                "name": name,
                "display_name": getattr(m, "display_name", None) or name,
            })
        items.sort(key=lambda x: x["name"], reverse=True)
        return {"ok": True, "models": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không lấy được danh sách model (kiểm tra API Key): {exc}") from exc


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
    owner_my_channel_id: str = Query("ALL"),
    format_type: str = Query("ALL"),  # "ALL" | "long" | "shorts"
):
    channels = db.get_all_channels(owner_my_channel_id=owner_my_channel_id)
    all_channels = channels if (not owner_my_channel_id or owner_my_channel_id == "ALL") else db.get_all_channels()
    raw_videos = db.get_videos_with_snapshots(channel_id, owner_my_channel_id=owner_my_channel_id)
    df = analytics.build_analytics_dataframe(raw_videos, format_type=format_type)
    unread_alerts = db.count_unread_outlier_alerts()

    if df.empty:
        return {
            "channels": channels,
            "all_channels": all_channels,
            "unread_alerts": unread_alerts,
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
        "all_channels": all_channels,
        "unread_alerts": unread_alerts,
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
        owner_id = (req.owner_my_channel_id or "").strip() or (db.get_app_setting("selected_my_channel_id") or "")
        db.upsert_channel(
            c_info["channel_id"],
            c_info["channel_name"],
            c_info["channel_url"],
            owner_my_channel_id=owner_id,
        )
        db.save_scraped_videos(c_info["channel_id"], vids)
        return {
            "ok": True,
            "channel": c_info,
            "videos_saved": len(vids),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không thể quét kênh: {exc}") from exc


@app.post("/api/channels/discover")
def discover_channels_by_niche(req: DiscoverChannelsRequest):
    niche = (req.niche or "").strip()
    if not niche:
        raise HTTPException(status_code=400, detail="Vui lòng nhập từ khóa hoặc ngách chủ đề.")
    auth = db.get_google_auth()
    exclude_cid = (auth.get("selected_channel_id") or "") if auth else ""
    existing_ids = {c["channel_id"] for c in db.get_all_channels()}
    try:
        items = scraper.discover_competitor_channels(
            niche_query=niche,
            max_results=max(10, min(40, int(req.max_results))),
            exclude_channel_id=exclude_cid,
        )
        for item in items:
            item["already_added"] = item["channel_id"] in existing_ids
        return {"ok": True, "niche": niche, "channels": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tìm kênh theo ngách: {exc}") from exc


@app.patch("/api/channels/{channel_id}/owner")
def set_competitor_owner(channel_id: str, req: UpdateChannelOwnerRequest):
    db.update_channel_owner(channel_id, req.owner_my_channel_id)
    return {"ok": True}


@app.post("/api/channels/auto-group")
def auto_group_competitors_by_topic(req: AutoGroupChannelsRequest):
    my_chs = db.get_my_channels()
    all_comps = db.get_all_channels()
    if not my_chs or not all_comps:
        return {"ok": True, "updated": 0, "method": "none"}

    targets = (
        all_comps
        if req.reclassify_all
        else [c for c in all_comps if not (c.get("owner_my_channel_id") or "").strip()]
    )
    if not targets:
        return {"ok": True, "updated": 0, "method": "none"}

    my_profiles = []
    for mc in my_chs:
        _, raw = db.get_my_channel_videos_for_analytics(mc["channel_id"])
        txt = (mc.get("description") or "") + " " + " ".join(v.get("title", "") for v in raw[:15])
        my_profiles.append({"channel_id": mc["channel_id"], "title": mc["title"], "text": txt})

    comp_titles = db.get_competitor_sample_titles()
    comp_profiles = [
        {
            "channel_id": c["channel_id"],
            "channel_name": c["channel_name"],
            "text": " ".join(comp_titles.get(c["channel_id"], [])),
        }
        for c in targets
    ]

    api_key = (req.api_key or "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
    method = "keyword"
    mapping: dict[str, str] = {}
    if api_key:
        try:
            mapping = ai_analyzer.auto_group_competitors_with_ai(
                api_key=api_key,
                my_channels_profiles=my_profiles,
                competitors_profiles=comp_profiles,
                model_name=req.model_name,
            )
            if mapping:
                method = "ai"
        except Exception:
            mapping = {}

    if not mapping:
        mapping = analytics.match_competitors_to_my_channels(my_profiles, comp_profiles)
        method = "keyword"

    updated = 0
    for comp_id, my_id in mapping.items():
        if my_id:
            db.update_channel_owner(comp_id, my_id)
            updated += 1
    return {"ok": True, "updated": updated, "method": method}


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


# ─── Tìm Từ Khóa Đang Xu Hướng Tăng ──────────────────────────────────────────

@app.get("/api/trends/recent")
def list_recent_trend_scans():
    return {"items": db.get_recent_trend_scans(limit=12)}


def _scan_keyword_trend(keyword: str) -> Dict:
    recent = scraper.search_youtube_with_dates(keyword, max_results=15, upload_filter="month")
    relevance = scraper.search_youtube_with_dates(keyword, max_results=15)
    previous = db.get_previous_trend_point(keyword)
    item = analytics.score_keyword_trend(keyword, recent, relevance, previous)
    item["_recent_videos"] = recent
    return item


@app.post("/api/trends/rising")
def find_rising_keywords(req: RisingKeywordsRequest):
    seed = req.seed.strip()
    if not seed:
        raise HTTPException(status_code=400, detail="Vui lòng nhập chủ đề gốc cần tìm từ khóa đang lên.")

    if not req.force_refresh:
        cached = db.get_cached_trend_scan(seed)
        if cached:
            return cached

    max_candidates = max(3, min(16, int(req.max_candidates)))
    suggestions = scraper.fetch_youtube_autocomplete(seed, max_suggestions=max_candidates)
    candidates = [seed] + [s for s in suggestions if s.strip().lower() != seed.lower()]
    candidates = list(dict.fromkeys(c.strip() for c in candidates if c.strip()))[: max_candidates + 1]

    results, failed = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_scan_keyword_trend, kw): kw for kw in candidates}
        for fut in as_completed(futures):
            try:
                results.append(fut.result())
            except Exception:
                failed.append(futures[fut])

    if not results:
        raise HTTPException(status_code=502, detail="Không quét được dữ liệu YouTube. Vui lòng thử lại sau.")

    seed_item = next((r for r in results if r["keyword"].lower() == seed.lower()), None)
    emerging = analytics.extract_emerging_terms(
        seed,
        seed_item["_recent_videos"] if seed_item else [],
        exclude=candidates,
    )
    for r in results:
        r.pop("_recent_videos", None)
    results.sort(key=lambda r: r["trend_score"], reverse=True)

    report = {
        "seed": seed,
        "keywords": results,
        "emerging_terms": emerging,
        "failed": failed,
    }
    report["scanned_at"] = db.save_trend_scan(seed, report)
    report["from_cache"] = False
    return report


# ─── Gemini AI Coach & Thumbnail Vision API ───────────────────────────────────

@app.get("/api/ai/models")
def get_default_ai_models():
    return {"models": ai_analyzer.DEFAULT_MODEL_CATALOG}


@app.post("/api/ai/models/discover")
def discover_google_ai_models(req: DiscoverModelsRequest):
    api_key = _resolve_api_key(req.api_key)
    try:
        models = ai_analyzer.list_google_models(api_key)
        if not models:
            models = ai_analyzer.DEFAULT_MODEL_CATALOG
        return {
            "ok": True,
            "count": len(models),
            "models": models,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Không thể kết nối Google AI với mã khóa này: {exc}",
        ) from exc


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
    allowed = {"new", "saved", "scripting", "editing", "published", "dismissed"}
    if st_val not in allowed:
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
def get_channel_audit(
    channel_id: str = Query("ALL"),
    owner_my_channel_id: str = Query("ALL"),
):
    raw_videos = db.get_videos_with_snapshots(channel_id, owner_my_channel_id=owner_my_channel_id)
    df = analytics.build_analytics_dataframe(raw_videos)
    report = analytics.build_channel_audit_report(df)
    return report


# ─── Google OAuth & My YouTube Channel Optimization API ───────────────────────

_OAUTH_STATES: dict[str, float] = {}


def _cleanup_oauth_states():
    cutoff = time.time() - 600
    expired = [k for k, ts in _OAUTH_STATES.items() if ts < cutoff]
    for k in expired:
        _OAUTH_STATES.pop(k, None)


def _get_redirect_uri(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/auth/google/callback"


@app.get("/api/auth/google/status")
def get_google_auth_status():
    cfg = google_auth.get_oauth_config()
    auth = db.get_google_auth()
    accounts = db.get_google_accounts()
    account_emails = {a["email"] for a in accounts}
    channels = db.get_my_channels()
    for c in channels:
        c["has_live_token"] = bool(c.get("google_email") and c["google_email"] in account_emails)

    selected_id = (
        db.get_app_setting("selected_my_channel_id")
        or (auth.get("selected_channel_id") if auth else None)
    )
    if not selected_id or not any(c["channel_id"] == selected_id for c in channels):
        selected_id = channels[0]["channel_id"] if channels else None
        if selected_id:
            db.set_selected_my_channel(selected_id)

    selected_channel = next((c for c in channels if c["channel_id"] == selected_id), None)
    active_email = (
        selected_channel.get("google_email")
        if selected_channel and selected_channel.get("google_email") in account_emails
        else (auth.get("email") if auth else (accounts[0]["email"] if accounts else None))
    )
    active_account = next((a for a in accounts if a["email"] == active_email), None)
    cid = cfg["client_id"]
    masked_cid = f"{cid[:12]}...{cid[-14:]}" if len(cid) > 30 else cid

    return {
        "has_oauth_config": cfg["configured"],
        "client_id_masked": masked_cid,
        "signed_in": bool(accounts) or bool(auth and auth.get("access_token")),
        "user": active_account or (
            {
                "email": auth.get("email"),
                "name": auth.get("name"),
                "picture": auth.get("picture"),
            }
            if auth
            else None
        ),
        "accounts": accounts,
        "channels": channels,
        "selected_channel_id": selected_id,
        "selected_channel": selected_channel,
    }


@app.post("/api/auth/google/config")
def save_google_oauth_config(req: GoogleOAuthConfigRequest):
    raw_json = (req.client_secret_json or "").strip()
    if raw_json:
        try:
            client_id, client_secret = google_auth.parse_client_secret_json(raw_json)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"File JSON không hợp lệ: {exc}") from exc
    else:
        client_id = (req.client_id or "").strip()
        client_secret = (req.client_secret or "").strip()
        if not client_id or not client_secret:
            raise HTTPException(
                status_code=400,
                detail="Vui lòng nhập đủ Google Client ID và Client Secret (hoặc dán file client_secret.json).",
            )

    db.set_app_setting("google_client_id", client_id)
    db.set_app_setting("google_client_secret", client_secret)
    return {"ok": True}


@app.get("/api/auth/google/url")
def get_google_login_url(request: Request):
    cfg = google_auth.get_oauth_config()
    if not cfg["configured"]:
        raise HTTPException(
            status_code=400,
            detail="Chưa cấu hình Google OAuth Client ID / Client Secret.",
        )
    _cleanup_oauth_states()
    state = secrets.token_urlsafe(24)
    _OAUTH_STATES[state] = time.time()
    redirect_uri = _get_redirect_uri(request)
    auth_url = google_auth.build_auth_url(redirect_uri=redirect_uri, state=state)
    return {"auth_url": auth_url, "redirect_uri": redirect_uri}


@app.get("/api/auth/google/callback", include_in_schema=False)
def google_auth_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    if error:
        msg = urllib.parse.quote(f"Google từ chối đăng nhập: {error}")
        return RedirectResponse(url=f"/?view=my-channel&auth_error={msg}")

    if not code or not state or state not in _OAUTH_STATES:
        msg = urllib.parse.quote("Phiên đăng nhập OAuth không hợp lệ hoặc đã hết hạn.")
        return RedirectResponse(url=f"/?view=my-channel&auth_error={msg}")

    _OAUTH_STATES.pop(state, None)
    redirect_uri = _get_redirect_uri(request)

    try:
        tokens = google_auth.exchange_code_for_tokens(code=code, redirect_uri=redirect_uri)
        access_token = tokens.get("access_token")
        if not access_token:
            raise RuntimeError("Không nhận được access_token từ Google.")
        refresh_token = tokens.get("refresh_token")
        expires_at = google_auth.compute_expires_at(tokens.get("expires_in"))

        userinfo = google_auth.fetch_google_userinfo(access_token)
        channels = google_auth.fetch_my_youtube_channels(access_token)

        default_cid = channels[0]["channel_id"] if channels else None
        db.save_google_auth(
            google_sub=userinfo.get("id", ""),
            email=userinfo.get("email", ""),
            name=userinfo.get("name", ""),
            picture=userinfo.get("picture", ""),
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            selected_channel_id=default_cid,
        )
        db.save_my_channels(channels, google_email=userinfo.get("email", ""))

        if default_cid:
            sel = channels[0]
            if sel.get("uploads_playlist_id"):
                vids = google_auth.fetch_channel_videos_youtube_api(
                    access_token=access_token,
                    uploads_playlist_id=sel["uploads_playlist_id"],
                    max_videos=50,
                )
                db.save_my_channel_videos(default_cid, vids)

        return RedirectResponse(url="/?view=my-channel&auth_ok=1")
    except Exception as exc:
        msg = urllib.parse.quote(str(exc)[:220])
        return RedirectResponse(url=f"/?view=my-channel&auth_error={msg}")


@app.post("/api/auth/google/logout")
def google_logout():
    db.clear_google_auth()
    return {"ok": True}


@app.delete("/api/auth/google/accounts/{email}")
def disconnect_google_account(email: str, delete_data: bool = Query(False)):
    db.remove_google_account(email, delete_channels=delete_data)
    return {"ok": True}


@app.post("/api/my-channel/select")
def select_my_youtube_channel(req: SelectMyChannelRequest):
    ch = db.get_my_channel_by_id(req.channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh này trong tài khoản Google.")
    db.set_selected_my_channel(req.channel_id)

    synced_count = 0
    owner_email = (ch.get("google_email") or "").strip() or None
    if ch.get("uploads_playlist_id"):
        try:
            token = google_auth.get_valid_access_token(google_email=owner_email)
            vids = google_auth.fetch_channel_videos_youtube_api(
                access_token=token,
                uploads_playlist_id=ch["uploads_playlist_id"],
                max_videos=max(10, min(100, int(req.max_videos))),
            )
            db.save_my_channel_videos(req.channel_id, vids)
            synced_count = len(vids)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Đã chọn kênh nhưng lỗi đồng bộ video: {exc}") from exc

    return {"ok": True, "channel_id": req.channel_id, "videos_synced": synced_count}


@app.post("/api/my-channel/sync")
def sync_my_youtube_channel(req: SyncMyChannelRequest):
    auth = db.get_google_auth()
    cid = (
        (req.my_channel_id or "").strip()
        or db.get_app_setting("selected_my_channel_id")
        or (auth.get("selected_channel_id") if auth else None)
    )
    if not cid:
        raise HTTPException(status_code=400, detail="Vui lòng đăng nhập Google và chọn kênh YouTube trước.")

    ch = db.get_my_channel_by_id(cid)
    if not ch:
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh đã chọn.")

    owner_email = (ch.get("google_email") or "").strip() or (auth.get("email") if auth else None)
    try:
        token = google_auth.get_valid_access_token(google_email=owner_email)
        fresh_channels = google_auth.fetch_my_youtube_channels(token)
        if fresh_channels:
            db.save_my_channels(fresh_channels, google_email=owner_email or "")
        ch = db.get_my_channel_by_id(cid) or ch

        vids = []
        if ch.get("uploads_playlist_id"):
            vids = google_auth.fetch_channel_videos_youtube_api(
                access_token=token,
                uploads_playlist_id=ch["uploads_playlist_id"],
                max_videos=max(10, min(100, int(req.max_videos))),
            )
            db.save_my_channel_videos(cid, vids)
        return {"ok": True, "channel": db.get_my_channel_by_id(cid), "videos_synced": len(vids)}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi đồng bộ dữ liệu kênh: {exc}") from exc


@app.post("/api/my-channel/sync-all")
def sync_all_connected_channels(req: SyncMyChannelRequest):
    accounts = db.get_google_accounts()
    if not accounts:
        raise HTTPException(status_code=400, detail="Chưa có tài khoản Google nào được kết nối.")

    synced_channels = 0
    total_videos = 0
    errors = []
    max_v = max(10, min(100, int(req.max_videos)))

    for acc in accounts:
        email = acc["email"]
        try:
            token = google_auth.get_valid_access_token(google_email=email)
            chs = google_auth.fetch_my_youtube_channels(token)
            if chs:
                db.save_my_channels(chs, google_email=email)
            for ch in chs:
                if ch.get("uploads_playlist_id"):
                    vids = google_auth.fetch_channel_videos_youtube_api(
                        access_token=token,
                        uploads_playlist_id=ch["uploads_playlist_id"],
                        max_videos=max_v,
                    )
                    db.save_my_channel_videos(ch["channel_id"], vids)
                    synced_channels += 1
                    total_videos += len(vids)
        except Exception as exc:
            errors.append(f"{email}: {exc}")

    return {
        "ok": True,
        "synced_channels": synced_channels,
        "total_videos": total_videos,
        "errors": errors,
    }


def _build_comparison_for_selected(competitor_channel_id: str = "ALL", my_channel_id: Optional[str] = None):
    auth = db.get_google_auth()
    my_cid = (my_channel_id or "").strip() or (auth.get("selected_channel_id") if auth else None)
    if not my_cid:
        saved = db.get_my_channels()
        my_cid = saved[0]["channel_id"] if saved else None
    if not my_cid:
        raise HTTPException(status_code=400, detail="Chưa có kênh YouTube nào được đồng bộ.")

    my_channel = db.get_my_channel_by_id(my_cid)
    if not my_channel:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin kênh của bạn.")

    my_analytics_rows, my_raw_rows = db.get_my_channel_videos_for_analytics(my_cid)
    my_df = analytics.build_analytics_dataframe(my_analytics_rows)

    scoped_comps = db.get_all_channels(owner_my_channel_id=my_channel["channel_id"])
    effective_owner = my_channel["channel_id"] if (competitor_channel_id == "ALL" and scoped_comps) else "ALL"

    comp_raw = db.get_videos_with_snapshots(
        competitor_channel_id,
        owner_my_channel_id=effective_owner,
    )
    comp_df = analytics.build_analytics_dataframe(comp_raw)

    comparison = analytics.build_my_channel_comparison(
        my_channel=my_channel,
        my_df=my_df,
        my_raw_videos=my_raw_rows,
        comp_df=comp_df,
    )
    return my_channel, comparison


@app.get("/api/my-channel/compare")
def compare_my_channel_with_competitors(
    competitor_channel_id: str = Query("ALL"),
    my_channel_id: Optional[str] = Query(None),
    show_all_competitors: bool = Query(False),
):
    my_channel, comparison = _build_comparison_for_selected(
        competitor_channel_id,
        my_channel_id=my_channel_id,
    )
    cached_ai = db.get_cached_channel_optimization(my_channel["channel_id"], competitor_channel_id)
    scoped_comps = (
        db.get_all_channels()
        if show_all_competitors
        else db.get_all_channels(owner_my_channel_id=my_channel["channel_id"])
    )
    if not scoped_comps:
        scoped_comps = db.get_all_channels()
    return {
        "comparison": comparison,
        "ai_plan": cached_ai,
        "competitor_channels": scoped_comps,
    }


@app.post("/api/my-channel/ai-discover-competitors")
def ai_discover_competitors_for_my_channel(req: AiDiscoverCompetitorsRequest):
    auth = db.get_google_auth()
    my_cid = (req.my_channel_id or "").strip() or (auth.get("selected_channel_id") if auth else None)
    if not my_cid:
        saved = db.get_my_channels()
        my_cid = saved[0]["channel_id"] if saved else None
    if not my_cid:
        raise HTTPException(status_code=400, detail="Vui lòng chọn kênh YouTube của bạn trước.")

    my_channel = db.get_my_channel_by_id(my_cid)
    if not my_channel:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin kênh của bạn.")

    _, my_raw_rows = db.get_my_channel_videos_for_analytics(my_cid)
    api_key = _resolve_api_key(req.api_key)

    try:
        ai_res = ai_analyzer.suggest_competitor_search_queries(
            api_key=api_key,
            my_channel=my_channel,
            my_videos=my_raw_rows,
            model_name=req.model_name,
        )
        queries = ai_res.get("search_queries") or [my_channel["title"]]
        existing_ids = {c["channel_id"] for c in db.get_all_channels()}

        merged: dict[str, dict] = {}
        for q in queries:
            found = scraper.discover_competitor_channels(
                niche_query=q,
                max_results=15,
                exclude_channel_id=my_cid,
            )
            for ch in found:
                cid = ch["channel_id"]
                if cid not in merged:
                    merged[cid] = dict(ch)
                    merged[cid]["matched_queries"] = [q]
                else:
                    merged[cid]["hits_in_search"] += ch["hits_in_search"]
                    merged[cid]["top_video_views"] = max(merged[cid]["top_video_views"], ch["top_video_views"])
                    if q not in merged[cid]["matched_queries"]:
                        merged[cid]["matched_queries"].append(q)

        ranked = sorted(
            merged.values(),
            key=lambda x: (len(x.get("matched_queries", [])), x["hits_in_search"], x["top_video_views"]),
            reverse=True,
        )[:12]
        for item in ranked:
            item["already_added"] = item["channel_id"] in existing_ids

        return {
            "ok": True,
            "niche_summary": ai_res.get("niche_summary", ""),
            "search_queries": queries,
            "channels": ranked,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi AI tự tìm đối thủ: {exc}") from exc


@app.post("/api/my-channel/video-diagnose")
def diagnose_my_channel_video(req: DiagnoseVideoRequest):
    video = db.get_my_channel_video(req.video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video này trong dữ liệu kênh của bạn. Hãy đồng bộ lại video.")

    if not req.force_refresh:
        cached = db.get_my_video_diagnosis(req.video_id)
        if cached:
            return {"ok": True, **cached, "from_cache": True}

    my_channel, comparison = _build_comparison_for_selected("ALL", my_channel_id=req.my_channel_id or video["channel_id"])
    status_items = comparison.get("my_video_status", {}).get("items", [])
    status_info = next((i for i in status_items if i["video_id"] == req.video_id), None)
    if not status_info:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin hiệu suất của video.")

    comp_titles = [v.get("title", "") for v in (comparison.get("comp_top_winners") or [])]
    api_key = _resolve_api_key(req.api_key)
    try:
        result = ai_analyzer.diagnose_my_video(
            api_key=api_key,
            channel_title=my_channel.get("title", ""),
            video=video,
            status_info=status_info,
            competitor_titles=comp_titles,
            model_name=req.model_name,
        )
        db.save_my_video_diagnosis(req.video_id, result, req.model_name)
        saved = db.get_my_video_diagnosis(req.video_id)
        return {"ok": True, **saved, "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi phân tích video: {exc}") from exc


@app.get("/api/my-channel/video-diagnose/{video_id}")
def get_cached_video_diagnosis(video_id: str):
    cached = db.get_my_video_diagnosis(video_id)
    return {"ok": True, "cached": cached}


@app.post("/api/my-channel/optimize")
def generate_my_channel_ai_optimization(req: OptimizeMyChannelRequest):
    my_channel, comparison = _build_comparison_for_selected(
        req.competitor_channel_id,
        my_channel_id=req.my_channel_id,
    )
    if not comparison.get("has_my_videos"):
        raise HTTPException(status_code=400, detail="Kênh của bạn chưa có video để phân tích. Hãy bấm 'Đồng bộ Video Kênh'.")

    if not req.force_refresh:
        cached = db.get_cached_channel_optimization(my_channel["channel_id"], req.competitor_channel_id)
        if cached:
            return {"ok": True, "ai_plan": cached, "from_cache": True}

    api_key = _resolve_api_key(req.api_key)
    voice_profile = db.get_voice_profile(my_channel["channel_id"])
    try:
        report_md = ai_analyzer.generate_channel_optimization_plan(
            api_key=api_key,
            my_channel=my_channel,
            comparison=comparison,
            model_name=req.model_name,
            voice_profile=voice_profile,
        )
        db.save_channel_optimization(
            my_channel_id=my_channel["channel_id"],
            competitor_scope=req.competitor_channel_id,
            report_md=report_md,
            model_name=req.model_name,
        )
        saved = db.get_cached_channel_optimization(my_channel["channel_id"], req.competitor_channel_id)
        return {"ok": True, "ai_plan": saved, "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tạo kế hoạch tối ưu AI: {exc}") from exc


@app.post("/api/my-channel/optimize-video")
def optimize_single_my_channel_video(req: OptimizeSingleMyVideoRequest):
    my_channel, comparison = _build_comparison_for_selected(
        req.competitor_channel_id,
        my_channel_id=req.my_channel_id,
    )
    pool = (comparison.get("my_new_uploads") or []) + (comparison.get("my_stale_low_views") or []) + (comparison.get("my_recent_videos") or [])
    target_video = next((v for v in pool if v.get("video_id") == req.video_id), None)

    if not target_video:
        # Fallback tìm trực tiếp trong raw rows của kênh
        _, raw_rows = db.get_my_channel_videos_for_analytics(my_channel["channel_id"])
        raw_match = next((r for r in raw_rows if r.get("video_id") == req.video_id), None)
        if not raw_match:
            raise HTTPException(status_code=404, detail="Không tìm thấy video này trên kênh của bạn.")
        target_video = {
            "video_id": raw_match["video_id"],
            "title": raw_match.get("title", ""),
            "views": int(raw_match.get("view_count") or 0),
            "age_days": None,
            "thumbnail": raw_match.get("thumbnail") or "",
            "tags": json.loads(raw_match.get("tags_json") or "[]") if isinstance(raw_match.get("tags_json"), str) else [],
            "description": raw_match.get("description") or "",
        }

    cache_id = f"video::{req.video_id}"
    if not req.force_refresh:
        cached = db.get_cached_channel_optimization(cache_id, "single")
        if cached and cached.get("report_md"):
            try:
                return {"ok": True, "optimization": json.loads(cached["report_md"]), "from_cache": True}
            except Exception:
                pass

    api_key = _resolve_api_key(req.api_key)
    niche_kws = [g["keyword"] for g in (comparison.get("missing_opportunities") or [])]
    try:
        opt_data = ai_analyzer.optimize_single_my_video_full(
            api_key=api_key,
            video=target_video,
            niche_keywords=niche_kws,
            model_name=req.model_name,
        )
        db.save_channel_optimization(
            my_channel_id=cache_id,
            competitor_scope="single",
            report_md=json.dumps(opt_data, ensure_ascii=False),
            model_name=req.model_name,
        )
        return {"ok": True, "optimization": opt_data, "from_cache": False}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tối ưu video bằng AI: {exc}") from exc


# ─── Gói A: Sửa Trực Tiếp Lên YouTube (Backup/Hoàn tác) & Tạo Thumbnail AI ───

GENERATED_THUMBS_DIR = os.path.join(STATIC_DIR, "generated_thumbs")
os.makedirs(GENERATED_THUMBS_DIR, exist_ok=True)


class ApplyVideoMetadataRequest(BaseModel):
    video_id: str
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[List[str]] = None


class RollbackVideoRequest(BaseModel):
    video_id: str


class GenerateThumbnailRequest(BaseModel):
    video_id: str = "draft"
    title: str
    thumbnail_concept: str = ""
    thumbnail_text: str = ""
    api_key: str = ""
    image_model: str = ""
    aspect_ratio: str = "16:9"


class UploadThumbnailRequest(BaseModel):
    video_id: str
    image_source: str  # "/static/generated_thumbs/..." hoặc "data:image/...;base64,..." hoặc "http..."


def _resolve_video_owner_token(video_id: str) -> tuple[dict, str]:
    video = db.get_my_channel_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video này trong dữ liệu kênh của bạn.")
    ch = db.get_my_channel_by_id(video["channel_id"])
    owner_email = (ch.get("google_email") or "").strip() if ch else ""
    try:
        token = google_auth.get_valid_access_token(google_email=owner_email or None)
    except Exception as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return video, token


def _friendly_youtube_write_error(exc: Exception) -> str:
    msg = str(exc)
    low = msg.lower()
    if "403" in low and ("insufficient" in low or "permission" in low or "scope" in low or "forbidden" in low):
        return (
            "Tài khoản Google này chưa cấp quyền chỉnh sửa YouTube (youtube.force-ssl). "
            "Hãy bấm '+ Thêm tài khoản Google' và đăng nhập lại đúng Gmail này 1 lần để cấp quyền ghi."
        )
    if "403" in low and "thumbnail" in low:
        return (
            "YouTube từ chối upload ảnh bìa (403). Kênh cần bật xác minh số điện thoại (Tính năng bậc trung) "
            "và tài khoản Google cần cấp quyền chỉnh sửa YouTube."
        )
    return msg


@app.get("/api/my-channel/video-detail/{video_id}")
def get_my_video_detail_and_backup(video_id: str):
    video = db.get_my_channel_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Không tìm thấy video.")
    backup = db.get_latest_video_edit_backup(video_id)
    return {"ok": True, "video": video, "backup": backup}


@app.post("/api/my-channel/video-apply")
def apply_metadata_to_youtube(req: ApplyVideoMetadataRequest):
    video, token = _resolve_video_owner_token(req.video_id)
    try:
        old_snip, new_snip = google_auth.update_youtube_video_metadata(
            access_token=token,
            video_id=req.video_id,
            title=req.title,
            description=req.description,
            tags=req.tags,
        )
        db.save_video_edit_backup(
            video_id=req.video_id,
            channel_id=video["channel_id"],
            old_title=old_snip.get("title", ""),
            old_description=old_snip.get("description", ""),
            old_tags=old_snip.get("tags") or [],
            old_thumbnail=video.get("thumbnail") or "",
            new_title=new_snip.get("title", ""),
            new_description=new_snip.get("description", ""),
            new_tags=new_snip.get("tags") or [],
            action_type="metadata",
        )
        db.update_my_channel_video_local(
            video_id=req.video_id,
            title=new_snip.get("title"),
            description=new_snip.get("description"),
            tags=new_snip.get("tags") or [],
        )
        return {
            "ok": True,
            "updated": {
                "title": new_snip.get("title", ""),
                "description": new_snip.get("description", ""),
                "tags": new_snip.get("tags") or [],
            },
            "backup": db.get_latest_video_edit_backup(req.video_id),
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=_friendly_youtube_write_error(exc)) from exc


@app.post("/api/my-channel/video-rollback")
def rollback_youtube_video_metadata(req: RollbackVideoRequest):
    video, token = _resolve_video_owner_token(req.video_id)
    backup = db.get_latest_video_edit_backup(req.video_id)
    if not backup:
        raise HTTPException(status_code=404, detail="Chưa có bản sao lưu trước đó cho video này.")

    try:
        _, restored = google_auth.update_youtube_video_metadata(
            access_token=token,
            video_id=req.video_id,
            title=backup.get("old_title"),
            description=backup.get("old_description"),
            tags=backup.get("old_tags") or [],
        )
        db.update_my_channel_video_local(
            video_id=req.video_id,
            title=restored.get("title"),
            description=restored.get("description"),
            tags=restored.get("tags") or [],
        )
        return {
            "ok": True,
            "restored": {
                "title": restored.get("title", ""),
                "description": restored.get("description", ""),
                "tags": restored.get("tags") or [],
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=_friendly_youtube_write_error(exc)) from exc


@app.post("/api/ai/image-models")
def list_available_image_models_endpoint(req: ListModelsRequest):
    api_key = _resolve_api_key(req.api_key)
    try:
        items = ai_analyzer.list_available_image_models(api_key)
        return {"ok": True, "models": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không lấy được danh sách model tạo ảnh: {exc}") from exc


@app.post("/api/my-channel/video-generate-thumbnail")
def generate_ai_thumbnail_endpoint(req: GenerateThumbnailRequest):
    api_key = _resolve_api_key(req.api_key)
    try:
        img_bytes, mime, model_used, fallback_note = ai_analyzer.generate_ai_thumbnail(
            api_key=api_key,
            title=req.title.strip() or "YouTube Video",
            concept=req.thumbnail_concept.strip(),
            thumbnail_text=req.thumbnail_text.strip(),
            preferred_model=req.image_model.strip(),
            aspect_ratio=req.aspect_ratio.strip() or "16:9",
        )
        ext = "jpg" if "jpeg" in mime or "jpg" in mime else "png"
        safe_vid = "".join(ch for ch in (req.video_id or "draft") if ch.isalnum() or ch in ("-", "_"))[:24] or "draft"
        filename = f"{safe_vid}_{int(time.time())}.{ext}"
        full_path = os.path.join(GENERATED_THUMBS_DIR, filename)
        with open(full_path, "wb") as f:
            f.write(img_bytes)

        return {
            "ok": True,
            "url": f"/static/generated_thumbs/{filename}",
            "mime_type": mime,
            "size_bytes": len(img_bytes),
            "model_used": model_used,
            "fallback_note": fallback_note,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/my-channel/video-upload-thumbnail")
def upload_thumbnail_to_youtube(req: UploadThumbnailRequest):
    import base64

    video, token = _resolve_video_owner_token(req.video_id)
    src = (req.image_source or "").strip()
    if not src:
        raise HTTPException(status_code=400, detail="Thiếu nguồn ảnh bìa để tải lên.")

    try:
        if src.startswith("/static/generated_thumbs/"):
            fname = os.path.basename(src)
            fpath = os.path.join(GENERATED_THUMBS_DIR, fname)
            if not os.path.isfile(fpath):
                raise ValueError("Không tìm thấy tệp ảnh bìa đã tạo trên máy.")
            with open(fpath, "rb") as f:
                img_bytes = f.read()
            mime = "image/jpeg" if fname.lower().endswith((".jpg", ".jpeg")) else "image/png"
        elif src.startswith("data:image/"):
            header, b64_part = src.split(",", 1)
            mime = header.split(";")[0].replace("data:", "").strip() or "image/jpeg"
            img_bytes = base64.b64decode(b64_part)
        elif src.startswith("http://") or src.startswith("https://"):
            img_bytes, mime = ai_analyzer.download_image_bytes(src)
        else:
            raise ValueError("Định dạng nguồn ảnh bìa không được hỗ trợ.")

        resp = google_auth.upload_youtube_video_thumbnail(
            access_token=token,
            video_id=req.video_id,
            image_bytes=img_bytes,
            mime_type=mime,
        )
        items = resp.get("items") or []
        new_thumb_url = None
        if items:
            thumbs = items[0]
            for k in ("maxres", "standard", "high", "medium", "default"):
                if isinstance(thumbs.get(k), dict) and thumbs[k].get("url"):
                    new_thumb_url = thumbs[k]["url"]
                    break
        if new_thumb_url:
            db.update_my_channel_video_local(req.video_id, thumbnail=new_thumb_url)

        return {"ok": True, "thumbnail_url": new_thumb_url or src}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=_friendly_youtube_write_error(exc)) from exc


# ─── Bộ Công Cụ Chuẩn Hóa Theo youtube-agent-skill ────────────────────────────

class HookScoreRequest(BaseModel):
    hook_text: str


class PackageLintRequest(BaseModel):
    title: str
    thumb_text: Optional[str] = None


class ChaptersValidateRequest(BaseModel):
    text: str


class RetentionAnalyzeRequest(BaseModel):
    csv_text: str
    duration_sec: Optional[float] = None


class VoiceProfileRequest(BaseModel):
    channel_id: str = "DEFAULT"
    target_viewer: str = ""
    tone_style: str = ""
    banned_words: str = ""
    signature_phrases: str = ""
    no_claim_rules: str = ""


class AutoInferVoiceRequest(BaseModel):
    channel_id: str = "DEFAULT"
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"


@app.post("/api/tools/hook-score")
def score_hook_endpoint(req: HookScoreRequest):
    return {"ok": True, **yt_skill_standards.score_hook(req.hook_text)}


@app.post("/api/tools/package-lint")
def lint_package_endpoint(req: PackageLintRequest):
    return {"ok": True, **yt_skill_standards.lint_title_thumbnail_pairing(req.title, req.thumb_text)}


@app.post("/api/tools/chapters-validate")
def validate_chapters_endpoint(req: ChaptersValidateRequest):
    return {"ok": True, **yt_skill_standards.validate_chapters(req.text)}


@app.post("/api/tools/retention-analyze")
def analyze_retention_endpoint(req: RetentionAnalyzeRequest):
    try:
        res = yt_skill_standards.analyze_retention_csv(req.csv_text, duration_sec=req.duration_sec)
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/voice-profile")
def get_voice_profile_endpoint(channel_id: str = Query("DEFAULT")):
    return {"ok": True, "channel_id": channel_id, "profile": db.get_voice_profile(channel_id)}


@app.post("/api/voice-profile")
def save_voice_profile_endpoint(req: VoiceProfileRequest):
    profile = {
        "target_viewer": req.target_viewer.strip(),
        "tone_style": req.tone_style.strip(),
        "banned_words": req.banned_words.strip(),
        "signature_phrases": req.signature_phrases.strip(),
        "no_claim_rules": req.no_claim_rules.strip(),
    }
    db.save_voice_profile(req.channel_id, profile)
    return {"ok": True, "profile": profile}


@app.post("/api/voice-profile/auto-infer")
def auto_infer_voice_profile_endpoint(req: AutoInferVoiceRequest):
    api_key = _resolve_api_key(req.api_key)
    cid = (req.channel_id or "").strip()
    my_channel = db.get_my_channel_by_id(cid) if cid and cid != "DEFAULT" else None
    if not my_channel:
        saved = db.get_my_channels()
        my_channel = saved[0] if saved else {"channel_id": "DEFAULT", "title": "Kênh của tôi", "description": ""}
    _, raw_rows = db.get_my_channel_videos_for_analytics(my_channel["channel_id"])
    try:
        inferred = ai_analyzer.infer_voice_profile_from_videos(
            api_key=api_key,
            my_channel=my_channel,
            my_videos=raw_rows,
            model_name=req.model_name,
        )
        db.save_voice_profile(my_channel["channel_id"], inferred)
        return {"ok": True, "channel_id": my_channel["channel_id"], "profile": inferred}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tự học giọng điệu kênh: {exc}") from exc


# ─── Xuất Báo Cáo CSV / Markdown ─────────────────────────────────────────────

@app.get("/api/overview/export")
def export_overview_csv(
    channel_id: str = Query("ALL"),
    min_outlier: float = Query(0.0, ge=0.0),
    sort_by: str = Query("outlier"),
    search: str = Query(""),
    owner_my_channel_id: str = Query("ALL"),
    format_type: str = Query("ALL"),
):
    raw_videos = db.get_videos_with_snapshots(channel_id, owner_my_channel_id=owner_my_channel_id)
    df = analytics.build_analytics_dataframe(raw_videos, format_type=format_type)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Outlier Score", "Tiêu đề", "Kênh", "Định dạng", "Views", "Median Kênh", "VPH", "Thời lượng (giây)", "URL", "Cập nhật"])
    if not df.empty:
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
        for _, r in filtered.iterrows():
            writer.writerow([
                r["outlier_score"],
                r["title"],
                r["channel_name"],
                "Shorts" if r.get("is_short") else "Long-form",
                int(r["views"]),
                int(r["channel_median"]),
                r["vph"],
                r.get("duration_sec") or "",
                r["url"],
                r["last_scraped"],
            ])
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="yt_outliers_export.csv"'},
    )


@app.get("/api/ideas/export")
def export_ideas(
    format: str = Query("md"),
    status: str = Query("ALL"),
):
    st = None if not status or status.upper() == "ALL" else status.strip().lower()
    ideas = db.get_daily_ideas(status=st, limit=300)
    fmt = (format or "md").strip().lower()
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ID", "Trạng thái", "Điểm", "Dự đoán", "Tiêu đề", "Góc mở đầu", "Ý tưởng Thumbnail", "Lấy cảm hứng từ", "Tags SEO", "Ngày tạo"])
        for it in ideas:
            writer.writerow([
                it.get("id"),
                it.get("status"),
                it.get("score"),
                it.get("prediction"),
                it.get("title"),
                it.get("hook_angle") or "",
                it.get("thumbnail_concept") or "",
                it.get("inspired_by") or "",
                it.get("seo_tags") or "",
                (it.get("created_at") or "")[:16].replace("T", " "),
            ])
        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="yt_daily_ideas.csv"'},
        )

    lines = ["# Danh sách Ý tưởng & Kịch bản YouTube", ""]
    for idx, it in enumerate(ideas, start=1):
        lines.append(f"## {idx}. {it.get('title')}")
        lines.append(f"- **Trạng thái:** `{it.get('status')}` | **Điểm tiềm năng:** {it.get('score')}/100 ({it.get('prediction')})")
        if it.get("hook_angle"):
            lines.append(f"- **Góc mở đầu (Hook):** {it.get('hook_angle')}")
        if it.get("thumbnail_concept"):
            lines.append(f"- **Ý tưởng Thumbnail:** {it.get('thumbnail_concept')}")
        if it.get("inspired_by"):
            lines.append(f"- **Nguồn cảm hứng:** {it.get('inspired_by')}")
        if it.get("seo_tags"):
            lines.append(f"- **SEO Tags:** {it.get('seo_tags')}")
        if it.get("blueprint_md"):
            lines.append("")
            lines.append("### Kịch bản chi tiết")
            lines.append(it.get("blueprint_md"))
        lines.append("")
    md_bytes = "\n".join(lines).encode("utf-8")
    return Response(
        content=md_bytes,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="yt_daily_ideas.md"'},
    )


# ─── Cấu Hình Mặc Định Theo Từng Ngách (Niche Profiles) ──────────────────────

class NicheProfileRequest(BaseModel):
    default_lang: str = "Tiếng Việt"
    tone_style: str = ""
    audience: str = ""
    forbidden_words: str = ""
    notes: str = ""


@app.get("/api/niche-profiles")
def list_niche_profiles():
    return {"profiles": db.get_all_niche_profiles()}


@app.get("/api/niche-profiles/{niche_id}")
def read_niche_profile(niche_id: str):
    return {"profile": db.get_niche_profile(niche_id)}


@app.put("/api/niche-profiles/{niche_id}")
def save_niche_profile_endpoint(niche_id: str, req: NicheProfileRequest):
    profile = db.upsert_niche_profile(
        niche_id=niche_id,
        default_lang=req.default_lang,
        tone_style=req.tone_style,
        audience=req.audience,
        forbidden_words=req.forbidden_words,
        notes=req.notes,
    )
    return {"ok": True, "profile": profile}


# ─── Cảnh Báo Video Đột Phá (Outlier Alerts) ──────────────────────────────────

class AlertSettingsRequest(BaseModel):
    min_outlier: float = 3.0
    webhook_url: str = ""
    webhook_type: str = "discord"
    telegram_chat_id: str = ""
    enabled: bool = True


@app.get("/api/alerts")
def list_outlier_alerts(unread_only: bool = Query(False), limit: int = Query(50)):
    return {
        "alerts": db.get_outlier_alerts(unread_only=unread_only, limit=limit),
        "unread_count": db.count_unread_outlier_alerts(),
    }


@app.post("/api/alerts/scan")
def trigger_outlier_alert_scan():
    new_count = scheduler.check_and_record_outlier_alerts()
    return {
        "ok": True,
        "new_alerts": new_count,
        "unread_count": db.count_unread_outlier_alerts(),
        "alerts": db.get_outlier_alerts(limit=50),
    }


@app.post("/api/alerts/read-all")
def read_all_alerts():
    db.mark_all_outlier_alerts_read()
    return {"ok": True, "unread_count": 0}


@app.patch("/api/alerts/{alert_id}/read")
def read_single_alert(alert_id: int):
    db.mark_outlier_alert_read(alert_id)
    return {"ok": True, "unread_count": db.count_unread_outlier_alerts()}


@app.get("/api/alerts/settings")
def read_alert_settings():
    return {"settings": db.get_alert_settings()}


@app.put("/api/alerts/settings")
def update_alert_settings(req: AlertSettingsRequest):
    saved = db.save_alert_settings(
        min_outlier=req.min_outlier,
        webhook_url=req.webhook_url,
        webhook_type=req.webhook_type,
        telegram_chat_id=req.telegram_chat_id,
        enabled=req.enabled,
    )
    return {"ok": True, "settings": saved}


# ─── Lịch Sử Đổi Tiêu Đề & Thumbnail (ViewStats style) ───────────────────────

@app.get("/api/packaging-changes")
def list_packaging_changes(
    limit: int = Query(50, ge=1, le=200),
    channel_id: str = Query("ALL"),
):
    return {"changes": db.get_packaging_changes(limit=limit, channel_id=channel_id)}


@app.get("/api/videos/{video_id}/packaging-changes")
def list_video_packaging_changes(video_id: str):
    return {"changes": db.get_packaging_changes(limit=50, video_id=video_id)}


# ─── Công Thức Tiêu Đề Đang Thắng (1of10 style) ───────────────────────────────

@app.get("/api/outliers/title-formulas")
def get_winning_title_formulas(
    channel_id: str = Query("ALL"),
    min_outlier: float = Query(1.5, ge=0.0),
    owner_my_channel_id: str = Query("ALL"),
    format_type: str = Query("ALL"),
):
    raw_videos = db.get_videos_with_snapshots(channel_id, owner_my_channel_id=owner_my_channel_id)
    df = analytics.build_analytics_dataframe(raw_videos, format_type=format_type)
    formulas = analytics.extract_winning_title_formulas(df, min_outlier=min_outlier)
    return {"formulas": formulas}


# ─── Kiểm Tra Trùng Lặp Chủ Đề Với Kênh Của Tôi (vidIQ style) ────────────────

@app.get("/api/ideas/check-duplicate")
def check_duplicate_idea(
    title: str = Query(..., min_length=2),
    my_channel_id: str = Query(""),
):
    cid = (my_channel_id or "").strip() or (db.get_app_setting("selected_my_channel_id") or "")
    if not cid:
        saved = db.get_my_channels()
        cid = saved[0]["channel_id"] if saved else ""
    if not cid:
        return {"matches": [], "channel_id": ""}
    _, my_videos = db.get_my_channel_videos_for_analytics(cid)
    matches = analytics.find_duplicate_my_videos(title, my_videos)
    return {"matches": matches, "channel_id": cid}


# ─── AI Coach Chat Theo Ngữ Cảnh Kênh (vidIQ style) ───────────────────────────

class AiCoachRequest(BaseModel):
    question: str
    history: List[Dict] = []
    my_channel_id: str = ""
    owner_my_channel_id: str = "ALL"
    api_key: str = ""
    model_name: str = "gemini-3.8-flash"


@app.post("/api/ai/coach")
def ai_coach_chat(req: AiCoachRequest):
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Vui lòng nhập câu hỏi cho AI Coach.")
    api_key = _resolve_api_key(req.api_key)

    ctx_parts = []
    # Ngách / kênh của tôi
    cid = (req.my_channel_id or "").strip() or (req.owner_my_channel_id if req.owner_my_channel_id not in ("", "ALL") else "")
    if not cid:
        saved = db.get_my_channels()
        if saved:
            cid = saved[0]["channel_id"]
    if cid:
        mc = db.get_my_channel_by_id(cid)
        if mc:
            ctx_parts.append(f"Kênh của tôi: {mc.get('title')} (Subs: {mc.get('subscriber_count', 0)}, Views: {mc.get('view_count', 0)})")
        _, my_vids = db.get_my_channel_videos_for_analytics(cid)
        if my_vids:
            top_mine = sorted(my_vids, key=lambda x: int(x.get("view_count") or 0), reverse=True)[:5]
            ctx_parts.append("Top 5 video của tôi:\n" + "\n".join(
                f"- {v.get('title')} ({int(v.get('view_count') or 0):,} views)" for v in top_mine
            ))
        np = db.get_niche_profile(cid)
        if np.get("default_lang") or np.get("tone_style"):
            ctx_parts.append(f"Cấu hình ngách: Ngôn ngữ={np.get('default_lang')}, Giọng văn={np.get('tone_style')}, Khán giả={np.get('audience')}")

    # Top video đột phá đối thủ
    raw_videos = db.get_videos_with_snapshots("ALL", owner_my_channel_id=req.owner_my_channel_id or "ALL")
    df = analytics.build_analytics_dataframe(raw_videos)
    if not df.empty:
        top_out = df.head(6)
        ctx_parts.append("Top video đột phá đối thủ gần đây:\n" + "\n".join(
            f"- [{r['outlier_score']:.2f}x | {int(r['views']):,} views] {r['title']} ({r['channel_name']})"
            for _, r in top_out.iterrows()
        ))

    context_summary = "\n\n".join(ctx_parts) if ctx_parts else "Chưa có nhiều dữ liệu kênh; hãy trả lời theo chiến lược YouTube tổng quát."
    try:
        answer = ai_analyzer.chat_ai_coach(
            api_key=api_key,
            question=question,
            context_summary=context_summary,
            history=req.history,
            model_name=req.model_name,
        )
        return {"ok": True, "answer": answer}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi AI Coach: {exc}") from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
