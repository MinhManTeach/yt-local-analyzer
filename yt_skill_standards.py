"""
yt_skill_standards.py — Chuẩn hóa các bộ kiểm tra & chấm điểm theo jakeschincariol/youtube-agent-skill:
1. Hook Scorer (5 trụ cột: Specificity, Address, Stakes, Curiosity, Brevity + 21 công thức Hook)
2. Title + Thumbnail Pairing Linter (Desktop 60 / Mobile 40 / Trùng lặp từ / Từ mơ hồ)
3. Chapters Validator (0:00 start, >= 3 chapters, >= 10s mỗi đoạn)
4. Audience Retention CSV Analyzer (Hook Leak 0-30s, Cliffs, Slide)
"""

import csv
import io
import re
from typing import Dict, List, Optional, Tuple


HOOK_FORMULAS: List[Dict] = [
    {
        "id": "the-statistic",
        "name": "Số Liệu Gây Sốc (The Statistic)",
        "shape": "Nêu một con số ít ai biết, rồi chỉ ra hệ quả.",
        "fails_when": "Số liệu mơ hồ hoặc không kiểm chứng được.",
        "patterns": [r"\b\d+(\.\d+)?\s?%", r"\b\d+\s+(trong|trên|out of|in)\s+\d+\b", r"\b\d{2,}([.,]\d{3})+\b"],
    },
    {
        "id": "someone-elses-result",
        "name": "Kết Quả Của Người Khác (Someone Else's Result)",
        "shape": "Nêu kết quả có thật của một kênh/người cụ thể, rồi giải mã cơ chế.",
        "fails_when": "Bịa số liệu hoặc không nêu tên được đối tượng.",
        "patterns": [r"\b(kênh này|người này|anh này|channel|creator)\b", r"\btừ\s+.*\s+(lên|thành|đến)\b", r"\bwent from\b"],
    },
    {
        "id": "the-mistake",
        "name": "Chỉ Mặt Sai Lầm (The Mistake)",
        "shape": "Gọi đúng lỗi sai người xem đang mắc phải ngay lúc này.",
        "fails_when": "Lỗi quá hiếm gặp hoặc người xem không tự kiểm chứng được trong 1 giây.",
        "patterns": [r"\b(sai lầm|lý do khiến|đang làm sai|dừng ngay)\b", r"\b(mistake|reason everyone|stop doing)\b"],
    },
    {
        "id": "contrarian-flip",
        "name": "Đảo Ngược Số Đông (Contrarian Flip)",
        "shape": "Nêu lời khuyên phổ biến, rồi bác bỏ thẳng thừng.",
        "fails_when": "Không có bằng chứng trong 15 giây tiếp theo.",
        "patterns": [r"\b(ai cũng nói|mọi người nghĩ|sự thật là|hoàn toàn sai|ít ai nói)\b", r"\b(everyone says|actually wrong|nobody tells)\b"],
    },
    {
        "id": "the-reveal",
        "name": "Hé Lộ Trực Tiếp (The Reveal)",
        "shape": "Hứa sẽ cho xem một thứ cụ thể ngay trên màn hình, rồi cho xem thật.",
        "fails_when": "Hứa đầu video nhưng tận phút thứ 8 mới cho xem.",
        "patterns": [r"\b(tôi sẽ cho bạn xem|ngay trên màn hình|đây chính là)\b", r"\b(show you|on screen|here is the exact)\b"],
    },
    {
        "id": "the-clock",
        "name": "Giới Hạn Thời Gian (The Clock)",
        "shape": "Đóng khung kết quả trong một khoảng thời gian cụ thể.",
        "fails_when": "Hứa 5 phút nhưng video kéo dài 18 phút.",
        "patterns": [r"\btrong\s+\d+\s+(giây|phút|ngày|giờ)\b", r"\bin (the next )?\d+ (seconds|minutes|days|hours)\b"],
    },
    {
        "id": "i-tried-it",
        "name": "Thử Nghiệm Thực Tế (I Tried It)",
        "shape": "Thử nghiệm ở ngôi thứ nhất kèm chi phí/rủi ro đã bỏ ra.",
        "fails_when": "Không có cái giá phải trả (thời gian, tiền bạc, rủi ro).",
        "patterns": [r"\b(tôi đã thử|mình đã dành|suốt \d+ ngày|suốt \d+ tháng)\b", r"\bI (tried|spent|tested|let)\b"],
    },
    {
        "id": "the-question",
        "name": "Câu Hỏi Tìm Kiếm (The Question)",
        "shape": "Hỏi đúng câu hỏi mà người xem đang gõ vào ô tìm kiếm.",
        "fails_when": "Hỏi câu hỏi của bạn chứ không phải thắc mắc của người xem.",
        "patterns": [r"^(tại sao|vì sao|làm sao|điều gì|liệu|why|how|what|when|should|can)\b", r"\?\s*$"],
    },
    {
        "id": "the-before-after",
        "name": "Trước & Sau (Before and After)",
        "shape": "Hai trạng thái đối lập, một nhát cắt chuyển cảnh giữa chúng.",
        "fails_when": "Dùng cho video chỉ nói suông không có hình ảnh đối chiếu.",
        "patterns": [r"\b(trước đây|ngày xưa).*(bây giờ|hiện tại)\b", r"\bbefore\b.*\bafter\b"],
    },
    {
        "id": "the-teardown",
        "name": "Mổ Xẻ Công Khai (The Teardown)",
        "shape": "Phân tích hàng loạt mẫu thực tế để tìm ra quy luật chung.",
        "fails_when": "Chỉ phân tích 1 ví dụ lẻ tẻ thì chỉ là chuyện kể.",
        "patterns": [r"\b(mổ xẻ|phân tích|bóc tách|tổng hợp \d+)\b", r"\b(broke down|teardown|analysed|pulled)\b"],
    },
    {
        "id": "the-warning",
        "name": "Cảnh Báo Sớm (The Warning)",
        "shape": "Cảnh báo một cái giá người xem sắp phải trả nếu làm tiếp.",
        "fails_when": "Cảnh báo chuyện nhỏ nhặt làm mất lòng tin.",
        "patterns": [r"\b(đừng đăng|đừng làm|khoan đã|trước khi bạn)\b", r"\b(do not|don't upload|before you)\b"],
    },
    {
        "id": "the-comparison",
        "name": "So Găng Đối Đầu (The Comparison)",
        "shape": "Hai phương án đặt cạnh nhau, chỉ có một kẻ thắng.",
        "fails_when": "Không dám gọi tên phương án thua cuộc.",
        "patterns": [r"\b(vs\.?|đối đầu|so sánh|cái nào thắng)\b", r"\bversus\b"],
    },
    {
        "id": "the-direct-address",
        "name": "Gọi Thẳng Người Xem (The Direct Address)",
        "shape": "Gọi đúng chân dung người xem ngay trong 6 từ đầu tiên.",
        "fails_when": "Nói chung chung kiểu 'nếu bạn làm YouTube'.",
        "patterns": [r"^(nếu bạn|dành cho những ai|bạn có đang)\b", r"^if you\b"],
    },
]


