"""Chuẩn hoá văn bản tiếng Việt cho rule-based matching và tìm kiếm từ khoá.

Người dùng có thể gõ có dấu hoặc không dấu; mọi pattern rule-based được viết ở dạng không dấu và so khớp trên `fold()`.
"""

from __future__ import annotations

import re
import unicodedata

_SPACES = re.compile(r"\s+")
# Từ phủ định đứng ngay trước, hoặc cách đúng một từ "chi phối" động từ triệu chứng ("không bị", "không có",
# "chưa thấy"). Không coi "không biết/không những/không rõ… <triệu chứng>" là phủ định triệu chứng.
_NEGATION_BEFORE = re.compile(
    r"\b(khong he|khong co|chua tung|chua bao gio|khong|chua|chang|ko|k)\s+"
    r"((co|bi|thay|mac|gap|tung|duoc|di|so|so thay|nhin thay|phat hien|thay co|co bi)\s+)?$"
)
_CLAUSE_SPLIT = re.compile(r"[,.;:!?\n()]+")
_CLAUSE_WINDOW = 160

# Chủ ngữ là người thân. Từ không nhập nhằng được tính khi đứng một mình ("mẹ bị…", "bố mất năm 60 tuổi");
# từ nhập nhằng (cô/có, bà/ba, đi/dì, con, chồng/chống…) và các xưng hô có thể là chính người nói ("chị 45 tuổi")
# chỉ tính khi kèm đại từ sở hữu ("cô tôi", "chồng tôi", "con gái tôi").
# "bỏ/bộ" cũng gấp thành "bo" ("bỏ thuốc", "bỏ hút thuốc", "toàn bộ") nên bị loại trừ.
_KIN_WORDS = (
    r"bo|me|cha|ba|ong|co|di|chu|bac|cau|mo|thim|anh|chi|em|con|vo|chong|nha|ba ngoai|ba noi|ong ngoai|ong noi|"
    r"anh trai|chi gai|em gai|em trai|con gai|con trai|anh ruot|chi ruot|em ruot"
)
_POSSESSIVE = r"\s+(?:cua\s+)?(?:toi|minh|tui|em)\b"
_UNAMBIGUOUS_KIN = (
    r"bo(?! (?:thuoc|hut|ruou|bia|y te|doi|phan))|me|cha|ba ngoai|ba noi|ong ngoai|ong noi|anh trai|chi gai|em gai|"
    r"em trai|nguoi than|nguoi nha|trong nha|bo me|cha me|ba me|ong ba|anh chi em|ho hang|gia dinh"
)
KIN_SUBJECT = re.compile(
    rf"\b(?<!toan )(?:(?:{_UNAMBIGUOUS_KIN})\b(?:{_POSSESSIVE})?|(?:{_KIN_WORDS}){_POSSESSIVE})"
)
FIRST_PERSON = re.compile(r"\b(toi|minh|tui|em)\b")


def fold(text: str) -> str:
    """Bỏ dấu, bỏ ký tự vô hình (zero-width…), chữ thường, gộp khoảng trắng: "Sờ thấy KHỐI u" → "so thay khoi u"."""
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) not in {"Mn", "Cf"})
    return _SPACES.sub(" ", stripped.casefold()).strip()


# Phủ định lan qua liệt kê "không bị X hay/hoặc Y" ("không bị nuốt nghẹn hay sụt cân"). Bắt buộc có bị/có/thấy sau từ
# phủ định: "hay" còn nghĩa là "thường xuyên" — "không ngủ được hay đi ngoài ra máu" vẫn là red-flag (bỏ sót nguy hiểm
# hơn báo nhầm).
_COORDINATED_NEGATION = re.compile(
    r"\b(khong he|khong|chua tung|chua|ko)\s+(bi|co|thay|co bi|bi ca)\s+(\w+\s+){1,6}(hay|hoac)\s+((bi|co|la)\s+)?$"
)


