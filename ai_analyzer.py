import urllib.request
from typing import Tuple
from youtube_transcript_api import YouTubeTranscriptApi
from google import genai
from google.genai import types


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
