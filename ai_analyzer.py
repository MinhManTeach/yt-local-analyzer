import base64
import json
import time
import urllib.request
from typing import Dict, List, Optional, Tuple
from youtube_transcript_api import YouTubeTranscriptApi
from google import genai
from google.genai import types


DEFAULT_MODEL_CATALOG = [
    {
        "id": "gemini-3.8-flash",
        "name": "Gemini 3.8 Flash — Nhanh & Thông minh (Khuyên dùng)",
        "tier": "free",
        "tier_label": "Miễn phí / Giá rẻ",
    },
    {
        "id": "gemini-3.5-flash-lite",
        "name": "Gemini 3.5 Flash-Lite — Siêu nhẹ, tiết kiệm hạn mức",
        "tier": "free",
        "tier_label": "Miễn phí / Giá rẻ",
    },
    {
        "id": "gemini-3.6-flash",
        "name": "Gemini 3.6 Flash — Đa năng ổn định",
        "tier": "free",
        "tier_label": "Miễn phí / Giá rẻ",
    },
    {
        "id": "gemini-2.5-flash",
        "name": "Gemini 2.5 Flash — Cân bằng tốc độ",
        "tier": "free",
        "tier_label": "Miễn phí / Giá rẻ",
    },
    {
        "id": "gemini-2.5-flash-lite",
        "name": "Gemini 2.5 Flash-Lite — Siêu tốc độ",
        "tier": "free",
        "tier_label": "Miễn phí / Giá rẻ",
    },
    {
        "id": "gemini-3.1-pro-preview",
        "name": "Gemini 3.1 Pro — Phân tích chuyên sâu (Trả phí)",
        "tier": "paid",
        "tier_label": "Trả phí (Paid Tier)",
    },
    {
        "id": "gemini-2.5-pro",
        "name": "Gemini 2.5 Pro — Lập luận phức tạp (Trả phí)",
        "tier": "paid",
        "tier_label": "Trả phí (Paid Tier)",
    },
    {
        "id": "gemini-4-carbon",
        "name": "Gemini 4 Carbon — Thế hệ mới hiệu năng cao (Trả phí)",
        "tier": "paid",
        "tier_label": "Trả phí (Paid Tier)",
    },
    {
        "id": "gemini-4-neon",
        "name": "Gemini 4 Neon — Cao cấp nhất (Trả phí)",
        "tier": "paid",
        "tier_label": "Trả phí (Paid Tier)",
    },
]


def _classify_model_tier(model_id: str) -> Tuple[str, str]:
    mid = model_id.lower()
    if "pro" in mid or "ultra" in mid or "gemini-4" in mid or "deep" in mid:
        return "paid", "Trả phí / Cao cấp (Paid Tier)"
    return "free", "Miễn phí / Giá rẻ (Free Tier)"


def list_google_models(api_key: str) -> List[Dict]:
    """
    Kết nối trực tiếp Google Gemini API để lấy toàn bộ danh sách model hỗ trợ
    generateContent (từ Free Tier tới Paid Tier) cho API Key hiện tại.
    """
    client = genai.Client(api_key=api_key)
    discovered: List[Dict] = []
    seen_ids = set()

    skip_tokens = ("embedding", "aqa", "imagen", "veo", "tts", "live", "native-audio", "robotics")

    for m in client.models.list():
        raw_name = getattr(m, "name", "") or ""
        model_id = raw_name.replace("models/", "").strip()
        if not model_id or model_id in seen_ids:
            continue

        mid_lower = model_id.lower()
        if not ("gemini" in mid_lower or "gemma" in mid_lower):
            continue
        if any(tok in mid_lower for tok in skip_tokens):
            continue

        actions = getattr(m, "supported_actions", None) or []
        if actions and not any("generatecontent" in str(a).lower() for a in actions):
            continue

        seen_ids.add(model_id)
        tier, tier_label = _classify_model_tier(model_id)
        disp = getattr(m, "display_name", None) or model_id
        in_lim = getattr(m, "input_token_limit", None)
        out_lim = getattr(m, "output_token_limit", None)

        discovered.append({
            "id": model_id,
            "name": f"{disp} ({model_id})" if disp != model_id else model_id,
            "tier": tier,
            "tier_label": tier_label,
            "input_token_limit": in_lim,
            "output_token_limit": out_lim,
        })

    # Sắp xếp: Free/Flash lên trước, Paid/Pro xuống nhóm 2, phiên bản mới lên đầu
    discovered.sort(key=lambda x: (0 if x["tier"] == "free" else 1, x["id"]), reverse=False)
    return discovered


def _generate_with_fallback(
    client: genai.Client,
    model_name: str,
    contents,
    config: Optional[types.GenerateContentConfig] = None,
):
    """Gọi Gemini có tự động retry và fallback sang model khả dụng nếu gặp lỗi 404/429/503."""
    candidates = [model_name]
    for fb in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"):
        if fb not in candidates:
            candidates.append(fb)

    last_exc = None
    for idx, mdl in enumerate(candidates):
        for attempt in range(2):
            try:
                kwargs = {"model": mdl, "contents": contents}
                if config is not None:
                    kwargs["config"] = config
                return client.models.generate_content(**kwargs)
            except Exception as exc:
                last_exc = exc
                msg = str(exc).upper()
                is_auth_err = ("API_KEY_INVALID" in msg or "401" in msg or "PERMISSION_DENIED" in msg)
                if is_auth_err:
                    raise
                is_retryable = (
                    "503" in msg
                    or "UNAVAILABLE" in msg
                    or "OVERLOADED" in msg
                    or "429" in msg
                    or "RESOURCE_EXHAUSTED" in msg
                    or "404" in msg
                    or "NOT_FOUND" in msg
                )
                if not is_retryable:
                    raise
                if attempt == 0 and ("503" in msg or "429" in msg):
                    time.sleep(1.5)
                else:
                    break
        # Chuyển sang model fallback tiếp theo
    raise last_exc


def fetch_transcript(video_id: str, languages: Tuple[str, ...] = ("vi", "en")) -> str:
    try:
        ytt_api = YouTubeTranscriptApi()
        fetched = ytt_api.fetch(video_id, languages=list(languages))
        snippets = fetched.snippets
        full_text = " ".join(s.text.strip() for s in snippets if s.text.strip())
    except AttributeError:
        raw = YouTubeTranscriptApi.get_transcript(video_id, languages=list(languages))
        full_text = " ".join(item["text"].strip() for item in raw if item["text"].strip())

    return full_text


def analyze_hook_and_suggest_titles(
    api_key: str,
    title: str,
    channel_name: str,
    outlier_score: float,
    transcript_text: str,
    model_name: str = "gemini-3.8-flash",
) -> str:
    client = genai.Client(api_key=api_key)
    opening_excerpt = transcript_text[:2500]

    prompt = f"""
Bạn là chuyên gia phân tích chiến lược nội dung YouTube (đặc biệt chuyên sâu về giữ chân người xem và tối ưu CTR).

Dưới đây là dữ liệu của một video Outlier (đột phá lượt xem):
- **Kênh:** {channel_name}
- **Tiêu đề gốc:** {title}
- **Outlier Score:** {outlier_score:.2f}x (cao gấp {outlier_score:.2f} lần trung vị lượt xem của kênh)
- **Đoạn mở đầu lời thoại (Transcript):**
\"\"\"
{opening_excerpt}
\"\"\"

Hãy thực hiện 2 nhiệm vụ sau bằng tiếng Việt, trình bày ngắn gọn, sắc bén, đi thẳng vào kỹ thuật:

### 1. Phân tích cấu trúc Mở đầu (Hook Breakdown)
- **Câu mở đầu (0–5 giây):** Video này dùng kiểu hook nào (câu hỏi gây tò mò, nghịch lý, tuyên bố gây sốc, hay kể chuyện)?
- **Khoảng trống tò mò (Curiosity Gap):** Tác giả tạo ra câu hỏi ngầm nào trong đầu người xem khiến họ phải xem tiếp?
- **Nhịp độ & Chuyển ý (Setup -> Payoff):** Cách tác giả nối từ tiêu đề vào nội dung chính trong 30 giây đầu để tránh người xem thoát ra (drop-off).
- **Công thức rút gọn:** Viết thành 1 khung mẫu (template) 3 bước để có thể áp dụng cho video khác.

### 2. Gợi ý 5 Tiêu đề mới (CTR cao)
Dựa trên tâm lý và cấu trúc thành công của tiêu đề gốc, hãy đề xuất **5 tiêu đề mới** (giữ nguyên ngôn ngữ của tiêu đề gốc hoặc kèm bản dịch tiếng Việt nếu tiêu đề gốc là tiếng Anh) theo 5 góc tiếp cận khác nhau:
1. Góc độ Nghịch lý / Phá vỡ niềm tin phổ biến
2. Góc độ Giả định ("Điều gì xảy ra nếu...")
3. Góc độ Con số / Quy mô cực đại
4. Góc độ Bí ẩn chưa có lời giải
5. Góc độ Cảnh báo / Mối đe dọa tiềm ẩn
"""

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
    )
    return response.text