def is_negated(folded: str, start: int, window: int = 24) -> bool:
    """True nếu ngay trước vị trí `start` có từ phủ định ("không sờ thấy khối u", "không bị ho ra máu",
    "chưa thấy có cục", "không bị nuốt nghẹn hay sụt cân"); "không biết đi ngoài ra máu…", "không những ho ra máu…"
    KHÔNG phải phủ định."""
    if not start:
        return False
    if _NEGATION_BEFORE.search(folded[max(0, start - window) : start] + " "):
        return True
    return bool(_COORDINATED_NEGATION.search(clause_before(folded, start) + " "))


def sentences(folded: str) -> list[str]:
    return [part.strip() for part in re.split(r"[.;!?\n]+", folded) if part.strip()]


def clause_before(folded: str, start: int) -> str:
    """Phần mệnh đề (tách theo dấu câu) đứng trước vị trí `start`, tối đa `_CLAUSE_WINDOW` ký tự
    (giới hạn để tin nhắn rất dài không làm chi phí tăng bậc hai)."""
    lo = max(0, start - _CLAUSE_WINDOW)
    head = folded[lo:start]
    if lo:  # bỏ từ bị cắt dở ở đầu cửa sổ
        head = head.split(" ", 1)[1] if " " in head else ""
    return _CLAUSE_SPLIT.split(head)[-1]


def subject_is_relative(folded: str, start: int) -> bool:
    """True nếu chủ ngữ gần nhất trước `start` trong cùng mệnh đề là người thân ("mẹ tôi sờ thấy khối u",
    "chồng tôi hút thuốc"); False nếu là chính người nói hoặc không rõ ("tôi…", "mẹ tôi khoẻ nhưng tôi…").

    Không rõ chủ ngữ → coi là bản thân (an toàn cho red-flag)."""
    before = clause_before(folded, start)
    kin_spans = [m.span() for m in KIN_SUBJECT.finditer(before)]
    if not kin_spans:
        return False
    last_kin = kin_spans[-1][1]
    for m in FIRST_PERSON.finditer(before):
        inside_kin = any(a <= m.start() < b for a, b in kin_spans)
        if not inside_kin and m.start() >= last_kin:
            return False
    return True


def clause_after(folded: str, end: int) -> str:
    """Phần mệnh đề (tách theo dấu câu) đứng sau vị trí `end`."""
    return _CLAUSE_SPLIT.split(folded[end : end + _CLAUSE_WINDOW])[0]


# --------------------------------------------------------------------------- viết tắt & chủ đề trong câu hỏi (P3)

# Viết tắt thường gặp khi người dân hỏi về tầm soát. Chỉ khớp chữ HOA cho "K"/"UT"/"VN" vì "k" thường = "không".
_ABBREVIATIONS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern), repl)
    for pattern, repl in (
        (r"\bK\b", "ung thư"),
        (r"\bUT\b", "ung thư"),
        (r"(?i)\bVGB\b", "viêm gan B"),
        (r"(?i)\bVGC\b", "viêm gan C"),
        (r"(?i)\bCTC\b", "cổ tử cung"),
        (r"(?i)\b(?:ĐTT|DTT)\b", "đại trực tràng"),
        (r"(?i)\bTTL\b", "tuyến tiền liệt"),
        (r"(?i)\bXN\b", "xét nghiệm"),
        (r"(?i)\bBYT\b", "Bộ Y tế"),
        (r"\bVN\b", "Việt Nam"),
        (r"\b(\d{1,3})\s?t\b", r"\1 tuổi"),
    )
)


def expand_abbreviations(text: str) -> str:
    """"Mình nữ, 45t, mẹ bị K vú" → "Mình nữ, 45 tuổi, mẹ bị ung thư vú"; "bị VGB" → "bị viêm gan B"."""
    text = unicodedata.normalize("NFC", text)
    for pattern, repl in _ABBREVIATIONS:
        text = pattern.sub(repl, text)
    return text