_HOOK_FILLER = {
    "basically", "actually", "literally", "just", "really", "very", "so", "guys", "hey",
    "welcome", "today", "video", "subscribe", "channel", "xin", "chào", "mọi", "người",
    "hôm", "nay", "mình", "chia", "sẻ", "đăng", "ký", "kênh", "nhé", "nha", "ạ", "thì", "là",
}
_VAGUE_WORDS = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate", "best",
    "powerful", "secret", "revolutionary", "mindblowing", "unbelievable", "epic", "perfect",
    "tuyệt", "vời", "kinh", "khủng", "điên", "rồ", "khổng", "lồ", "bí", "mật", "nhất",
    "khủng", "khiếp", "choáng", "ngợp", "thần", "thánh", "đỉnh", "cao",
}
_STOPWORDS_PAIR = {
    "the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with",
    "your", "you", "my", "i", "this", "that", "it", "how", "what", "why",
    "của", "và", "là", "có", "trong", "cho", "với", "để", "các", "những", "một",
    "khi", "này", "đã", "được", "tại", "về", "như", "từ", "nếu", "thì", "bạn", "tôi",
}

_CONCRETE_RE = re.compile(
    r"(\d[\d,.]*\s?(%|k|m|x|tr|tỷ|triệu|nghìn|giây|phút|giờ|ngày|tuần|tháng|năm|second|minute|hour|day|week|month|year)?|\$\d)",
    re.I,
)
_YOU_RE = re.compile(r"\b(bạn|anh em|các bạn|bác|mọi người|you|your|you're|yourself)\b", re.I)
_STAKE_RE = re.compile(
    r"\b(mất|thua|thất bại|bỏ cuộc|sai lầm|sai|bỏ lỡ|phí|hỏng|chết|nguy hiểm|rủi ro|cảnh báo|trước khi|dừng|không thể|lose|lost|waste|quit|fail|cost|risk|before|stop|never|die|dead)\b",
    re.I,
)
_CURIOSITY_RE = re.compile(
    r"\b(tại sao|vì sao|làm sao|như thế nào|điều gì|bí ẩn|nghịch lý|chỉ vì|lý do|nhưng|trừ khi|chưa ai|ít ai|sự thật|why|how|what|which|until|before|but|nobody|almost|except|reason|actually)\b",
    re.I,
)


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[\wÀ-ỹ'%$.]+", (text or "").lower())


def score_hook(hook_text: str) -> Dict:
    """
    Chấm điểm câu mở đầu (Hook) theo 5 trụ cột của youtube-agent-skill/hookscore.py:
    - Tính điểm trung bình có trọng số khâu yếu nhất: 60% Mean + 40% Min.
    - Trả về điểm từng trụ cột, công thức khớp trong 21 mẫu và gợi ý sửa khâu yếu nhất.
    """
    t = (hook_text or "").strip()
    w = _tokenize(t)
    if not w:
        return {
            "hook": "",
            "verdict": 0,
            "band": "YẾU",
            "formula": "Chưa phân loại",
            "properties": {k: 0 for k in ("SPECIFICITY", "ADDRESS", "STAKES", "CURIOSITY", "BREVITY")},
            "weakest": "BREVITY",
            "fix_hint": "Hãy nhập câu mở đầu 9–24 từ để chấm điểm.",
        }

    # 1. SPECIFICITY (Độ cụ thể)
    nums = len(_CONCRETE_RE.findall(t))
    vague_hits = sum(1 for x in w if x in _VAGUE_WORDS)
    filler_hits = sum(1 for x in w if x in _HOOK_FILLER)
    proper_nouns = sum(1 for x in t.split()[1:] if x[:1].isupper())
    spec = max(0, min(100, 34 + nums * 22 - vague_hits * 14 - filler_hits * 5 + min(18, 6 * proper_nouns)))

    # 2. ADDRESS (Gọi thẳng người xem trong 6 từ đầu)
    you_hits = len(_YOU_RE.findall(t))
    first6 = " ".join(t.split()[:6])
    addr = max(0, min(100, 26 + you_hits * 20 + (30 if _YOU_RE.search(first6) else 0)))

    # 3. STAKES (Cái giá phải trả / Tính cấp bách)
    stake_hits = len(_STAKE_RE.findall(t))
    stk = max(0, min(100, 22 + stake_hits * 26 + (14 if _CONCRETE_RE.search(t) else 0)))

    # 4. CURIOSITY (Khoảng trống tò mò)
    cur_hits = len(_CURIOSITY_RE.findall(t))
    q_bonus = 18 if t.endswith("?") else 0
    self_resolved = -18 if re.search(r"\b(bởi vì|vì thế nên|because|so that|which means)\b", t, re.I) else 0
    cur = max(0, min(100, 24 + cur_hits * 17 + q_bonus + self_resolved))

    # 5. BREVITY (Độ súc tích: 9–24 từ đọc vừa trọn ~10 giây đầu)
    wc = len(w)
    if 9 <= wc <= 24:
        brev = 100
    elif wc < 9:
        brev = max(30, 100 - (9 - wc) * 11)
    else:
        brev = max(10, 100 - (wc - 24) * 6)

    props = {
        "SPECIFICITY": spec,
        "ADDRESS": addr,
        "STAKES": stk,
        "CURIOSITY": cur,
        "BREVITY": brev,
    }
    vals = list(props.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    band = "MẠNH" if verdict >= 72 else ("DÙNG ĐƯỢC" if verdict >= 55 else "YẾU")

    best_formula = "Chưa khớp công thức (dễ bị thành câu tóm tắt)"
    best_hits = 0
    for f in HOOK_FORMULAS:
        hits = sum(1 for p in f["patterns"] if re.search(p, t, re.I))
        if hits > best_hits:
            best_hits = hits
            best_formula = f["name"]

    weakest = min(props, key=props.get)
    fix_map = {
        "SPECIFICITY": "Thay tính từ chung chung bằng một con số, tên riêng hoặc mốc thời gian cụ thể.",
        "ADDRESS": "Gọi thẳng người xem ('bạn', 'anh em') ngay trong 6 từ đầu tiên.",
        "STAKES": "Nêu rõ cái giá phải trả hoặc điều gì mất đi nếu người xem bỏ qua.",
        "CURIOSITY": "Cắt bỏ nửa câu tự giải thích nguyên nhân, giữ lại câu hỏi bỏ ngỏ.",
        "BREVITY": "Rút gọn về 9–24 từ để đọc hết trong 1 hơi dưới 10 giây.",
    }

    return {
        "hook": t,
        "word_count": wc,
        "verdict": verdict,
        "band": band,
        "formula": best_formula,
        "matched_patterns": best_hits,
        "properties": props,
        "weakest": weakest,
        "fix_hint": fix_map[weakest],
    }


def lint_title_thumbnail_pairing(title: str, thumb_text: Optional[str] = None) -> Dict:
    """
    Kiểm tra cặp đôi Tiêu đề + Chữ trên Ảnh bìa theo chuẩn yt-package/title.py:
    - Cắt chữ Desktop (60) & Mobile (40), giới hạn cứng 100 ký tự.
    - Phát hiện trùng lặp từ giữa Tiêu đề và Chữ trên Ảnh bìa.
    - Giới hạn chữ trên Ảnh bìa (<= 3-4 từ), từ mơ hồ, in hoa quá 2 từ.
    """
    t = (title or "").strip()
    n = len(t)
    issues: List[Dict] = []
    good: List[str] = []

    if not t:
        return {
            "title": "",
            "chars": 0,
            "score": 0,
            "issues": [{"code": "empty", "message": "Chưa nhập tiêu đề video."}],
            "good": [],
            "mobile_preview": "",
        }

    if n > 100:
        issues.append({"code": "length", "message": f"Dài {n} ký tự — vượt quá giới hạn tối đa 100 ký tự của YouTube."})
    elif n > 60:
        issues.append({"code": "length", "message": f"Dài {n} ký tự — trên máy tính có thể bị cắt đuôi sau ký tự thứ 60."})
    else:
        good.append(f"Độ dài {n} ký tự, hiển thị trọn vẹn trên máy tính (≤ 60).")

    mobile_preview = t if n <= 40 else (t[:40].rsplit(" ", 1)[0] + "...")
    if n > 40:
        issues.append({
            "code": "mobile",
            "message": f'Trên điện thoại chỉ hiện khoảng: "{mobile_preview}" — kiểm tra xem chủ thể chính có bị mất không.',
        })
    else:
        good.append("Hiển thị trọn vẹn cả trên màn hình điện thoại (≤ 40 ký tự).")

    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append({"code": "shouting", "message": f"Có {len(caps)} từ viết HOA toàn bộ — tối đa chỉ nên dùng 2 từ nhấn mạnh."})
    elif caps:
        good.append(f"Dùng {len(caps)} từ viết hoa nhấn mạnh hợp lý.")

    t_words = _tokenize(t)
    vague_found = [w for w in t_words if w in _VAGUE_WORDS]
    if vague_found:
        issues.append({
            "code": "vague",
            "message": f"Chứa từ mơ hồ ({', '.join(sorted(set(vague_found)))}) — nên thay bằng số liệu hoặc chi tiết cụ thể.",
        })

    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums:
        good.append(f"Có con số cụ thể ({', '.join(nums[:3])}) tăng độ tin cậy.")
    else:
        issues.append({"code": "no-number", "message": "Chưa có con số, mốc thời gian hoặc tên riêng cụ thể."})

    if t.endswith("?"):
        good.append("Kết thúc bằng câu hỏi mở kích thích tò mò.")

    front_non_stop = [w for w in t_words[:3] if w not in _STOPWORDS_PAIR]
    if not front_non_stop:
        issues.append({"code": "front-load", "message": "3 từ đầu toàn từ đệm — hãy đưa từ khóa chính lên đầu tiêu đề."})

    thumb_clean = (thumb_text or "").strip()
    if thumb_clean:
        tw = set(t_words) - _STOPWORDS_PAIR
        hw = set(_tokenize(thumb_clean)) - _STOPWORDS_PAIR
        shared = sorted(tw & hw)
        if shared:
            issues.append({
                "code": "duplicate",
                "message": f"Chữ trên Ảnh bìa lặp lại từ của Tiêu đề ({', '.join(shared)}) — Ảnh bìa nên nói điều Tiêu đề chưa nói!",
            })
        else:
            good.append("Tiêu đề và Chữ trên Ảnh bìa bổ trợ nhau, không bị lặp từ.")

        thumb_wc = len(_tokenize(thumb_clean))
        if thumb_wc > 4:
            issues.append({
                "code": "thumb-length",
                "message": f"Ảnh bìa có {thumb_wc} từ — trên điện thoại dễ bị rối, tối đa chỉ nên 3–4 từ.",
            })
        else:
            good.append(f"Chữ trên Ảnh bìa gọn gàng ({thumb_wc} từ).")

    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {
        "title": t,
        "thumb_text": thumb_clean,
        "chars": n,
        "score": score,
        "mobile_preview": mobile_preview,
        "issues": issues,
        "good": good,
    }


def validate_chapters(text_or_desc: str) -> Dict:
    """
    Kiểm tra danh sách Chapters trong mô tả theo luật chính thức của YouTube (yt-chapters/chapters.py):
    - Bắt đầu từ 0:00 hoặc 00:00
    - Có ít nhất 3 phân đoạn
    - Khoảng cách giữa các phân đoạn >= 10 giây
    """
    lines = (text_or_desc or "").splitlines()
    found: List[Dict] = []
    ts_re = re.compile(r"^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+(.+?)\s*$")

    for line in lines:
        m = ts_re.match(line)
        if not m:
            continue
        h = int(m.group(1) or 0)
        mins = int(m.group(2))
        secs = int(m.group(3))
        if mins >= 60 or secs >= 60:
            continue
        total_sec = h * 3600 + mins * 60 + secs
        label = f"{h}:{mins:02d}:{secs:02d}" if h else f"{mins:02d}:{secs:02d}"
        found.append({"seconds": total_sec, "label": label, "title": m.group(4).strip()})

    if not found:
        return {"valid": False, "chapters": [], "errors": ["Không tìm thấy mốc thời gian phân đoạn (VD: 00:00 Mở đầu)."]}

    errors: List[str] = []
    if found[0]["seconds"] != 0:
        errors.append("Phân đoạn đầu tiên bắt buộc phải bắt đầu tại 00:00 (nếu không YouTube sẽ không hiện thanh chương).")
    if len(found) < 3:
        errors.append(f"Mới có {len(found)} phân đoạn — YouTube yêu cầu tối thiểu 3 phân đoạn.")

    for i in range(1, len(found)):
        gap = found[i]["seconds"] - found[i - 1]["seconds"]
        if gap < 0:
            errors.append(f"Thứ tự thời gian bị lộn ngược tại {found[i]['label']}.")
        elif gap < 10:
            errors.append(f"Khoảng cách giữa {found[i - 1]['label']} và {found[i]['label']} chỉ có {gap}s (tối thiểu 10s).")

    return {"valid": len(errors) == 0, "chapters": found, "errors": errors}


def analyze_retention_csv(csv_text: str, duration_sec: Optional[float] = None) -> Dict:
    """
    Phân tích file CSV Audience Retention xuất từ YouTube Studio (chuẩn yt-retention/retention.py):
    - Hook Leak (tụt % trong 30 giây đầu / 10% đầu)
    - Cliffs (top 5 điểm rơi dốc đứng > 0.8%)
    - Slide (tốc độ tụt đều ở đoạn giữa)
    """
    rows: List[Tuple[float, float]] = []
    reader = csv.reader(io.StringIO(csv_text or ""))
    for r in reader:
        nums = []
        for c in r:
            cleaned = c.strip().replace("%", "").replace(",", "")
            try:
                nums.append(float(cleaned))
            except ValueError:
                pass
        if len(nums) >= 2:
            rows.append((nums[0], nums[1]))

    if len(rows) < 8:
        raise ValueError("Không đọc được đủ 8 điểm dữ liệu từ tệp CSV Retention này.")

    xs = [r[0] for r in rows]
    ys = [r[1] for r in rows]
    pct_axis = max(xs) <= 100.5
    start = ys[0] or 100.0
    cutoff = 30.0 if not pct_axis else (30.0 / duration_sec * 100.0 if duration_sec else 10.0)

    hook_end = min((y for x, y in rows if x <= cutoff), default=start)
    hook_leak = round(start - hook_end, 2)

    drops = []
    for i in range(1, len(rows)):
        d = ys[i - 1] - ys[i]
        span = (xs[i] - xs[i - 1]) or 1.0
        drops.append((d / span, xs[i - 1], xs[i], d))
    drops.sort(reverse=True)

    cliffs = []
    for _, x_from, x_to, lost in drops[:5]:
        if lost > 0.8:
            at_sec = round((x_from / 100.0 * duration_sec) if (pct_axis and duration_sec) else x_from, 1) if (not pct_axis or duration_sec) else None
            cliffs.append({"from": round(x_from, 2), "to": round(x_to, 2), "lost": round(lost, 2), "at_seconds": at_sec})

    mid = [d for d, x0, _, _ in drops if x0 > cutoff]
    slide = round(sum(mid) / len(mid), 3) if mid else 0.0

    if hook_leak < 25:
        hook_verdict = "Khỏe (< 25%)"
        hook_level = "good"
    elif hook_leak < 40:
        hook_verdict = "Rò rỉ (25–40%)"
        hook_level = "warn"
    else:
        hook_verdict = "Tụt nặng (> 40%)"
        hook_level = "bad"

    return {
        "points": len(rows),
        "start_pct": round(start, 1),
        "end_pct": round(ys[-1], 1),
        "hook_leak": hook_leak,
        "hook_verdict": hook_verdict,
        "hook_level": hook_level,
        "cliffs": cliffs,
        "slide_per_unit": slide,
        "advice": (
            "Sửa lại câu mở đầu 15 giây đầu tiên trước khi làm bất kỳ việc gì khác."
            if hook_leak >= 25
            else ("Tốc độ tụt đều ở đoạn giữa — hãy cắt gọn các đoạn giải thích thừa thay vì viết lại." if slide > 0.4 else "Mở đầu giữ chân tốt, hãy xem các điểm rơi (Cliffs) để cắt bỏ đoạn thừa.")
        ),
    }
