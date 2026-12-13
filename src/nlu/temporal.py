"""Nhận diện biểu thức thời gian trong câu lệnh tiếng Việt — tất định, không gọi LLM.

Finding 02 (docs/findings/02-timed-commands.md), đợt 1: chưa có bộ hẹn giờ thật, nên câu có
yếu tố thời gian KHÔNG BAO GIỜ được thực thi ngay. Module này chỉ phân loại câu và tách phần
lệnh ra khỏi cụm thời gian; quyết định trả lời gì nằm ở pipeline (node understand).

Phân loại theo finding 02 §1, dựa trên TimeML/TIMEX3 (DURATION, TIME, mốc tương lai mơ hồ)
và mẫu câu tiếng Việt §4.2 (đặc tả lấy từ mẫu hassil của Home Assistant):

- ``delay`` (A): "10 phút nữa tắt đèn", "tắt đèn sau 10 phút", "hẹn giờ 20 phút rồi tắt đèn";
- ``duration`` (B): "bật máy lọc 30 phút", "tắt đèn trong 5 phút" (chữ "trong" đứng một mình
  là mơ hồ, quy ước 2 §4.2, xử lý như B);
- ``clock`` (C): "7 giờ tối tắt đèn", "lúc 21h tắt đèn";
- ``vague`` (D): "lát nữa tắt đèn", "chút nữa bật đèn";
- ``bare`` (E): câu chỉ có thời lượng, "10 phút", "hẹn giờ 10 phút";
- ``past``: thời lượng ở quá khứ, "đèn bật 2 tiếng rồi, tắt đi" — cụm này bị bỏ đi, lệnh
  còn lại xử lý bình thường (không được thành tham số thiết bị).

Đơn vị "giờ" đi với "nữa" ("2 giờ nữa") được coi là độ trễ; "giờ" kèm buổi hoặc "lúc" là mốc
giờ (quy ước 1 §4.2). Khớp cả có dấu và không dấu theo quy tắc chung của ``Pattern``: bản
không dấu chỉ được nhận ở đoạn người dùng gõ không dấu.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Literal

from src.agent.text import TextView, strip_diacritics

TemporalKind = Literal["delay", "duration", "clock", "vague", "bare", "past"]

_NUM_WORD = r"(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|nửa)"
_NUM_TAIL = r"(?:mươi|mốt|lăm|một|hai|ba|bốn|tư|năm|sáu|bảy|tám|chín)"
# "vài / mấy / ít / dăm phút" là số lượng mơ hồ nhưng vẫn là độ trễ (lỗi 14). Không nhận "mấy giờ":
# đó là câu hỏi giờ ("mấy giờ rồi?"), không phải thời lượng.
_NUM_VAGUE = r"(?:vài|mấy|ít|dăm)(?!\s*giờ)"
_NUM = rf"(?:\d+(?:[.,]\d+)?|{_NUM_WORD}(?:\s+{_NUM_TAIL}){{0,2}}|{_NUM_VAGUE})"
_UNIT = r"(?:phút|tiếng|giây|giờ|p)"
_DUR = rf"(?<!\w){_NUM}\s*{_UNIT}(?:\s+rưỡi)?(?!\w)"
_PERIOD = r"(?:sáng|trưa|chiều|tối|đêm)"

_PAST = rf"(?:(?<!\w)(?:đã\s+)?(?:bật|mở|chạy)\s+)?{_DUR}\s+rồi(?=\s*[,.;!?]|\s*$)|(?<!\w)cách đây\s+{_DUR}"
_CLOCK = (
    rf"(?<!\w)(?:lúc\s+)?\d{{1,2}}\s*(?:giờ|h)(?:\s*\d{{1,2}}(?:\s*phút)?)?\s+{_PERIOD}(?:\s+(?:nay|mai))?(?!\w)"
    rf"|(?<!\w)lúc\s+\d{{1,2}}(?:\s*(?:giờ|h)(?:\s*\d{{1,2}})?|:\d{{2}})(?!\w)"
    r"|(?<!\w)\d{1,2}h\d{0,2}(?!\w)(?!\s+nữa)"
    r"|(?<!\w)\d{1,2}:\d{2}(?!\w)"
    # Mốc theo ngày (lỗi 14): "tối nay", "sáng mai", "ngày mai"; "mai" trơn chỉ nhận ở đầu câu
    # vì "Mai" có thể là tên người.
    rf"|(?<!\w){_PERIOD}\s+(?:nay|mai)(?!\w)"
    r"|(?<!\w)ngày\s+mai(?!\w)|^mai(?!\w)"
)
_DELAY = (
    rf"(?<!\w)(?:(?:đặt\s+)?hẹn giờ|sau|trong vòng|đợi|chờ)(?:\s+khoảng)?\s+{_DUR}(?:\s+nữa)?(?:\s+(?:thì|hãy|rồi))?"
    rf"|(?<!\w)(?:khoảng\s+)?{_DUR}\s+nữa(?:\s+(?:thì|hãy|rồi))?"
)
# "để lát nữa" là cụm hoãn/gọi lại việc đã hoãn ("bật cái máy mình vừa nói để lát nữa ấy"),
# do is_deferral và salience `deferred` xử lý, không phải mốc thời gian mới.
# "lát/lúc nữa" đứng đâu cũng là mốc thời gian; "chút/tí/xíu nữa" chỉ khi đứng đầu câu.
# "đợi/chờ một lát rồi" cũng là mốc mơ hồ (lỗi 14).
_VAGUE = (
    r"(?<!\w)(?<!để )(?:một\s+)?(?:chốc\s+)?(?:lát|lúc)\s+(?:nữa|sau)(?:\s+(?:thì|hãy))?(?!\w)"
    r"|^(?:một\s+)?(?:chút|tí|xíu|chốc)(?:\s+(?:xíu|chút|lát))?\s+nữa(?:\s+(?:thì|hãy))?(?!\w)"
    r"|(?<!\w)(?:đợi|chờ)\s+(?:một\s+)?(?:lát|lúc|chút|tí|xíu|chốc)(?:\s+nữa)?(?:\s+(?:rồi|thì|hãy))?(?!\w)"
)
_DURATION = rf"(?<!\w)trong\s+{_DUR}|{_DUR}"
_BARE = rf"^(?:(?:đặt\s+)?hẹn giờ\s+)?(?:khoảng\s+)?{_DUR}(?:\s+nữa)?\s*[.!?]*$"

_FILLER_EDGES = re.compile(r"^[\s,.;!?]+|[\s,.;!?]+$")
_SPACES = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;!?])")


class _Rx:
    """Regex có dấu + bản không dấu, trả về MỌI vùng khớp (Pattern chỉ trả vùng đầu)."""

    def __init__(self, pattern: str) -> None:
        self._accented = re.compile(pattern)
        self._folded = re.compile(strip_diacritics(pattern))

    def spans(self, view: TextView) -> list[tuple[int, int]]:
        found = [m.span() for m in self._accented.finditer(view.raw) if m.end() > m.start()]
        for m in self._folded.finditer(view.folded):
            if m.end() > m.start() and view.accepts_folded(*m.span()):
                found.append(m.span())
        return _merge(found)

    def matches(self, view: TextView) -> bool:
        return bool(self.spans(view))


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


_RX_PAST = _Rx(_PAST)
_RX_CLOCK = _Rx(_CLOCK)
_RX_DELAY = _Rx(_DELAY)
_RX_VAGUE = _Rx(_VAGUE)
_RX_DURATION = _Rx(_DURATION)
_RX_BARE = _Rx(_BARE)
_RX_ANY_DUR = _Rx(_DUR)


@dataclass(frozen=True, slots=True)
class TemporalCue:
    kind: TemporalKind
    # Câu sau khi bỏ cụm thời gian (và từ nối "thì/hãy/rồi" đi kèm). Với ``past`` đây là câu
    # được xử lý tiếp; với delay/duration/vague đây là lệnh sẽ chạy nếu người dùng đồng ý.
    command: str
    # Cụm thời gian đã khớp ("10 phút nữa", "7 giờ tối") — để tính giờ chạy (ADR-0014).
    phrase: str = ""


def _phrase(text: str, spans: list[tuple[int, int]]) -> str:
    return " ".join(text[a:b].strip() for a, b in spans)


def _cut(text: str, spans: list[tuple[int, int]]) -> str:
    out, last = [], 0
    for start, end in spans:
        out.append(text[last:start])
        last = end
    out.append(text[last:])
    cleaned = _SPACES.sub(" ", " ".join(out))
    cleaned = _SPACE_BEFORE_PUNCT.sub(r"\1", cleaned)
    return _FILLER_EDGES.sub("", cleaned).strip()


def detect(normalized: str, *, has_action_verb: bool) -> TemporalCue | None:
    """Phân loại câu đã chuẩn hoá (chữ thường, giãn teencode). ``None`` = không có yếu tố thời gian
    cần chặn.

    Loại A/B/D chỉ áp cho câu có động từ điều khiển: "5 phút nữa nhắc tôi uống thuốc" không
    phải lệnh thiết bị, để nguyên cho các tầng sau. Câu trần (E) thì không cần động từ.
    """
    text = normalized.strip()
    if not text:
        return None
    view = TextView.of(text)
    if _RX_BARE.matches(view):
        return TemporalCue("bare", "", text)
    if not _RX_ANY_DUR.matches(view) and not _RX_VAGUE.matches(view) and not _RX_CLOCK.matches(view):
        return None

    past = _RX_PAST.spans(view)
    if past:
        rest = _cut(text, past)
        rest_view = TextView.of(rest)
        # Còn cụm thời gian khác sau khi bỏ phần quá khứ → phân loại tiếp trên phần còn lại.
        inner = detect(rest, has_action_verb=has_action_verb) if rest_view.raw else None
        return inner if inner is not None else TemporalCue("past", rest)

    if not has_action_verb:
        return None
    for kind, rx in (("clock", _RX_CLOCK), ("delay", _RX_DELAY), ("vague", _RX_VAGUE), ("duration", _RX_DURATION)):
        spans = rx.spans(view)
        if spans:
            return TemporalCue(kind, _cut(text, spans), _phrase(text, spans))  # type: ignore[arg-type]
    return None


_YES_HEAD = frozenset({"u", "um", "uh", "o", "ok", "oke", "okay", "duoc", "dong", "co", "vang", "da", "yes", "lam", "ngay"})
_NO_HEAD = frozenset({"khong", "thoi", "khoi", "no", "huy", "dung", "chua"})
_REPLY_FILLER = frozenset(
    {"y", "di", "luon", "nhe", "nha", "a", "ngay", "bay", "gio", "lam", "giup", "minh", "toi", "em", "anh", "chi",
     "nua", "can", "de", "sau", "vay", "the", "roi", "nhe", "oi", "ban", "cho", "voi", "khong"}
)


def _reply_tokens(normalized: str) -> list[str]:
    return re.findall(r"\w+", strip_diacritics(normalized.lower()))


def is_yes(normalized: str) -> bool:
    """Câu đồng ý NGẮN cho câu hỏi "làm ngay không?": "ừ", "ok làm đi", "có", "vâng ạ"."""
    tokens = _reply_tokens(normalized)
    if not tokens or tokens[0] not in _YES_HEAD:
        return False
    return all(t in _YES_HEAD or (t in _REPLY_FILLER and t != "khong") for t in tokens)


def is_no(normalized: str) -> bool:
    """Câu từ chối NGẮN: "không", "thôi", "không cần đâu", "khỏi"."""
    tokens = _reply_tokens(normalized)
    if not tokens or tokens[0] not in _NO_HEAD:
        return False
    return all(t in _NO_HEAD or t in _REPLY_FILLER or t == "dau" for t in tokens)


# ---------------------------------------------------------------------------
# Tính giờ chạy cho lệnh hẹn giờ (ADR-0014). Chỉ đọc cụm thời gian đã khớp ở trên.
# ---------------------------------------------------------------------------
AskKind = Literal["", "how_long", "what_time"]

# Số bằng chữ → giá trị. "sau" KHÔNG nằm trong bảng không dấu: "sau 10 phút" (giới từ) phải
# khác "sáu phút"; người gõ không dấu "sau phut" mất cách đọc "6 phút" — chấp nhận.
_DIGIT_WORD = {
    "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6,
    "bảy": 7, "tám": 8, "chín": 9,
    "mot": 1, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "bay": 7, "tam": 8, "chin": 9,
}
_TEN_WORD = frozenset({"mười", "mươi", "muoi"})
_HALF_WORD = frozenset({"nửa", "nua"})
_UNIT_SECONDS = {"phút": 60, "phut": 60, "p": 60, "tiếng": 3600, "tieng": 3600, "giờ": 3600, "gio": 3600,
                 "giây": 1, "giay": 1}
_HALF_UNIT = frozenset({"rưỡi", "ruoi"})
_TOKEN = re.compile(r"\d+(?:[.,]\d+)?|[^\W\d_]+", re.UNICODE)
_PERIOD_FOLDED = {"sang": "sang", "trua": "trua", "chieu": "chieu", "toi": "toi", "dem": "dem"}
_CLOCK_PARSE = re.compile(r"(?<!\d)(\d{1,2})\s*(?:gio|h|:)\s*(?:(\d{1,2})(?:\s*phut)?)?(?!\d)")


@dataclass(frozen=True, slots=True)
class When:
    """Kết quả tính giờ chạy: ``run_at`` (UTC) hoặc phải hỏi lại (``ask``)."""

    run_at: datetime | None
    ask: AskKind = ""
    # Ngày/buổi đã biết khi phải hỏi "mấy giờ?" ("tối nay" → 0, "toi").
    day_offset: int | None = None
    period: str | None = None


def _number(tokens: list[str]) -> float | None:
    """["hai", "mươi", "lăm"] → 25; ["mười"] → 10; ["nửa"] → 0.5. Không phải số → None."""
    if not tokens:
        return None
    if len(tokens) == 1 and re.fullmatch(r"\d+(?:[.,]\d+)?", tokens[0]):
        return float(tokens[0].replace(",", "."))
    if tokens == ["nửa"] or tokens == ["nua"]:
        return 0.5
    if tokens[0] in _TEN_WORD:
        if len(tokens) == 1:
            return 10
        if len(tokens) == 2 and tokens[1] in _DIGIT_WORD:
            return 10 + _DIGIT_WORD[tokens[1]]
        return None
    if tokens[0] not in _DIGIT_WORD:
        return None
    first = _DIGIT_WORD[tokens[0]]
    if len(tokens) == 1:
        return first
    if tokens[1] not in _TEN_WORD:
        return None
    if len(tokens) == 2:
        return first * 10
    if len(tokens) == 3 and tokens[2] in _DIGIT_WORD:
        return first * 10 + _DIGIT_WORD[tokens[2]]
    return None


def duration_seconds(text: str) -> int | None:
    """Thời lượng đầu tiên trong ``text`` tính bằng giây ("10 phút" → 600, "1 tiếng rưỡi" → 5400).

    Số mơ hồ ("vài phút", "mấy phút") → None: phải hỏi lại, không đoán.
    """
    tokens = _TOKEN.findall(text.lower())
    for i, token in enumerate(tokens):
        unit = _UNIT_SECONDS.get(token)
        if unit is None or i == 0:
            continue
        value = None
        for size in (3, 2, 1):  # lấy cụm số dài nhất đứng ngay trước đơn vị
            if i - size < 0:
                continue
            value = _number(tokens[i - size:i])
            if value is not None:
                break
        if value is None:
            continue
        if i + 1 < len(tokens) and tokens[i + 1] in _HALF_UNIT:
            value += 0.5
        seconds = int(round(value * unit))
        return seconds if seconds > 0 else None
    # "10phút" dính liền: tokenizer tách "10" và "phút" rồi, nên tới đây là không có số.
    return None


def _hour24(hour: int, period: str | None) -> int | None:
    if period is None:
        return None
    if period == "sang":
        return 0 if hour == 12 else hour
    if period == "trua":
        return hour if hour >= 10 else hour + 12
    if period in ("chieu", "toi"):
        return hour if hour >= 12 else hour + 12
    # đêm: "11 giờ đêm" = 23h, "2 giờ đêm" = 2h sáng
    if 6 <= hour < 12:
        return hour + 12
    return 0 if hour == 12 else hour


def _clock_parts(text: str) -> tuple[int | None, int, str | None, int | None]:
    """(giờ, phút, buổi, lệch ngày) trong cụm mốc giờ. Giờ None = chỉ có ngày/buổi ("tối nay")."""
    folded = strip_diacritics(text.lower())
    words = re.findall(r"[a-z]+", folded)
    period = next((_PERIOD_FOLDED[w] for w in words if w in _PERIOD_FOLDED), None)
    day: int | None = 1 if "mai" in words else (0 if "nay" in words else None)
    m = _CLOCK_PARSE.search(folded)
    if m is None:
        return None, 0, period, day
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if "ruoi" in words and m.group(2) is None:
        minute = 30
    if hour > 24 or minute > 59:
        return None, 0, period, day
    return hour % 24, minute, period, day


def _at(now_local: datetime, hour: int, minute: int, period: str | None, day: int | None) -> datetime | None:
    """Mốc (giờ địa phương) gần nhất trong tương lai khớp giờ/buổi/ngày đã nói."""
    base = now_local.replace(second=0, microsecond=0)
    if period is not None or hour > 12 or hour == 0:
        hours = [_hour24(hour, period) if period is not None else hour]
    else:
        hours = [hour, (hour + 12) % 24] if hour != 12 else [12]  # không nói buổi: sáng hoặc tối
    candidates: list[datetime] = []
    for h in hours:
        if h is None:
            continue
        offsets = [day] if day is not None else [0, 1]
        for off in offsets:
            at = base.replace(hour=h, minute=minute) + timedelta(days=off)
            if at > now_local:
                candidates.append(at)
    return min(candidates) if candidates else None


def resolve(cue: TemporalCue, now: datetime, tz: tzinfo) -> When:
    """Giờ chạy cho câu loại delay / clock / vague; không tính được thì nói cần hỏi gì."""
    if cue.kind == "delay":
        seconds = duration_seconds(cue.phrase)
        return When(now + timedelta(seconds=seconds)) if seconds else When(None, "how_long")
    if cue.kind == "clock":
        hour, minute, period, day = _clock_parts(cue.phrase)
        if hour is None:
            return When(None, "what_time", day_offset=day, period=period)
        at = _at(now.astimezone(tz), hour, minute, period, day)
        return When(at.astimezone(now.tzinfo) if at else None, "" if at else "what_time", day, period)
    return When(None, "how_long")


def resolve_answer(
    text: str,
    now: datetime,
    tz: tzinfo,
    *,
    asked: AskKind,
    day_offset: int | None = None,
    period: str | None = None,
) -> datetime | None:
    """Câu trả lời ngắn cho "bao lâu nữa?" ("10 phút", "9 giờ tối") hoặc "mấy giờ?" ("9 giờ", "21h")."""
    folded = strip_diacritics(text.lower())
    words = set(re.findall(r"[a-z]+", folded))
    if asked == "how_long" and (words & {"phut", "p", "tieng", "giay", "nua"}):
        seconds = duration_seconds(text)
        return now + timedelta(seconds=seconds) if seconds else None
    hour, minute, said_period, said_day = _clock_parts(text)
    if hour is None and asked == "what_time":
        digits = re.fullmatch(r"\s*(?:lúc\s+|luc\s+)?(\d{1,2})\s*[.!?]*\s*", text.lower())
        hour = int(digits.group(1)) if digits and int(digits.group(1)) <= 24 else None
    if hour is None:
        return None
    day = said_day if said_day is not None else day_offset
    at = _at(now.astimezone(tz), hour % 24, minute, said_period or period, day)
    return at.astimezone(now.tzinfo) if at else None