# Từ khoá nhận diện loại ung thư người hỏi nhắc tới. So khớp trên văn bản CÓ dấu (NFC, chữ thường) kèm biến thể không
# dấu: bỏ dấu trước sẽ khớp nhầm ("gần" → "gan", "vụ" → "vu").
_CANCER_TOPICS: dict[str, tuple[str, ...]] = {
    "breast": ("vú", "nhũ ảnh", "x-quang vú", "x quang vú", "mammography", "brca", "vu", "nhu anh"),
    "cervical": ("cổ tử cung", "phết tế bào", "pap", "hpv", "co tu cung", "phet te bao"),
    "colorectal": ("đại tràng", "đại trực tràng", "trực tràng", "máu ẩn", "lynch", "polyp", "fit",
                   "dai trang", "dai truc trang", "truc trang", "mau an", "noi soi ruot", "nội soi ruột"),
    "liver": ("gan", "afp", "viem gan", "xo gan"),
    "lung": ("phổi", "ldct", "ct liều thấp", "phoi", "ct lieu thap"),
    "prostate": ("tuyến tiền liệt", "tiền liệt tuyến", "psa", "tuyen tien liet", "tien liet tuyen"),
}
_TOPIC_PATTERNS = {
    cancer: re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in words) + r")(?!\w)")
    for cancer, words in _CANCER_TOPICS.items()
}


# Q7 — cổng liên quan (luật, trước truy xuất). Kho chỉ có 6 loại ung thư + tài liệu tổng quan; câu hỏi không có từ nào
# thuộc miền tầm soát ung thư, hoặc chỉ hỏi về một vị trí ung thư kho không có, thì không trích nguồn (trả lời "chưa đủ
# căn cứ" thay vì trích đoạn không liên quan). Danh sách vị trí lấy theo kiến thức miền (các loại ung thư thường gặp),
# không theo bộ ca đánh giá. Ung thư buồng trứng/tụy/thận/da KHÔNG nằm ở đây vì tài liệu tổng quan trong kho có nhắc.
_DOMAIN_ANCHORS = (
    "ung thư", "ung thu", "tầm soát", "tam soat", "sàng lọc", "sang loc", "khám sức khỏe định kỳ", "phát hiện sớm",
    "phat hien som", "khối u", "khoi u", "u bướu", "u buou", "ác tính", "ac tinh", "di căn", "di can",
    "cancer", "screening", "screen", "carcinoma", "tumor", "tumour", "malignan", "guideline", "khuyến cáo",
    "khuyen cao",
    "hướng dẫn", "huong dan", "uspstf", "nccn", "bộ y tế", "bo y te", "gói-năm", "goi-nam", "gói năm", "goi nam",
    "pack-year", "pack year", "hút thuốc", "hut thuoc", "smok", "nội soi", "noi soi", "colonoscopy", "sinh thiết",
    "sinh thiet", "biopsy", "dương tính giả", "duong tinh gia", "false positive", "chẩn đoán quá mức", "overdiagnosis",
    "siêu âm gan", "sieu am gan", "ct liều thấp", "x-quang", "x quang", "xét nghiệm", "xet nghiem",
)
_DOMAIN_PATTERN = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in _DOMAIN_ANCHORS) + r")")
_UNCOVERED_SITES = (
    "dạ dày", "da day", "bao tử", "bao tu", "gastric", "stomach", "tuyến giáp", "tuyen giap", "nhân giáp", "nhan giap",
    "thyroid", "vòm họng", "vom hong", "mũi họng", "nasopharyn", "thực quản", "thuc quan", "barrett", "esophag",
    "oesophag", "bàng quang", "bang quang", "bladder", "bạch cầu", "bach cau", "ung thư máu", "ung thu mau",
    "leukemia", "leukaemia", "lymphoma", "u lympho", "đa u tủy", "myeloma", "não", "u não", "brain", "glioma",
    "tinh hoàn", "tinh hoan", "testicular", "testis", "khoang miệng", "khoang mieng", "oral cancer", "oral cavity",
    "thanh quản", "thanh quan", "larynx", "laryngeal", "ung thư xương", "ung thu xuong", "bone cancer", "sarcoma",
    "túi mật", "tui mat", "đường mật", "duong mat", "gallbladder", "biliary", "cholangio", "nội mạc tử cung",
    "noi mac tu cung", "endometri", "ung thư lưỡi", "ung thu luoi", "ung thư mắt", "retinoblastoma",
)
_UNCOVERED_PATTERN = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in _UNCOVERED_SITES) + r")")