def download_image_bytes(image_url: str) -> tuple[bytes, str]:
    """Tải dữ liệu ảnh thumbnail từ URL (ưu tiên bản nét nhất maxresdefault)."""
    req = urllib.request.Request(
        image_url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        img_bytes = resp.read()
        mime_type = resp.headers.get_content_type() or "image/jpeg"
    return img_bytes, mime_type


def analyze_thumbnail_ctr(
    api_key: str,
    thumbnail_url: str,
    title: str,
    channel_name: str,
    outlier_score: float,
    model_name: str = "gemini-3.8-flash",
) -> str:
    """
    Tải ảnh thumbnail của video Outlier và dùng Gemini Vision chấm điểm
    bố cục, màu sắc, độ tương phản và khả năng kéo CTR.
    """
    client = genai.Client(api_key=api_key)

    # Thử tải ảnh chất lượng cao, nếu lỗi thì fallback về URL gốc
    img_bytes, mime_type = download_image_bytes(thumbnail_url)

    prompt = f"""
Bạn là chuyên gia thiết kế Thumbnail YouTube và tối ưu tỷ lệ nhấp (CTR).

Hãy phân tích bức ảnh Thumbnail đính kèm của video Outlier sau:
- **Kênh:** {channel_name}
- **Tiêu đề đi kèm:** {title}
- **Outlier Score:** {outlier_score:.2f}x

Trả lời bằng tiếng Việt, ngắn gọn, đi thẳng vào chi tiết thị giác theo cấu trúc sau:

### 1. Bảng chấm điểm (Thang 1–10)
- **Bố cục & Điểm nhìn (Composition & Focal Point):** X/10 — (Vật thể chính có nổi bật trong 0.5 giây đầu không? Có tuân theo quy tắc 1/3 hoặc đối xứng không?)
- **Màu sắc & Độ tương phản (Color & Contrast):** X/10 — (Tương phản nền/chủ thể, khả năng nổi bật trên cả nền sáng và nền tối của YouTube.)
- **Chữ trên ảnh (Typography - nếu có):** X/10 — (Độ dễ đọc trên màn hình điện thoại nhỏ, số lượng từ, sự bổ trợ thay vì lặp lại tiêu đề.)
- **Sức hút cảm xúc / Tò mò (CTR Potential):** X/10 — (Ảnh có tạo ra câu hỏi ngầm hoặc cảm giác choáng ngợp/quy mô khiến người xem muốn bấm ngay không?)
- **Điểm tổng kết:** X/10

### 2. Lý do Thumbnail này kéo được CTR cao
Liệt kê 3 điểm đắt giá nhất trong thiết kế này (mỗi ý 1–2 câu).

### 3. Gợi ý áp dụng cho kênh của bạn
Đề xuất 1 công thức tái tạo bố cục này cho video tiếp theo (chủ thể đặt ở đâu, phối cặp màu nào, nên/không nên chèn chữ gì).
"""

    response = client.models.generate_content(
        model=model_name,
        contents=[
            types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
            prompt,
        ],
    )
    return response.text


def generate_daily_ideas(
    api_key: str,
    outlier_videos: List[Dict],
    top_keywords: List[str],
    niche_focus: str = "",
    output_lang: str = "Tiếng Việt",
    count: int = 8,
    model_name: str = "gemini-3.8-flash",
) -> List[Dict]:
    """
    Mô phỏng tính năng vidIQ Daily Ideas: Dựa trên các video Outlier thành công nhất
    của đối thủ & từ khóa đang lên, đề xuất danh sách ý tưởng dự đoán View cao.
    """
    client = genai.Client(api_key=api_key)

    outlier_lines = []
    for v in outlier_videos[:12]:
        outlier_lines.append(
            f"- [{v.get('outlier_score', 1.0):.2f}x | {v.get('views', 0):,} views] "
            f"{v.get('title')} (Kênh: {v.get('channel_name')})"
        )
    outliers_block = "\n".join(outlier_lines) if outlier_lines else "- Chưa có video đối thủ (hãy gợi ý theo chủ đề ngách bên dưới)."
    kw_block = ", ".join(top_keywords[:15]) if top_keywords else "khoa học, vũ trụ, khám phá, bí ẩn"
    focus_block = niche_focus.strip() or "Khai thác các góc nhìn gây tò mò cực mạnh, nghịch lý hoặc quy mô choáng ngợp từ các xu hướng Outlier trên."

    prompt = f"""
Bạn là Giám đốc Chiến lược Nội dung YouTube (tương tự hệ thống AI Daily Ideas của vidIQ).

Dữ liệu thực tế từ các kênh đối thủ đang bùng nổ lượt xem (Outliers):
{outliers_block}

Các từ khóa nổi bật trong nhóm Outlier:
{kw_block}

Định hướng thêm từ nhà sáng tạo:
{focus_block}

Ngôn ngữ tiêu đề & nội dung yêu cầu: {output_lang}

Hãy đề xuất chính xác {count} ý tưởng video YouTube MỚI (không sao chép nguyên văn tiêu đề cũ, mà nâng cấp góc tiếp cận mới mẻ, kích thích CTR và thời gian xem cao hơn).

Trả về đúng định dạng JSON là một mảng các object, mỗi object gồm đúng các trường sau:
- "title": Tiêu đề video sắc bén, giàu Curiosity Gap ({output_lang}).
- "prediction": Chỉ nhận một trong 3 giá trị: "Very High", "High", hoặc "Medium".
- "score": Số nguyên từ 68 đến 98 thể hiện điểm dự đoán tiềm năng lượt xem.
- "hook_angle": 1-2 câu mô tả cách mở đầu 15 giây đầu tiên để giữ chân người xem ngay lập tức (Tiếng Việt).
- "thumbnail_concept": Mô tả cực ngắn gọn bố cục hình ảnh Thumbnail + Text tối đa 3-4 từ trên ảnh (Tiếng Việt).
- "inspired_by": Ghi ngắn gọn ý tưởng này bắt sóng từ video/từ khóa Outlier nào ở trên.
"""

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    raw_data = json.loads(response.text)
    items = raw_data.get("ideas", []) if isinstance(raw_data, dict) else raw_data
    if not isinstance(items, list):
        raise ValueError("Phản hồi JSON từ Gemini không đúng cấu trúc danh sách ý tưởng.")

    valid_preds = {"Very High", "High", "Medium"}
    cleaned = []
    for it in items:
        if not isinstance(it, dict) or not it.get("title"):
            continue
        pred = str(it.get("prediction", "High")).strip()
        if pred not in valid_preds:
            pred = "Very High" if int(it.get("score", 80)) >= 86 else "High"
        score_val = max(55, min(99, int(it.get("score", 82))))
        cleaned.append({
            "title": str(it["title"]).strip(),
            "prediction": pred,
            "score": score_val,
            "hook_angle": str(it.get("hook_angle", "")).strip(),
            "thumbnail_concept": str(it.get("thumbnail_concept", "")).strip(),
            "inspired_by": str(it.get("inspired_by", "")).strip(),
        })
    return cleaned


def generate_idea_blueprint(
    api_key: str,
    title: str,
    hook_angle: str,
    thumbnail_concept: str,
    model_name: str = "gemini-3.8-flash",
) -> Tuple[str, str]:
    """
    Từ 1 ý tưởng Daily Idea, triển khai trọn bộ Kịch bản Hook từng câu chữ,
    Dàn ý giữ chân người xem (Retention Outline), Mô tả chuẩn SEO & 18 Tags copy-1-chạm.
    """
    client = genai.Client(api_key=api_key)

    prompt = f"""
Bạn là biên kịch YouTube triệu view và chuyên gia SEO vidIQ.
Hãy triển khai trọn bộ hồ sơ sản xuất video cho ý tưởng sau:
- **Tiêu đề chính:** {title}
- **Góc mở đầu (Hook Angle):** {hook_angle}
- **Ý tưởng Thumbnail:** {thumbnail_concept}

Trả về JSON gồm đúng 2 trường:
1. "blueprint_md": Chuỗi Markdown trình bày rõ ràng bằng Tiếng Việt gồm 4 phần:
   - `### 1. 3 Biến thể Tiêu đề A/B Testing` (3 phương án để test CTR)
   - `### 2. Kịch bản Lời thoại Mở đầu (0:00 - 0:45)` (Viết nguyên văn lời thoại từng giây kèm gợi ý hình ảnh B-roll để không bị rớt người xem)
   - `### 3. Dàn ý Chi tiết Giữ chân Người xem (Retention Outline)` (Chia làm 4-5 chương kèm điểm cao trào / Open Loop giữa video)
   - `### 4. Mô tả Video Chuẩn SEO & Timestamps Mẫu` (Đoạn mở đầu mô tả chứa từ khóa chính + khung Timestamps)
2. "seo_tags": Mảng gồm 15 đến 20 từ khóa (tags) chuẩn SEO YouTube liên quan mật thiết tới chủ đề video.
"""

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    parsed = json.loads(response.text)
    blueprint_md = str(parsed.get("blueprint_md", "")).strip()
    raw_tags = parsed.get("seo_tags", [])
    if isinstance(raw_tags, list):
        tags_str = ", ".join(str(t).strip() for t in raw_tags if str(t).strip())
    else:
        tags_str = str(raw_tags).strip()

    return blueprint_md, tags_str


def optimize_video_seo_pack(
    api_key: str,
    scorecard: Dict,
    model_name: str = "gemini-3.8-flash",
) -> Dict:
    """
    Dựa trên bảng chấm điểm SEO Scorecard của 1 video (của bạn hoặc của đối thủ),
    dùng Gemini tối ưu lại bộ Title + 200 ký tự đầu Mô tả + trọn bộ Tags ~460/500 ký tự
    đạt chuẩn Tam Giác Vàng (Tripled Keywords) điểm SEO 95+/100.
    """
    client = genai.Client(api_key=api_key)

    weak_items = [c["label"] for c in scorecard.get("checklist", []) if not c.get("passed")]
    existing_tags = ", ".join((scorecard.get("tags") or [])[:25]) or "(Video này hiện không gắn tag ẩn nào)"
    desc_preview = (scorecard.get("description") or "")[:600]

    prompt = f"""
Bạn là chuyên gia tối ưu thuật toán tìm kiếm & đề xuất YouTube (vidIQ Boost Coach).

Dưới đây là thông số SEO hiện tại của video:
- **Tiêu đề:** {scorecard.get("title")}
- **Kênh:** {scorecard.get("channel_name")}
- **Điểm SEO hiện tại:** {scorecard.get("seo_score")}/100
- **Tags hiện tại:** {existing_tags}
- **Đoạn đầu mô tả hiện tại:** {desc_preview}
- **Các điểm yếu chưa đạt chuẩn:** {", ".join(weak_items) if weak_items else "Đã khá tốt, hãy nâng cấp CTR mạnh hơn nữa."}

Hãy tạo một gói **SEO Boost nâng cấp vượt trội** (giữ đúng ngôn ngữ chủ đạo của tiêu đề gốc, giải thích chiến lược bằng Tiếng Việt).
Trả về JSON gồm đúng 4 trường:
1. "optimized_titles": Mảng 3 tiêu đề tối ưu (độ dài 45-68 ký tự, chứa từ khóa chính ngay nửa đầu tiêu đề + yếu tố kích thích CTR cao).
2. "optimized_desc_intro": Đoạn mở đầu mô tả chuẩn SEO (200-320 ký tự) lồng ghép tự nhiên ít nhất 3 từ khóa chính để kích hoạt Tripled Keywords.
3. "optimized_tags": Mảng khoảng 16-22 tags (kết hợp từ khóa chính + long-tail tags 2-4 từ sao cho tổng độ dài xấp xỉ 420-480 ký tự, nằm gọn trong giới hạn 500 ký tự của YouTube).
4. "strategy_notes": 3 gạch đầu dòng ngắn gọn (Tiếng Việt) chỉ rõ cách vượt mặt video gốc này.
"""

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    data = json.loads(response.text)
    titles = [str(x).strip() for x in (data.get("optimized_titles") or []) if str(x).strip()]
    tags = [str(x).strip() for x in (data.get("optimized_tags") or []) if str(x).strip()]
    notes = data.get("strategy_notes") or []
    if isinstance(notes, str):
        notes = [notes]

    return {
        "optimized_titles": titles[:3],
        "optimized_desc_intro": str(data.get("optimized_desc_intro", "")).strip(),
        "optimized_tags": tags,
        "strategy_notes": [str(n).strip() for n in notes if str(n).strip()],
    }


def resolve_image_source_to_bytes(image_source: str) -> Tuple[bytes, str]:
    """Đọc dữ liệu ảnh từ chuỗi Base64 Data URI (upload từ máy) hoặc đường dẫn URL."""
    src = (image_source or "").strip()
    if not src:
        raise ValueError("Thiếu dữ liệu ảnh bìa để phân tích.")

    if src.startswith("data:"):
        header, _, b64_data = src.partition(",")
        if not b64_data:
            raise ValueError("Định dạng ảnh tải lên không hợp lệ.")
        mime_type = "image/jpeg"
        if ";" in header and ":" in header:
            mime_type = header.split(":", 1)[1].split(";", 1)[0] or "image/jpeg"
        return base64.b64decode(b64_data), mime_type

    return download_image_bytes(src)


def compare_thumbnails_ab(
    api_key: str,
    title_a: str,
    image_a_source: str,
    label_a: str,
    title_b: str,
    image_b_source: str,
    label_b: str,
    model_name: str = "gemini-3.8-flash",
) -> Dict:
    """
    Đặt 2 phương án Ảnh bìa (A và B — hoặc Ảnh của bạn vs Ảnh đối thủ) cạnh nhau
    và dùng Gemini Vision chấm điểm đối kháng xem người xem sẽ bấm vào ảnh nào trước.
    """
    client = genai.Client(api_key=api_key)

    bytes_a, mime_a = resolve_image_source_to_bytes(image_a_source)
    bytes_b, mime_b = resolve_image_source_to_bytes(image_b_source)

    prompt = f"""
Bạn là chuyên gia thiết kế Ảnh bìa (Thumbnail) YouTube và tối ưu tỷ lệ người xem bấm vào video.

Tôi gửi cho bạn 2 bức ảnh bìa theo đúng thứ tự:
- **Ảnh thứ nhất ({label_a} — Phương án A):** đi kèm tiêu đề: "{title_a}"
- **Ảnh thứ hai ({label_b} — Phương án B):** đi kèm tiêu đề: "{title_b}"

Hãy đặt mình vào vị trí một người xem lướt trang chủ YouTube trên cả máy tính và điện thoại (chỉ có 0.5 giây để quyết định bấm vào video nào).
Trả lời hoàn toàn bằng Tiếng Việt dễ hiểu, thực tế, tránh thuật ngữ tiếng Anh khó hiểu.

Trả về đúng định dạng JSON gồm các trường sau:
- "winner": Chỉ nhận giá trị "A" hoặc "B".
- "score_a": Số nguyên từ 10 đến 99 chấm điểm tổng thể cho Phương án A.
- "score_b": Số nguyên từ 10 đến 99 chấm điểm tổng thể cho Phương án B.
- "win_reason": 2 câu ngắn gọn giải thích vì sao phương án thắng cuộc lại hút mắt và dễ được bấm vào hơn.
- "criteria": Mảng gồm đúng 4 tiêu chí so sánh, mỗi phần tử có dạng {{"name": "...", "score_a": 85, "score_b": 78, "comment": "..."}} theo 4 khía cạnh:
  1. "Điểm nhấn chủ thể trong nửa giây đầu"
  2. "Màu sắc & Độ nổi bật trên nền tối / sáng"
  3. "Chữ trên ảnh (Độ dễ đọc trên màn hình điện thoại)"
  4. "Độ gợi tò mò & Ăn khớp với tiêu đề"
- "improvements": Mảng gồm 3 lời khuyên cụ thể, dễ làm ngay để chỉnh sửa ảnh bìa của người dùng (Phương án A) đạt hiệu quả bấm cao nhất.
"""

    response = client.models.generate_content(
        model=model_name,
        contents=[
            "Ảnh thứ nhất (Phương án A):",
            types.Part.from_bytes(data=bytes_a, mime_type=mime_a),
            "Ảnh thứ hai (Phương án B):",
            types.Part.from_bytes(data=bytes_b, mime_type=mime_b),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    parsed = json.loads(response.text)
    winner = str(parsed.get("winner", "A")).strip().upper()
    if winner not in {"A", "B"}:
        winner = "A" if int(parsed.get("score_a", 80)) >= int(parsed.get("score_b", 75)) else "B"

    return {
        "winner": winner,
        "label_a": label_a,
        "label_b": label_b,
        "score_a": max(1, min(99, int(parsed.get("score_a", 80)))),
        "score_b": max(1, min(99, int(parsed.get("score_b", 75)))),
        "win_reason": str(parsed.get("win_reason", "")).strip(),
        "criteria": parsed.get("criteria") if isinstance(parsed.get("criteria"), list) else [],
        "improvements": [str(x).strip() for x in (parsed.get("improvements") or []) if str(x).strip()],
    }


def generate_channel_optimization_plan(
    api_key: str,
    my_channel: Dict,
    comparison: Dict,
    model_name: str = "gemini-3.8-flash",
    voice_profile: Optional[Dict] = None,
) -> str:
    """
    Dùng Gemini phân tích nội dung kênh của người dùng so với kênh đối thủ
    và đề xuất chiến lược tối ưu tăng trưởng cụ thể.
    """
    client = genai.Client(api_key=api_key)

    kpis = comparison.get("kpis", {})
    my_kpi = kpis.get("my", {})
    comp_kpi = kpis.get("competitors", {})

    my_winners_txt = "\n".join(
        f"- \"{v.get('title')}\" ({v.get('views', 0):,} views | {v.get('outlier_score', 1.0)}x | {v.get('duration_min', '?')} phút)"
        for v in (comparison.get("my_top_winners") or [])[:5]
    ) or "- Chưa có dữ liệu"

    my_under_txt = "\n".join(
        f"- \"{v.get('title')}\" ({v.get('views', 0):,} views | {v.get('outlier_score', 1.0)}x | {v.get('duration_min', '?')} phút)"
        for v in (comparison.get("my_underperformers") or [])[:5]
    ) or "- Chưa có dữ liệu"

    comp_winners_txt = "\n".join(
        f"- [{v.get('channel_name')}] \"{v.get('title')}\" ({v.get('views', 0):,} views | {v.get('outlier_score', 1.0)}x | {v.get('duration_min', '?')} phút)"
        for v in (comparison.get("comp_top_winners") or [])[:6]
    ) or "- Chưa có kênh đối thủ"

    gaps_txt = ", ".join(
        f"{g['keyword']} ({g['comp_outlier_hits']} lần)"
        for g in (comparison.get("missing_opportunities") or [])[:12]
    ) or "Chưa phát hiện khoảng trống rõ rệt"

    prompt = f"""
Bạn là Giám đốc Chiến lược Tăng trưởng YouTube (YouTube Growth Strategist).
Hãy phân tích dữ liệu thực tế của kênh người dùng so với các kênh đối thủ cùng ngách và đưa ra bản kế hoạch tối ưu sắc bén bằng tiếng Việt.

## HỒ SƠ KÊNH CỦA TÔI
- Tên kênh: {my_channel.get('title', 'Kênh của tôi')} ({my_channel.get('subscriber_count', 0):,} subscribers, {my_channel.get('video_count', 0)} video tổng)
- Trung vị lượt xem/video: {my_kpi.get('median_views', 0):,} | Tỷ lệ đột phá (>=1.5x): {my_kpi.get('win_rate', 0)}% | Tương tác: {my_kpi.get('engagement_rate', 0)}%
- Thời lượng TB: {my_kpi.get('avg_duration_min', 0)} phút (Mạnh nhất: {my_kpi.get('best_duration', '—')})
- Công thức tiêu đề hiệu quả nhất: {my_kpi.get('best_pattern', '—')}

### Top Video Đột Phá của Kênh Tôi:
{my_winners_txt}

### Top Video Hụt Hơi của Kênh Tôi:
{my_under_txt}

## DỮ LIỆU KÊNH ĐỐI THỦ CÙNG NGÁCH
- Số kênh đối thủ: {comp_kpi.get('channel_count', 0)} | Số video quét: {comp_kpi.get('video_count', 0)}
- Trung vị lượt xem/video: {comp_kpi.get('median_views', 0):,} | Tỷ lệ đột phá (>=1.5x): {comp_kpi.get('win_rate', 0)}%
- Thời lượng mạnh nhất của đối thủ: {comp_kpi.get('best_duration', '—')} | Công thức tiêu đề thắng: {comp_kpi.get('best_pattern', '—')}

### Top Video Đột Phá của Đối Thủ:
{comp_winners_txt}

### Từ khóa/Chủ đề Đối Thủ đang thắng nhưng Kênh Tôi chưa làm:
{gaps_txt}
{format_voice_profile_block(voice_profile)}
---
Hãy trả về DUY NHẤT một JSON hợp lệ (không bọc markdown code fence) theo đúng cấu trúc sau để hệ thống hiển thị thành các thẻ trực quan (toàn bộ nội dung bằng tiếng Việt tự nhiên, sắc bén, đi thẳng vào hành động, KHÔNG bịa số liệu):

{{
  "the_one_fix": {{
    "title": "1 ĐIỂM SỬA LỚN NHẤT TUẦN NÀY (Chỉ 1 đòn bẩy quan trọng nhất)",
    "why": "Lý do vì sao sửa đúng 1 điểm này tạo tác động mạnh hơn mọi việc khác lúc này.",
    "this_week_action": "Việc cụ thể làm ngay trong tuần này để xử lý điểm đó.",
    "not_to_do_yet": "1-2 việc CHƯA NÊN LÀM vội (tránh phân tán sức lực)."
  }},
  "diagnosis": {{
    "summary": "Tóm tắt 2 câu chẩn đoán vị thế kênh của tôi so với đối thủ.",
    "strengths": ["Điểm mạnh cụ thể 1 cần giữ (không nói chung chung)", "Điểm mạnh cụ thể 2 cần nhân bản"],
    "bottlenecks": ["Điểm nghẽn 1 đang kìm hãm đề xuất", "Điểm nghẽn 2 cần sửa ngay"]
  }},
  "keywords_and_tags": {{
    "niche_keywords": ["từ khóa ngách 1", "từ khóa ngách 2", "từ khóa ngách 3", "từ khóa ngách 4", "từ khóa ngách 5", "từ khóa ngách 6", "từ khóa ngách 7", "từ khóa ngách 8"],
    "recommended_tags": ["tag 1", "tag 2", "tag 3", "tag 4", "tag 5", "tag 6", "tag 7", "tag 8", "tag 9", "tag 10", "tag 11", "tag 12", "tag 13", "tag 14", "tag 15"],
    "thumbnail_style_rules": [
      "Quy tắc bố cục/màu sắc ảnh bìa 1 phù hợp ngách",
      "Quy tắc chữ trên ảnh bìa (tối đa 3-4 chữ tương phản cao)",
      "Quy tắc biểu cảm/vật thể gây tò mò"
    ]
  }},
  "video_ideas": [
    {{
      "title": "Tiêu đề video mới CTR cao #1",
      "thumbnail_concept": "Mô tả chi tiết ảnh bìa: bối cảnh, nhân vật/vật thể, màu chủ đạo, bố cục 2 vế đối lập",
      "thumbnail_text": "2-4 chữ ngắn gọn đặt lên ảnh bìa",
      "hook_angle": "Câu mở đầu 15 giây đầu giữ chân người xem",
      "keywords": ["từ khóa chính 1", "từ khóa chính 2", "từ khóa chính 3"],
      "tags": ["tag video 1", "tag video 2", "tag video 3", "tag video 4", "tag video 5", "tag video 6"]
    }}
  ],
  "repackage_underperformers": [
    {{
      "original_title": "Tiêu đề video hụt hơi gốc của kênh tôi",
      "new_titles": ["Phương án tiêu đề mới CTR cao 1", "Phương án tiêu đề mới CTR cao 2"],
      "new_thumbnail": "Gợi ý làm lại ảnh bìa mới cụ thể (màu sắc, chữ trên ảnh, điểm nhấn)",
      "new_tags": ["tag tối ưu 1", "tag tối ưu 2", "tag tối ưu 3", "tag tối ưu 4", "tag tối ưu 5", "tag tối ưu 6"]
    }}
  ],
  "duration_and_retention": {{
    "target_duration": "Khung thời lượng mục tiêu (VD: Shorts 45-55s + Video dài 8-12 phút)",
    "advice": "Hướng dẫn nhịp độ dựng, điểm chuyển cảnh và cấu trúc giữ chân phù hợp dữ liệu đối thủ."
  }},
  "action_plan_30_days": [
    {{"week": "Tuần 1", "focus": "Trọng tâm tuần 1", "tasks": ["Việc cụ thể 1", "Việc cụ thể 2"]}},
    {{"week": "Tuần 2", "focus": "Trọng tâm tuần 2", "tasks": ["Việc cụ thể 1", "Việc cụ thể 2"]}},
    {{"week": "Tuần 3", "focus": "Trọng tâm tuần 3", "tasks": ["Việc cụ thể 1", "Việc cụ thể 2"]}},
    {{"week": "Tuần 4", "focus": "Trọng tâm tuần 4", "tasks": ["Việc cụ thể 1", "Việc cụ thể 2"]}}
  ]
}}

Yêu cầu: "video_ideas" gồm đúng 4 ý tưởng Content Gap sát ngách nhất; "repackage_underperformers" gồm đúng 3 video hụt hơi từ danh sách trên (nếu kênh có ít hơn 3 video thì lấy hết).
"""

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    # Chuẩn hóa lại JSON để đảm bảo hợp lệ trước khi lưu cache
    parsed = json.loads(response.text)
    return json.dumps(parsed, ensure_ascii=False)


def suggest_competitor_search_queries(
    api_key: str,
    my_channel: Dict,
    my_videos: List[Dict],
    model_name: str = "gemini-3.8-flash",
) -> Dict:
    """
    Dùng Gemini đọc mô tả kênh + tiêu đề các video của người dùng để xác định ngách
    và sinh ra 3 từ khóa tìm kiếm chính xác nhất nhằm phát hiện kênh đối thủ trên YouTube.
    """
    client = genai.Client(api_key=api_key)
    sample_titles = "\n".join(f"- {v.get('title', '')}" for v in my_videos[:15]) or "- Chưa có video"
    desc = (my_channel.get("description") or "")[:600]

    prompt = f"""
Bạn là chuyên gia phân tích ngách YouTube.
Dưới đây là thông tin một kênh YouTube của người dùng:
- Tên kênh: {my_channel.get('title', '')}
- Mô tả kênh: {desc}
- Một số tiêu đề video trên kênh:
{sample_titles}

Hãy xác định đúng ngách nội dung và ngôn ngữ của kênh này, rồi trả về DUY NHẤT JSON hợp lệ theo mẫu sau:
{{
  "niche_summary": "Mô tả ngắn gọn 1 câu bằng tiếng Việt về ngách của kênh này",
  "search_queries": [
    "cụm từ khóa tìm kiếm YouTube sát ngách nhất 1",
    "cụm từ khóa tìm kiếm YouTube sát ngách nhất 2",
    "cụm từ khóa tìm kiếm YouTube sát ngách nhất 3"
  ]
}}

Lưu ý:
- "search_queries" phải đúng ngôn ngữ mà khán giả của kênh hay tìm trên YouTube (VD tiếng Việt nếu kênh tiếng Việt, không viết quá chung chung).
- Mỗi query dài 2–5 từ để YouTube Search trả về nhiều kênh đối thủ cùng ngách.
"""
    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    parsed = json.loads(response.text)
    queries = [str(q).strip() for q in (parsed.get("search_queries") or []) if str(q).strip()][:3]
    return {
        "niche_summary": str(parsed.get("niche_summary") or "").strip(),
        "search_queries": queries,
    }


    contents = [prompt]
    thumb_url = (video.get("thumbnail") or "").strip()
    if thumb_url:
        try:
            img_bytes, mime_type = download_image_bytes(thumb_url)
            contents = [
                "Ảnh bìa (Thumbnail) hiện tại của video:",
                types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                prompt,
            ]
        except Exception:
            contents = [prompt]

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    parsed = json.loads(response.text)
    return {
        "video_id": video.get("video_id", ""),
        "status_badge": str(parsed.get("status_badge") or ("Video mới < 7 ngày" if is_new else "Video >= 7 ngày view thấp")),
        "action_note": str(parsed.get("action_note") or "").strip(),
        "new_titles": [str(x).strip() for x in (parsed.get("new_titles") or []) if str(x).strip()][:3],
        "new_description": str(parsed.get("new_description") or "").strip(),
        "new_tags": [str(x).strip() for x in (parsed.get("new_tags") or []) if str(x).strip()],
        "thumbnail_audit": str(parsed.get("thumbnail_audit") or "").strip(),
        "new_thumbnail_concept": str(parsed.get("new_thumbnail_concept") or "").strip(),
        "new_thumbnail_text": str(parsed.get("new_thumbnail_text") or "").strip(),
    }


def diagnose_my_video(
    api_key: str,
    video: Dict,
    niche_keywords: List[str],
    model_name: str = "gemini-3.8-flash",
) -> Dict:
    """
    Tối ưu trọn gói 1 video trên kênh của tôi: Tiêu đề, Mô tả chuẩn SEO,
    Bộ thẻ Tag ~450 ký tự và Đánh giá + Đề xuất làm lại Ảnh bìa (có dùng Vision nếu tải được ảnh).
    """
    client = genai.Client(api_key=api_key)

    title = video.get("title") or ""
    desc = (video.get("description") or "")[:900]
    tags = video.get("tags") or []
    tags_str = ", ".join(tags[:25]) if tags else "(Chưa gắn thẻ tag nào)"
    views = int(video.get("views") or 0)
    age_days = video.get("age_days")
    is_new = age_days is not None and int(age_days) < 7

    status_note = (
        f"Video MỚI tải lên ({age_days} ngày tuổi, {views:,} views) — đang trong giai đoạn đầu thuật toán thử nghiệm phân phối, cần tối ưu nhanh tín hiệu SEO & CTR để kích nổ đề xuất sớm."
        if is_new
        else f"Video ĐÃ tải lên {age_days if age_days is not None else 'nhiều'} ngày nhưng lượt xem còn thấp ({views:,} views) — cần thay áo mới toàn bộ (Repackage: Tiêu đề + Mô tả + Tag + Ảnh bìa) để thuật toán quét lại."
    )
    kw_context = ", ".join(niche_keywords[:12]) if niche_keywords else "Chưa có từ khóa đối thủ"

    prompt = f"""
Bạn là chuyên gia tối ưu SEO YouTube và Thiết kế Ảnh bìa (Thumbnail) tăng tỷ lệ bấm (CTR).

Hãy tối ưu lại toàn bộ video sau trên kênh của tôi:
- **Tiêu đề hiện tại:** {title}
- **Trạng thái hiện tại:** {status_note}
- **Thẻ Tag hiện tại:** {tags_str}
- **Đoạn mô tả hiện tại:** {desc or '(Trống)'}
- **Từ khóa đối thủ cùng ngách đang thắng:** {kw_context}

Nếu có ảnh bìa đính kèm, hãy soi trực tiếp ảnh bìa đó để chỉ ra điểm yếu cần sửa.
Trả về DUY NHẤT một JSON hợp lệ (không bọc markdown code fence) bằng Tiếng Việt theo đúng cấu trúc:
{{
  "status_badge": "{'Video mới < 7 ngày' if is_new else 'Video >= 7 ngày view thấp'}",
  "action_note": "1-2 câu lời khuyên chiến thuật cụ thể cho trạng thái video này",
  "new_titles": [
    "Phương án tiêu đề mới CTR cao 1 (45-68 ký tự)",
    "Phương án tiêu đề mới CTR cao 2 (45-68 ký tự)",
    "Phương án tiêu đề mới CTR cao 3 (45-68 ký tự)"
  ],
  "new_description": "Đoạn mô tả hoàn chỉnh chuẩn SEO (350-550 ký tự): 2 dòng đầu chứa từ khóa chính kích hoạt Tam Giác Vàng + tóm tắt nội dung hấp dẫn + lời kêu gọi đăng ký/bình luận.",
  "new_tags": [
    "tag 1", "tag 2", "tag 3", "tag 4", "tag 5", "tag 6", "tag 7", "tag 8",
    "tag 9", "tag 10", "tag 11", "tag 12", "tag 13", "tag 14", "tag 15", "tag 16"
  ],
  "thumbnail_audit": "Nhận xét 2 câu chỉ ra điểm chưa hút mắt của ảnh bìa hiện tại (bố cục, màu sắc, chữ trên ảnh).",
  "new_thumbnail_concept": "Hướng dẫn thiết kế lại ảnh bìa mới cực hút bấm: bối cảnh, vật thể trung tâm, cặp màu tương phản, và bố cục 1/3.",
  "new_thumbnail_text": "2-4 chữ cực ngắn đặt lên ảnh bìa mới"
}}
"""

    contents = [prompt]
    thumb_url = (video.get("thumbnail") or "").strip()
    if thumb_url:
        try:
            img_bytes, mime_type = download_image_bytes(thumb_url)
            contents = [
                "Ảnh bìa (Thumbnail) hiện tại của video:",
                types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                prompt,
            ]
        except Exception:
            contents = [prompt]

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    parsed = json.loads(response.text)
    return {
        "video_id": video.get("video_id", ""),
        "status_badge": str(parsed.get("status_badge") or ("Video mới < 7 ngày" if is_new else "Video >= 7 ngày view thấp")),
        "action_note": str(parsed.get("action_note") or "").strip(),
        "new_titles": [str(x).strip() for x in (parsed.get("new_titles") or []) if str(x).strip()][:3],
        "new_description": str(parsed.get("new_description") or "").strip(),
        "new_tags": [str(x).strip() for x in (parsed.get("new_tags") or []) if str(x).strip()],
        "thumbnail_audit": str(parsed.get("thumbnail_audit") or "").strip(),
        "new_thumbnail_concept": str(parsed.get("new_thumbnail_concept") or "").strip(),
        "new_thumbnail_text": str(parsed.get("new_thumbnail_text") or "").strip(),
    }


def diagnose_my_video(
    api_key: str,
    channel_title: str,
    video: Dict,
    status_info: Dict,
    competitor_titles: List[str],
    model_name: str = "gemini-3.8-flash",
) -> Dict:
    """
    Phân tích tiêu đề + thumbnail (Gemini Vision) + tag của MỘT video thuộc kênh người dùng
    và đề xuất đúng 3 phương án sửa (tiêu đề + ảnh bìa + tags).
    """
    client = genai.Client(api_key=api_key)

    parts: list = []
    has_image = False
    thumb_url = video.get("thumbnail") or ""
    if thumb_url:
        try:
            img_bytes, mime = download_image_bytes(thumb_url)
            parts.append("Ảnh bìa (thumbnail) hiện tại của video:")
            parts.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
            has_image = True
        except Exception:
            has_image = False

    comp_txt = "\n".join(f"- {t}" for t in competitor_titles[:8]) or "- (chưa có dữ liệu đối thủ)"
    tags_txt = ", ".join(video.get("tags") or []) or "(video chưa gắn tag nào)"
    desc = (video.get("description") or "")[:500]

    prompt = f"""
Bạn là chuyên gia tối ưu đóng gói video YouTube (tiêu đề, thumbnail, tag, từ khóa).

## VIDEO CẦN CHẨN ĐOÁN (kênh: {channel_title})
- Tiêu đề hiện tại: {video.get('title')}
- Lượt xem: {status_info.get('views', 0):,} | Tuổi video: {status_info.get('age_days', '?')} ngày | Định dạng: {'Shorts' if status_info.get('format') == 'short' else 'Video dài'}
- So với trung vị kênh cùng định dạng: {status_info.get('ratio', 0)}x (trung vị ~{status_info.get('baseline_views', 0):,} views)
- Trạng thái hệ thống đánh giá: {status_info.get('status_label')} — {status_info.get('status_reason')}
- Tags hiện tại: {tags_txt}
- Mô tả (đoạn đầu): {desc or '(trống)'}
- {'Đã đính kèm ảnh bìa ở trên, hãy nhận xét dựa trên ảnh thật.' if has_image else 'Không tải được ảnh bìa, chỉ nhận xét phần tiêu đề/tag.'}

## TIÊU ĐỀ VIDEO ĐỘT PHÁ CỦA ĐỐI THỦ CÙNG NGÁCH (để tham chiếu công thức thắng)
{comp_txt}

Nếu video còn mới (trạng thái "Vừa đăng"/"Đang theo dõi"), hãy nói rõ chưa nên kết luận vội và chỉ đề xuất cải thiện nhẹ.

Trả về DUY NHẤT JSON hợp lệ (tiếng Việt) theo mẫu:
{{
  "verdict": "Kết luận 1-2 câu: vấn đề lớn nhất của video này là gì (tiêu đề, thumbnail, hay chủ đề).",
  "main_problem": "title | thumbnail | tags | topic | too_early",
  "title_analysis": {{
    "score": 0,
    "strengths": ["điểm tốt của tiêu đề"],
    "problems": ["điểm yếu cụ thể của tiêu đề"]
  }},
  "thumbnail_analysis": {{
    "score": 0,
    "strengths": ["điểm tốt của ảnh bìa"],
    "problems": ["điểm yếu cụ thể: bố cục, màu, chữ, biểu cảm, độ tương phản..."]
  }},
  "tags_keywords_notes": "Nhận xét tag/từ khóa hiện tại và thiếu gì.",
  "options": [
    {{
      "label": "Phương án 1 — tên góc tiếp cận (VD: Tò mò / Con số / Nghịch lý)",
      "title": "Tiêu đề mới",
      "description": "Đoạn mô tả video mới chuẩn SEO (350-550 ký tự): 2 dòng đầu chứa từ khóa chính kích hoạt Tam Giác Vàng + tóm tắt nội dung hấp dẫn + lời kêu gọi bình luận/đăng ký + 3-4 #hashtag cuối bài.",
      "thumbnail_concept": "Mô tả ảnh bìa mới chi tiết: bối cảnh, vật thể/nhân vật, màu chủ đạo, bố cục",
      "thumbnail_text": "2-4 chữ đặt lên ảnh",
      "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
      "why": "Vì sao phương án này sẽ tốt hơn bản hiện tại"
    }}
  ]
}}
"options" PHẢI có đúng 3 phương án khác nhau rõ rệt về góc tiếp cận. "score" là số nguyên 0-100.
"""
    parts.append(prompt)

    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=parts,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    parsed = json.loads(response.text)
    options = parsed.get("options") if isinstance(parsed.get("options"), list) else []
    parsed["options"] = options[:3]
    parsed["has_image_analysis"] = has_image
    return parsed


def auto_group_competitors_with_ai(
    api_key: str,
    my_channels_profiles: List[Dict],
    competitors_profiles: List[Dict],
    model_name: str = "gemini-3.8-flash",
) -> Dict[str, str]:
    """Dùng Gemini phân nhóm từng kênh đối thủ về đúng kênh của người dùng theo chủ đề."""
    if not my_channels_profiles or not competitors_profiles:
        return {}
    client = genai.Client(api_key=api_key)
    my_txt = "\n".join(
        f"- id=\"{m['channel_id']}\" | tên=\"{m['title']}\" | chủ_đề=\"{(m.get('text') or '')[:260]}\""
        for m in my_channels_profiles
    )
    comp_txt = "\n".join(
        f"- id=\"{c['channel_id']}\" | tên=\"{c['channel_name']}\" | video_mẫu=\"{(c.get('text') or '')[:220]}\""
        for c in competitors_profiles
    )
    prompt = f"""
Bạn hãy phân loại từng Kênh Đối Thủ vào đúng 1 Kênh Của Tôi có chủ đề gần nhất (ví dụ: kinh doanh/CEO/tài chính vào kênh kinh doanh; vũ trụ/khoa học vào kênh vũ trụ; thần thoại/quái vật/bí ẩn vào kênh thần thoại; lịch sử/Nhật Bản vào kênh Nhật Bản).

DANH SÁCH KÊNH CỦA TÔI:
{my_txt}

DANH SÁCH KÊNH ĐỐI THỦ CẦN PHÂN NHÓM:
{comp_txt}

Trả về DUY NHẤT JSON hợp lệ dạng object mapping `competitor_channel_id -> my_channel_id`:
{{"UC_comp_1": "UC_my_1", ...}}
"""
    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    parsed = json.loads(response.text)
    valid_my_ids = {m["channel_id"] for m in my_channels_profiles}
    return {
        str(k): str(v)
        for k, v in (parsed.items() if isinstance(parsed, dict) else [])
        if str(v) in valid_my_ids
    }


def _build_cinematic_thumbnail_prompt(
    client: genai.Client,
    title: str,
    concept: str,
    has_text_overlay: bool,
    aspect_ratio: str = "16:9",
) -> str:
    """Chuyển mô tả tiếng Việt thành prompt art-direction tiếng Anh chuẩn studio YouTube (hỗ trợ cả 16:9 Long và 9:16 Shorts)."""
    is_vertical = aspect_ratio == "9:16"
    format_desc = (
        "9:16 vertical YouTube Shorts cover (tall portrait framing, subject centered in the middle/lower half)"
        if is_vertical
        else "16:9 widescreen YouTube thumbnail (horizontal framing)"
    )
    director_prompt = f"""
You are an elite YouTube thumbnail art director (Astrum, Veritasium, Kurzgesagt, Johnny Harris, MrBeast level).
Convert this Vietnamese video idea into ONE vivid, concrete English image-generation prompt for a {format_desc}.

Video title: {title}
Concept: {concept or title}

Rules:
- Describe a SINGLE unmistakable, jaw-dropping visual scene with real physical subjects (photorealistic 8K cinematic photography or high-end 3D render).
- Strong foreground/background separation, dramatic rim lighting, vibrant complementary color palette, shallow depth of field.
- {'Leave clean darker negative space in the upper third for bold vertical title text.' if has_text_overlay else 'Fill the frame dynamically with a clear focal point.'}
- STRICTLY FORBIDDEN: NO text, NO letters, NO words, NO numbers, NO floating neon question marks, NO arrows, NO watermarks, NO UI icons.
- Output ONLY the final English image prompt (2-4 sentences, no quotes, no preamble).
"""
    try:
        resp = _generate_with_fallback(
            client=client,
            model_name="gemini-2.5-flash",
            contents=director_prompt,
        )
        refined = (resp.text or "").strip().strip('"').strip()
        if len(refined) > 30:
            return (
                f"{refined} "
                f"Ultra-detailed 8K cinematic {format_desc}, dramatic volumetric lighting, "
                "high contrast, sharp focal subject. Strictly NO text, NO letters, NO words, NO numbers, NO question marks, NO watermarks."
            )
    except Exception:
        pass

    return (
        f"Photorealistic 8K cinematic {format_desc} illustrating: {concept or title}. "
        f"Context: {title}. Dramatic volumetric rim lighting, vibrant high-contrast color grading, "
        f"unmistakable focal subject, clean darker negative space at the top for title placement. "
        f"Strictly NO text, NO letters, NO words, NO numbers, NO question marks, NO watermarks."
    )


def list_available_image_models(api_key: str) -> List[Dict]:
    """Lấy danh sách các model tạo ảnh THẬT mà API Key này đang hỗ trợ từ Google AI API."""
    client = genai.Client(api_key=api_key)
    found: List[Dict] = []
    for m in client.models.list():
        raw_name = (getattr(m, "name", "") or "").replace("models/", "").strip()
        low = raw_name.lower()
        if not raw_name:
            continue
        if ("imagen" not in low) and ("image" not in low):
            continue
        if "embedding" in low or "veo" in low:
            continue
        display = getattr(m, "display_name", None) or raw_name
        kind = "imagen" if "imagen" in low else "gemini"
        found.append({"id": raw_name, "name": display, "kind": kind})

    def _rank_key(item: Dict):
        low = item["id"].lower()
        score = 0
        if "imagen-4" in low and "ultra" in low:
            score += 100
        elif "imagen-4" in low and "fast" not in low:
            score += 90
        elif "gemini-3" in low and "pro" in low:
            score += 85
        elif "gemini-3" in low:
            score += 80
        elif "imagen-4" in low:
            score += 75
        elif "imagen-3" in low:
            score += 65
        elif "gemini-2.5" in low:
            score += 55
        else:
            score += 40
        return (score, item["id"])

    found.sort(key=_rank_key, reverse=True)
    return found


def generate_ai_thumbnail(
    api_key: str,
    title: str,
    concept: str,
    thumbnail_text: str = "",
    preferred_model: str = "",
    aspect_ratio: str = "16:9",
) -> Tuple[bytes, str, str, str]:
    """
    Sinh ảnh bìa YouTube (16:9 cho Video dài hoặc 9:16 cho Shorts).
    Tự dò các model tạo ảnh thật có trên API Key để luôn dùng bản mới & nét nhất.
    Trả về (image_bytes, mime_type, model_used, fallback_note).
    """
    ar = "9:16" if str(aspect_ratio).strip() == "9:16" else "16:9"
    client = genai.Client(api_key=api_key)
    prompt = _build_cinematic_thumbnail_prompt(
        client=client,
        title=title,
        concept=concept,
        has_text_overlay=bool(thumbnail_text.strip()),
        aspect_ratio=ar,
    )

    # Xây danh sách thứ tự thử dựa trên model THẬT có trên API Key
    ordered_candidates: List[Tuple[str, str]] = []  # (model_id, "imagen"|"gemini")
    if preferred_model:
        ordered_candidates.append(
            (preferred_model, "imagen" if "imagen" in preferred_model.lower() else "gemini")
        )

    try:
        live_models = list_available_image_models(api_key)
        for item in live_models:
            pair = (item["id"], item["kind"])
            if pair not in ordered_candidates:
                ordered_candidates.append(pair)
    except Exception:
        pass

    # Fallback tĩnh phòng khi list() bị giới hạn
    for mid, kind in (
        ("imagen-4.0-ultra-generate-001", "imagen"),
        ("imagen-4.0-generate-001", "imagen"),
        ("imagen-3.0-generate-002", "imagen"),
        ("gemini-2.5-flash-image", "gemini"),
    ):
        if (mid, kind) not in ordered_candidates:
            ordered_candidates.append((mid, kind))

    def _fit_youtube_limit(raw_bytes: bytes, mime_type: str) -> Tuple[bytes, str]:
        if len(raw_bytes) <= int(1.9 * 1024 * 1024):
            return raw_bytes, mime_type
        try:
            import io
            from PIL import Image
            img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            img.thumbnail((720, 1280) if ar == "9:16" else (1280, 720))
            for q in (90, 82, 74):
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=q, optimize=True)
                data = buf.getvalue()
                if len(data) <= int(1.95 * 1024 * 1024):
                    return data, "image/jpeg"
        except Exception:
            pass
        return raw_bytes, mime_type

    last_err = None
    skipped: List[str] = []

    def _format_skip_note(used_mdl: str) -> str:
        if not skipped:
            return ""
        joined = " | ".join(skipped[:2])
        return f"Đã tự chuyển sang {used_mdl} (model xếp trên không chạy được trên API Key này: {joined})."

    for mdl, kind in ordered_candidates:
        try:
            if kind == "imagen":
                resp = client.models.generate_images(
                    model=mdl,
                    prompt=prompt,
                    config=types.GenerateImagesConfig(
                        number_of_images=1,
                        aspect_ratio=ar,
                        output_mime_type="image/jpeg",
                    ),
                )
                gen_imgs = getattr(resp, "generated_images", None) or []
                if gen_imgs and getattr(gen_imgs[0], "image", None):
                    img_bytes = getattr(gen_imgs[0].image, "image_bytes", None)
                    if img_bytes:
                        img_bytes, mime = _fit_youtube_limit(img_bytes, "image/jpeg")
                        return img_bytes, mime, mdl, _format_skip_note(mdl)
            else:
                cfg_kwargs = {"response_modalities": ["IMAGE"]}
                if hasattr(types, "ImageConfig"):
                    cfg_kwargs["image_config"] = types.ImageConfig(aspect_ratio=ar)
                resp = client.models.generate_content(
                    model=mdl,
                    contents=prompt,
                    config=types.GenerateContentConfig(**cfg_kwargs),
                )
                for cand in (resp.candidates or []):
                    content = getattr(cand, "content", None)
                    for part in (getattr(content, "parts", None) or []):
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            raw = inline.data
                            if isinstance(raw, str):
                                raw = base64.b64decode(raw)
                            mime = getattr(inline, "mime_type", None) or "image/png"
                            raw, mime = _fit_youtube_limit(raw, mime)
                            return raw, mime, mdl, _format_skip_note(mdl)
        except Exception as exc:
            last_err = exc
            short_err = str(exc).split("\n")[0][:90]
            skipped.append(f"{mdl}: {short_err}")

    raise RuntimeError(
        f"Không thể tạo ảnh bìa bằng AI (API Key có thể chưa hỗ trợ model tạo ảnh hoặc hết hạn mức): {last_err}"
    )


def format_voice_profile_block(voice_profile: Optional[Dict]) -> str:
    """Chuyển Hồ sơ Giọng điệu Kênh (chuẩn templates/voice.md) thành đoạn chỉ dẫn cho mọi prompt AI."""
    if not voice_profile:
        return ""
    parts = []
    if voice_profile.get("target_viewer"):
        parts.append(f"- Khán giả mục tiêu cụ thể: {voice_profile['target_viewer']}")
    if voice_profile.get("tone_style"):
        parts.append(f"- Giọng điệu & văn phong thật trên video: {voice_profile['tone_style']}")
    if voice_profile.get("banned_words"):
        parts.append(f"- Từ KHÔNG BAO GIỜ DÙNG: {voice_profile['banned_words']}")
    if voice_profile.get("signature_phrases"):
        parts.append(f"- Cụm từ đặc trưng hay dùng: {voice_profile['signature_phrases']}")
    if voice_profile.get("no_claim_rules"):
        parts.append(f"- Nguyên tắc không nói quá / không bịa: {voice_profile['no_claim_rules']}")
    if not parts:
        return ""
    return "\n## HỒ SƠ GIỌNG ĐIỆU KÊNH (VOICE.MD — BẮT BUỘC TUÂN THỦ)\n" + "\n".join(parts) + "\n"


def infer_voice_profile_from_videos(
    api_key: str,
    my_channel: Dict,
    my_videos: List[Dict],
    model_name: str = "gemini-3.8-flash",
) -> Dict:
    """
    Tự động đọc tiêu đề + mô tả các video tốt nhất trên kênh để suy ra Hồ sơ Giọng điệu (voice.md).
    """
    client = genai.Client(api_key=api_key)
    samples = []
    for v in my_videos[:10]:
        samples.append(f"- Tiêu đề: {v.get('title', '')} | Mô tả ngắn: {(v.get('description') or '')[:180]}")
    samples_txt = "\n".join(samples) or "- Chưa có video mẫu"

    prompt = f"""
Bạn là biên tập viên YouTube. Dựa trên kênh sau, hãy trích xuất Hồ sơ Giọng điệu (chuẩn voice.md) để mọi kịch bản/tiêu đề AI viết ra nghe đúng chất của chủ kênh.

- Tên kênh: {my_channel.get('title', 'Kênh của tôi')}
- Mô tả kênh: {(my_channel.get('description') or '')[:500]}
- Danh sách video tiêu biểu:
{samples_txt}

Trả về DUY NHẤT JSON hợp lệ bằng Tiếng Việt gồm đúng 5 trường:
{{
  "target_viewer": "Mô tả đúng 1 kiểu người xem cụ thể kênh đang nói chuyện cùng (không viết chung chung kiểu 'mọi người')",
  "tone_style": "Mô tả giọng điệu thực tế (VD: kể chuyện điềm tĩnh, sắc bén, hoặc giải thích gần gũi)",
  "banned_words": "5-8 từ sáo rỗng nên tránh (VD: bùng nổ, bí mật động trời, siêu đỉnh, unlock, game-changer)",
  "signature_phrases": "3-5 cụm từ/cách mở câu hợp với kênh này",
  "no_claim_rules": "Những điều không bao giờ bịa đặt (VD: không bịa số liệu, không hứa hẹn kết quả không kiểm chứng)"
}}
"""
    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    parsed = json.loads(response.text)
    return {
        "target_viewer": str(parsed.get("target_viewer") or "").strip(),
        "tone_style": str(parsed.get("tone_style") or "").strip(),
        "banned_words": str(parsed.get("banned_words") or "").strip(),
        "signature_phrases": str(parsed.get("signature_phrases") or "").strip(),
        "no_claim_rules": str(parsed.get("no_claim_rules") or "").strip(),
    }


def chat_ai_coach(
    api_key: str,
    question: str,
    context_summary: str,
    history: Optional[List[Dict]] = None,
    model_name: str = "gemini-3.8-flash",
) -> str:
    """Trợ lý AI Coach kiểu vidIQ: trả lời trực tiếp dựa trên dữ liệu thật của kênh & đối thủ."""
    client = genai.Client(api_key=api_key)
    hist_lines = []
    for h in (history or [])[-6:]:
        role = "Người dùng" if h.get("role") == "user" else "AI Coach"
        hist_lines.append(f"{role}: {str(h.get('text') or '')[:600]}")
    hist_block = "\n".join(hist_lines) if hist_lines else "(Chưa có hội thoại trước đó)"

    prompt = f"""
Bạn là AI Coach YouTube chiến lược (giống vidIQ AI Coach), trả lời bằng tiếng Việt thực chiến, ngắn gọn, đi thẳng vào hành động và bám sát dữ liệu thực tế dưới đây.

=== DỮ LIỆU NGỮ CẢNH HIỆN TẠI ===
{context_summary}

=== LỊCH SỬ TRÒ CHUYỆN GẦN ĐÂY ===
{hist_block}

=== CÂU HỎI MỚI CỦA NHÀ SÁNG TẠO ===
{question}

Yêu cầu:
- Nếu dữ liệu có con số hoặc tên video cụ thể, hãy trích dẫn trực tiếp.
- Ưu tiên đưa ra 2–4 gạch đầu dòng hành động rõ ràng, dễ làm ngay.
- Không bịa số liệu không có trong ngữ cảnh.
"""
    response = _generate_with_fallback(
        client=client,
        model_name=model_name,
        contents=prompt,
    )
    return (response.text or "").strip()