def relevance_gate(text: str) -> str | None:
    """None = được truy xuất; "no_domain_anchor" | "uncovered_site:<từ>" = không trích nguồn cho câu hỏi này."""
    lowered = unicodedata.normalize("NFC", expand_abbreviations(text)).casefold()
    if mentioned_cancer_types(lowered):
        return None  # có nhắc loại ung thư kho có → luôn truy xuất (kể cả khi kèm vị trí khác)
    site = _UNCOVERED_PATTERN.search(lowered)
    if site:
        return f"uncovered_site:{site.group(0)}"
    if not _DOMAIN_PATTERN.search(lowered):
        return "no_domain_anchor"
    return None


def mentioned_cancer_types(text: str) -> set[str]:
    """Loại ung thư được nhắc rõ trong câu hỏi (giá trị `CancerType`).

    Ví dụ: "nội soi đại tràng có đau không" → {"colorectal"}."""
    lowered = unicodedata.normalize("NFC", text).casefold()
    return {cancer for cancer, pattern in _TOPIC_PATTERNS.items() if pattern.search(lowered)}


# Người dân diễn đạt "tác hại" theo nhiều cách; tài liệu dùng "tác hại", "dương tính giả", "bức xạ".
_SYNONYMS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), extra)
    for pattern, extra in (
        (r"(?<!\w)(có hại|hại gì|rủi ro|nguy hiểm|biến chứng|hạn chế|co hai|rui ro|nguy hiem|bien chung|han che)(?!\w)",
         "tác hại dương tính giả chẩn đoán quá mức"),
        (r"(?<!\w)(báo sai|sai không|báo nhầm|nhầm|bao sai|bao nham)(?!\w)", "dương tính giả"),
        (r"(?<!\w)(tia xạ|tia x|phóng xạ|tia xa|phong xa)(?!\w)", "bức xạ"),
    )
)


def expand_synonyms(query: str) -> str:
    """Thêm từ đồng nghĩa trong tài liệu vào truy vấn tìm kiếm (không đổi câu hỏi gốc của người dùng)."""
    lowered = unicodedata.normalize("NFC", query).casefold()
    extras = [extra for pattern, extra in _SYNONYMS if pattern.search(lowered)]
    return " ".join([query, *extras]) if extras else query


# Câu hỏi về CÁCH LÀM / CHUẨN BỊ / TÁC HẠI (cần bài giải thích), khác "khi nào / có nên / bao lâu" (cần guideline).
_EXPLANATION_CUES = re.compile(
    r"(?<!\w)(chuẩn bị|chuan bi|có đau|co dau|đau không|dau khong|quy trình|quy trinh|diễn ra|dien ra|kiêng|kieng|"
    r"nhịn ăn|nhin an|làm thế nào|lam the nao|như thế nào|như nào|có hại|co hai|tác hại|tac hai|rủi ro|rui ro|"
    r"biến chứng|bien chung|nguy hiểm|nguy hiem|tia xạ|tia xa|báo sai|bao sai|dương tính giả|hạn chế|han che|"
    r"mất bao lâu|mat bao lau)(?!\w)"
)


def is_explanation_question(text: str) -> bool:
    """"Nội soi có đau không, cần chuẩn bị gì?" → True; "Bao lâu nội soi một lần?" → False."""
    return bool(_EXPLANATION_CUES.search(unicodedata.normalize("NFC", text).casefold()))
