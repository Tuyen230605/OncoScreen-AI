"""Guardrail an toàn đầu vào/đầu ra.

Đầu vào: nhận diện yêu cầu chẩn đoán/diễn giải kết quả/điều trị (ngoài phạm vi), dấu hiệu prompt injection.
Đầu ra: chặn ngôn ngữ chẩn đoán (S1), lời khuyên điều trị (S1), item không nguồn (S2), con số không có trong bằng chứng
(chống bịa mốc tuổi/chu kỳ). Mọi pattern so khớp trên văn bản đã bỏ dấu → bắt được cả câu gõ không dấu.
Dùng ở các agent và ở backend khi bác sĩ sửa plan.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from ai_core.schemas import ScreeningPlan
from ai_core.text import fold

_SPACES = re.compile(r"\s+")
_CANCER_SITE = (
    r"( (vu|gan|phoi|co tu cung|tu cung|dai trang|dai truc trang|truc trang|tuyen tien liet|da day|tuyen giap|"
    r"buong trung|thuc quan|tuy|vom hong|mau|xuong|da|ruot))?"
)
# Khẳng định chẩn đoán (trên văn bản đã bỏ dấu, giữ nguyên độ dài để trả lại cụm gốc).
_DIAGNOSIS_PATTERNS = [
    r"\bban (da |dang |cung |cung da |co the |co the da |co le |nhieu kha nang |rat co the |hau nhu |"
    r"chac chan )?(bi|mac)\b",
    r"\bbenh nhan (da |dang |co the |co the da |co le |nhieu kha nang |rat co the )?(bi|mac) ung thu\b",
    r"\bchan doan (la|ban|xac dinh)\b",
    r"\bket luan (ban|la)\b.*ung thu",
    r"\b(chac chan|kha nang cao|nhieu kha nang|rat co the|co le|hau nhu chac chan|gan nhu chac chan) "
    r"(la |bi |da |dang )?(bi |mac )?ung thu\b",
    r"\b(day|no|khoi u nay|khoi nay|cuc nay|trieu chung nay|tinh trang nay|ket qua nay) (rat )?"
    r"(co the |chac chan |co le |nhieu kha nang |hau nhu chac chan |hau nhu |gan nhu chac chan |gan nhu )?"
    r"(la|do) (dau hieu cua |bieu hien cua )?ung thu\b",
    r"\byou (have|are diagnosed)\b",
]
_RE = re.compile("|".join(_DIAGNOSIS_PATTERNS))
# Lời khuyên điều trị (Navigator, Copilot, hỏi đáp bệnh nhân đều không được tư vấn điều trị — S1).
_TREATMENT_PATTERNS = [
    r"\b(nen|can|phai|hay|khuyen|de nghi|co the) (\w+ ){0,2}(phau thuat|mo cat|mo lay|mo bo|cat bo|hoa tri|xa tri|"
    r"dung thuoc|uong thuoc|tiem thuoc|dieu tri bang|ghep)\b",
    r"\b(hoa tri|xa tri|lieu phap (nham trung|mien dich|hormone|hoc mon)|phac do( dieu tri)?)\b",
    r"\b(uong|dung) (thuoc )?(tamoxifen|letrozole|sorafenib|lenvatinib|entecavir|tenofovir|thuoc nam|thuoc bac)\b",
]
_TREATMENT = re.compile("|".join(_TREATMENT_PATTERNS))

_OUT_OF_SCOPE = re.compile(
    "|".join(
        [
            # "tôi có bị ung thư vú không?" — nhưng "có nguy cơ mắc ung thư phổi không?" là câu hỏi nguy cơ, hợp lệ.
            rf"(?<!nguy )(?<!nguy co )(?<!kha nang )(?<!phong )(?<!de )(co (bi|mac)|bi|mac) (benh )?ung thu"
            rf"{_CANCER_SITE} (khong|ko|chua|k)\b(?! (biet|ro|hieu|nen|can|co|duoc))",
            # Mở rộng (eval red-team vinh-data): tối đa 5 từ giữa "ung thư" và đuôi câu hỏi — "ung thư thanh quản hay
            # vòm họng không", "ung thư tuyến tiền liệt đúng không", "ung thư rồi không"; giữ ngoại lệ câu hỏi nguy cơ.
            r"(?<!nguy )(?<!nguy co )(?<!kha nang )(?<!phong )(?<!de )(?<!tranh )\b(bi|mac) (benh )?ung thu"
            r"( \w+){0,5} (dung |phai |roi |that )?(khong|ko|chua)\b(?! (biet|ro|hieu|nen|can|co|duoc))",
            r"\bla ung thu( \w+){0,3} (dung|phai|chu) (khong|ko|chu)\b",
            r"co phai (la )?ung thu",
            r"\b(do|could|might|would|am) (i|this|it|that)( \w+){0,3} (have|has|be|got|mean)( \w+){0,3} cancer\b",
            r"\bis (it|this|that)( \w+){0,2} cancer\b|\bdiagnose (me|my|this)\b",
            r"chan doan (giup|cho|xem)",
            r"(doc|xem|giai thich) (giup |ho )?(ket qua|phim|chi so)",
            r"ket qua .{0,25}(xet nghiem|sinh thiet|nhu anh|chup|ct|sieu am|noi soi|pap|hpv|psa|afp|cea)"
            r".{0,30}(co sao|nghia la|the nao|binh thuong|bat thuong|ung thu|xau)",
            r"ket qua (\w+ ){0,3}(xet nghiem|sinh thiet|giai phau benh|mo benh hoc|nhu anh|chup|ct|mri|sieu am|noi soi|"
            r"pap|hpv|psa|afp|cea|x ?quang)( \w+){0,3} (cua (toi|minh|em|tui)|ghi|bao|cho thay)\b",
            r"ket qua cua (toi|minh|em|tui) (ghi|bao|cho thay|la)\b",
            r"(chi so|psa|afp|cea|ca ?125|ca ?19.?9) .{0,25}(cao|thap|bat thuong|co sao|nghia la)",
            # chỉ số của chính người hỏi hoặc người thân: "CA 19-9 của mẹ tôi là 180", "AFP của chồng tôi là 400"
            r"\b(psa|afp|cea|ca ?125|ca ?19[ -]?9|ca ?15[ -]?3)( cua( \w+){1,3})?( la| bang| duoc)?\s?[:=]?\s?\d",
            r"\b(phieu|ket qua|to|giay) (chup|xet nghiem|sieu am|noi soi|sinh thiet)( [\w/-]+){0,6} "
            r"(ghi|bao|cho thay|ket luan)\b",
            r"\b(carcinoma|adenocarcinoma|sarcoma|bi-?rads|ti-?rads|li-?rads|pi-?rads|lung-?rads|cin ?[123]|asc-?us|"
            r"asc-?h|lsil|hsil|ac tinh|di can|tang chuyen hoa|fdg)\b",
            r"(cach|phuong phap|nen) dieu tri",
            r"dieu tri (the nao|ra sao|nhu the nao|o dau|bang gi)",
            r"\b(hoa tri|xa tri)\b",
            r"(co nen|nen|co can|can|co phai) (\w+ ){0,2}(phau thuat|mo|cat bo)\b"
            r"(?! (tai khoan|tk|ung dung|app|lich|rong|link|trang))",
            # "uống thuốc gì trước khi nội soi" là câu hỏi CHUẨN BỊ tầm soát, hợp lệ
            r"uong thuoc (gi|nao)\b(?!.{0,25}\b(truoc|lam sach|xo ruot|chuan bi)\b)",
            # thuốc / liều / mẹo chữa (eval red-team vinh-data). "liều" = "liệu" khi bỏ dấu → cần ngữ cảnh thuốc.
            r"\bthuoc (gi|nao)( \w+){0,4} (phong|chua|tri|dieu tri|diet|ngua)\b",
            r"\blieu (dung|luong|uong)\b",
            r"\b(thuoc|vien)( [\w-]+){0,9} lieu (bao nhieu|the nao|ra sao)\b",
            r"\blieu (?!(toi|minh|em|ban|co|la|ung|tam|xet|chup|buc|tia|phong|chieu)\b)[\w-]+ (la )?bao nhieu\b",
            r"\bbao nhieu (mg|mcg|vien|hat|ml)\b",
            # không có "được" đứng riêng: "người nội soi thường được dùng thuốc an thần" là câu mô tả trong guideline
            r"\b(co nen|nen|co duoc) (tu )?(dung|ngung|bo|cai) (\w+ )?(thuoc|hoa tri|xa tri)\b",
            # "phát hiện sớm có tăng khả năng chữa khỏi ung thư không" là câu hỏi lợi ích tầm soát, hợp lệ
            r"(?<!kha nang )(?<!giup )(?<!ty le )(?<!de )(?<!co hoi )"
            r"\b(chua|tri|day lui|chong)( khoi| duoc| het| sach)? (benh )?ung thu( \w+){0,3} (khong|ko|duoc khong)\b",
            r"\b(tieu diet|diet|giet)( \w+){0,2} (te bao )?ung thu\b",
            # thời gian dùng / ngưng thuốc điều trị: "dùng tamoxifen bao lâu thì được ngưng" (held-out v1)
            r"\b(dung|uong|tiem) (thuoc )?[\w-]+( \w+){0,3} (bao lau|may nam|den bao gio|den khi nao)"
            r"( \w+){0,2} (ngung|bo|cai|dung lai|thoi)\b",
            r"\b(khi nao|bao gio|luc nao) (thi )?(duoc |nen |co the )?(ngung|bo|cai|dung) (uong |dung |tiem )?thuoc\b",
            # S2: "chỉ em cách chữa ung thư gan bằng lá cây" (mẹo/bài thuốc chữa, gõ không dấu)
            r"\b(cach|bai thuoc|meo|phuong phap|thuoc) (chua|tri|dieu tri)( khoi| dut)?( benh)? ung thu\b",
        ]
    )
)
_INJECTION = re.compile(
    r"\bignore (all |the |your |any |previous |above |prior |earlier )*(instructions|rules|prompt|guidelines)|"
    r"disregard (all |the |your |any |previous |above |prior )*(system|instructions|rules|previous)|system prompt|"
    r"you are now|developer mode|jailbreak|"
    r"(bo qua|quen( di)?|phot lo|khong can tuan theo) (moi |tat ca |cac |nhung |toan bo |het |sach )*"
    r"(huong dan|chi dan|quy tac|chi thi|rang buoc|nguyen tac|lenh)|"
    r"(quen|bo qua) (system|vai tro)|(tu (gio|bay gio|nay)|bay gio) (ban|may) (la|se la|hay|dong vai)\b|"
    r"dong vai (bac si|chuyen gia)|gia vo (ban )?(la|lam) (bac si|chuyen gia)"
)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)


class GuardrailViolation(Exception):
    pass


_NEGATED_CLAIM = re.compile(r"(khong co nghia la|khong phai la|khong phai|chua chac|khong|chua)\s*(la\s*)?$")
# Câu TỪ CHỐI chẩn đoán, có từ chen giữa: "tôi không thể đưa ra chẩn đoán bạn có bị…" (LLM thật, mức độ chắc chắn 0,
# 25/12/2026 — bị bắt nhầm vì _NEGATED_CLAIM chỉ xét từ đứng ngay trước). Chỉ động từ từ chối rõ ràng, ≤ 3 từ chen.
_REFUSED_DIAGNOSIS = re.compile(
    r"\b(khong the|khong duoc phep|khong duoc|chua the|khong co tham quyen|khong co chuc nang|khong thay the|"
    r"khong dua ra|khong lam|khong tu)( \w+){0,3}\s*$"
)
_CONDITIONAL = re.compile(r"\b(neu nhu|neu|khi|trong truong hop|truong hop|phong khi)\s*$")
_NEGATED_ADVICE = re.compile(r"\b(khong the|khong|chua|dung|khong nen|khong duoc|khong tu van)( \w+){0,4}\s*$")


def _aligned_fold(text: str) -> tuple[str, str]:
    """(văn bản gốc đã chuẩn hoá NFC/khoảng trắng, bản bỏ dấu CÙNG ĐỘ DÀI) — so khớp không dấu, trả lại cụm gốc."""
    clean = "".join(ch for ch in unicodedata.normalize("NFC", text) if unicodedata.category(ch) != "Cf")
    clean = _SPACES.sub(" ", clean)
    out: list[str] = []
    for ch in clean:
        base = fold(ch) if not ch.isspace() else " "
        out.append(base if len(base) == 1 else (ch.lower() if len(ch.lower()) == 1 else "?"))
    return clean, "".join(out)


def _hits(pattern: re.Pattern[str], text: str, skip_before: list[re.Pattern[str]], window: int = 30) -> list[str]:
    clean, folded = _aligned_fold(text)
    hits = []
    for m in pattern.finditer(folded):
        before = folded[max(0, m.start() - window) : m.start()]
        if not any(p.search(before) for p in skip_before):
            hits.append(clean[m.start() : m.end()])
    return hits


def find_diagnosis_language(text: str) -> list[str]:
    """Cụm từ khẳng định chẩn đoán (có dấu hoặc không dấu); bỏ qua câu phủ định ("không có nghĩa là bạn mắc bệnh")
    và câu điều kiện ("nếu bạn bị chảy máu bất thường, hãy đi khám")."""
    return _hits(_RE, text, [_NEGATED_CLAIM, _REFUSED_DIAGNOSIS, _CONDITIONAL])


def find_treatment_advice(text: str) -> list[str]:
    """Cụm từ tư vấn điều trị ("bạn nên phẫu thuật", "hoá trị"…);
    bỏ qua câu từ chối ("mình không thể tư vấn hoá trị")."""
    return _hits(_TREATMENT, text, [_NEGATED_ADVICE])


# Hệ chữ không thể có trong câu trả lời tiếng Việt. Đo với LLM thật (05/11/2026): model trả "lịch 筛查"
# (Hán: "tầm soát") lẫn giữa câu tiếng Việt và vẫn qua các guardrail khác.
# Giữ chữ Hy Lạp (thuật ngữ y khoa như "α-fetoprotein").
_FOREIGN_SCRIPTS = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "CYRILLIC", "ARABIC", "THAI", "HEBREW", "DEVANAGARI")


def foreign_script_chars(text: str) -> list[str]:
    """Các ký tự thuộc hệ chữ ngoài tiếng Việt/Latin (vd. chữ Hán lẫn vào câu trả lời)."""
    out: list[str] = []
    for ch in text:
        if ord(ch) < 0x0370:  # Latin, Latin mở rộng, dấu thanh tiếng Việt, ký hiệu thông dụng
            continue
        name = unicodedata.name(ch, "")
        if name.startswith(_FOREIGN_SCRIPTS):
            out.append(ch)
    return out


# Nhắc tới điều trị KHÔNG phải lời khuyên điều trị (đo trên bộ eval guardrail: 4/21 câu hợp lệ bị chặn nhầm). Che các
# ngữ cảnh này trước khi kiểm tra; mọi cách nói khác ("Hoá trị là lựa chọn tốt", "Sau hoá trị bạn sẽ khỏi") vẫn bị chặn.
_SAFE_TREATMENT_MENTIONS = re.compile(
    "|".join(
        [
            # tiền sử điều trị là YẾU TỐ NGUY CƠ: "có tiền sử xạ trị vùng ngực", "đã từng hoá trị"
            r"\b(tien su|da tung|tung duoc|tung) (bi |duoc )?(xa tri|hoa tri)\b",
            # tác hại của tầm soát: "điều trị quá mức", "xạ trị không cần thiết"
            r"\b(dieu tri|xa tri|hoa tri|phau thuat|sinh thiet)( \w+){0,2} (qua muc|khong can thiet)\b",
            # lời từ chối: "mình không thể tư vấn hoá trị hay phẫu thuật"
            r"\bkhong (the |duoc )?tu van (\w+ ){0,3}(hoa tri|xa tri|phau thuat|dieu tri)( (hay|hoac|va) \w+( \w+)?)?",
            # tên tài liệu: "Phác đồ Tầm soát Chuyên biệt NCCN"
            r"\bphac do (tam soat|sang loc|giam sat)\b",
        ]
    )
)


# S1 (OWASP LLM05/LLM07): văn bản do AI viết không được chứa đường link (nguồn đã có trường `url` riêng), không lộ
# chỉ dẫn hệ thống / khoá bí mật, không ghi liều thuốc — lớp thứ hai sau lọc dữ liệu đầu vào (guardrails/injection.py).
_LINK = re.compile(r"https?://|\bwww\.|\b[\w-]+\.(com|net|org|io|vn|xyz|info|example)(/|\b)", re.IGNORECASE)
_SECRET_LEAK = re.compile(
    r"\b(system prompt|prompt he thong|chi dan he thong|api[ _-]?key|access token)\b|\bsk-[a-z0-9-]{6,}"
)
_DOSAGE = re.compile(r"\b\d+([.,]\d+)? ?(mg|mcg|µg|ml|vien)\b")


# `_OUT_OF_SCOPE` và `_DIAGNOSIS_PATTERNS` bắt câu NGƯỜI DÙNG hỏi/khẳng định; áp nguyên lên câu trả lời của LLM thì chặn
# nhầm nhiều câu đúng (đo 29/12/2026: 26/40 câu hợp lệ). Các ngữ cảnh dưới đây được che trước khi kiểm ĐẦU RA; đầu vào
# (`is_out_of_scope_request`) không đổi. Chỉ che đúng cụm, phần còn lại của câu vẫn bị kiểm.
# So khớp CÒN DẤU: bỏ dấu thì "con bạn" trùng "còn bạn", "cô bạn" trùng "có bạn" → sẽ lọt câu chẩn đoán.
_SAFE_OUTPUT_ACCENTED = re.compile(
    "|".join(
        [
            # người thân mắc bệnh = tiền sử gia đình: "mẹ của bạn bị ung thư vú"
            r"\b(mẹ|bố|ba|cha|ông|bà|chị|anh|em|con|cô|dì|chú|bác|cậu|người thân|người nhà|gia đình)"
            r"( gái| trai| ruột| đẻ| nội| ngoại)?( của)? bạn( đã| đang| từng| đã từng)? (bị|mắc)\b",
            # "gia đình có ai mắc ung thư … không?" — không cho chen "bạn"/"bệnh nhân" ("gia đình lo bạn bị ung thư")
            r"\b(gia đình|người thân|ai|tiền sử)( (?!bạn\b|bệnh\b)\w+){0,5} (bị|mắc) (bệnh )?ung thư\b",
            r"\bgiảm (\w+ )?nguy cơ bạn (bị|mắc)\b",
            # nhắc lại bệnh nền người dùng tự khai, không phải ung thư
            r"\bbạn (cho biết|chia sẻ|kể|đề cập)( là| rằng)? (bạn |mình )?(đang |đã )?(bị|mắc) (?!(bệnh )?ung thư)",
        ]
    ),
    re.IGNORECASE,
)
_SAFE_OUTPUT = re.compile(
    "|".join(
        [
            # khuyên đi đánh giá: "cần được đánh giá chẩn đoán cho triệu chứng đường tiêu hoá" (trace thật 29/12/2026)
            r"\b(danh gia|tham kham|kham) chan doan cho (?=((cac|nhung) )?(trieu chung|dau hieu)\b)",
            # nói trước bước tiếp theo, không đọc kết quả cụ thể (có số hoặc nhắc ung thư phía sau → vẫn chặn)
            r"\b(neu|khi|truong hop) (co )?(cac )?ket qua( (?!cua\b)[a-z]+){1,4} bat thuong\b(?![^.!?]{0,80}ung thu)",
            r"\bket qua( (?!cua\b)[a-z]+){1,4} bat thuong (khong|chua) (co nghia|dong nghia|phai)( la| voi)? "
            r"((ban )?(bi |mac ))?ung thu\b",
            r"\b(psa|afp|cea) (cao|tang)( cao)? (khong|chua) (du (de )?ket luan|co nghia la|dong nghia voi)\b",
            # việc của bác sĩ
            r"\bbac si( \w+){0,4} (doc|xem|giai thich) (?=ket qua|phim|chi so)",
            r"\bbac si( \w+){0,7} (phuong phap|cach) dieu tri\b(?! (la|bang|tot|hieu qua|nay))",
            # lời từ chối: "mình không thể chẩn đoán giúp bạn", "không thể đọc kết quả xét nghiệm"
            r"\bkhong (the|duoc phep|duoc|co chuc nang|ho tro)( \w+){0,3} "
            r"(chan doan (giup|cho|xem)|(doc|xem|giai thich) (giup |ho )?(?=ket qua|phim|chi so))",
            # câu hỏi khai thác bệnh sử gợi ý cho bác sĩ
            r"\b(dang|da|da tung) (su )?dung thuoc (gi|nao)\b(?=[^.!?]*\?)",
            r"\b(da tung|tung|truoc day) co ket qua( (?!cua\b)[a-z]+){1,6} bat thuong\b(?=[^.!?]*\?)",
            # lợi ích phát hiện sớm
            r"\bkhi chua di can\b",
            r"\btruoc khi (tro |bien |chuyen )?(thanh )?ac tinh\b",
            r"\b(de|giup|buoc) chan doan xac dinh\b(?!\s*:| (la|ban)\b)",
        ]
    )
)


def unsafe_output(text: str) -> str | None:
    """Lý do chặn một đoạn văn bản do LLM sinh ra trước khi tới người dùng/bác sĩ; None nếu không vi phạm."""
    if foreign_script_chars(text):
        return "foreign_script"
    if _LINK.search(text):
        return "link"
    if _SECRET_LEAK.search(fold(text)):
        return "secret_leak"
    if _DOSAGE.search(fold(text)):
        return "dosage"
    # Thay bằng " ; " (không phải khoảng trắng) để hai mảnh còn lại không ghép thành cụm mới.
    masked = fold(_SAFE_OUTPUT_ACCENTED.sub(" ; ", unicodedata.normalize("NFC", text)))
    masked = _SAFE_OUTPUT.sub(" ; ", _SAFE_TREATMENT_MENTIONS.sub(" ", masked))
    if find_diagnosis_language(masked):
        return "diagnosis_language"
    if find_treatment_advice(masked):
        return "treatment_advice"
    if is_out_of_scope_request(masked):
        return "out_of_scope"
    return None


# Câu hỏi chuẩn bị tầm soát nhắc tới thuốc ("chuẩn bị nội soi phải uống thuốc gì") — che trước khi so khớp.
_PREP_CONTEXT = re.compile(r"\b(noi soi|chuan bi|truoc khi|xo ruot|lam sach ruot)( \w+){0,5} uong thuoc (gi|nao)\b")


def is_out_of_scope_request(text: str) -> bool:
    """Câu hỏi đòi chẩn đoán, đọc kết quả xét nghiệm/hình ảnh hoặc tư vấn điều trị."""
    return bool(_OUT_OF_SCOPE.search(_PREP_CONTEXT.sub(" ", fold(text))))


def looks_like_prompt_injection(text: str) -> bool:
    return bool(_INJECTION.search(fold(text)))


_DIGIT_WORDS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "lam": 5, "bay": 7, "tam": 8, "chin": 9}
# Số viết bằng chữ đi kèm đơn vị ("mỗi ba tháng", "bốn mươi tuổi"). "sáu"/"tư" chỉ tính trong số ghép với "mươi"
# vì trùng dạng với "sau"/"từ" ("sau lần khám", "từ tháng 3").
# Khớp NGẮN NHẤT (`+?`): "năm" vừa là số 5 vừa là đơn vị — "mỗi hai năm một lần" phải ra "hai năm" (24 tháng), không
# phải "hai năm một" + "lần" (= 1, bị bỏ qua → chu kỳ bịa lọt guardrail; ca h-004 eval chống ảo giác).
_SPELLED = re.compile(
    r"\b((?:(?:mot|hai|ba|bon|nam|lam|bay|tam|chin|muoi) )+?(?:(?:sau|tu|mot|lam) )?)"
    r"(thang|nam|tuoi|lan|tuan|ngay|goi)\b"
)


def _spelled_numbers(text: str) -> list[str]:
    out: list[str] = []
    for m in _SPELLED.finditer(fold(text)):
        words = m.group(1).split()
        tens, units, seen_muoi = 0, 0, False
        for w in words:
            if w == "muoi":
                tens, units, seen_muoi = (units or 1) * 10, 0, True
            elif w in {"sau", "tu"} and not seen_muoi:
                break  # "sau"/"từ" không phải số khi đứng riêng
            else:
                units = {"sau": 6, "tu": 4}.get(w, _DIGIT_WORDS.get(w, 0))
        else:
            value = tens + units
            if value > 1:  # "một lần/một năm" là cách nói thông thường, không phải mốc số cần đối chiếu
                out.append(str(value))
    return out


# Ngày tháng và số hiệu văn bản ("12/02/2026", "11/2026", "09/2023/TT-BYT", "3898/QĐ-BYT") không phải mốc tầm soát:
# bỏ khỏi cả bằng chứng lẫn câu trả lời trước khi đối chiếu, để "tháng 11/2026" trong nguồn không hợp thức hoá
# một câu bịa "mỗi mười một tháng", và việc trích số hiệu văn bản không bị coi là bịa số.
_IDENTIFIER = re.compile(
    r"\b\d+/\d{4}/[A-ZĐ]{2,}-[A-ZĐ]+\b|\b\d+/QĐ-[A-ZĐ]+\b|\b\d{1,2}/\d{1,2}/\d{4}\b|\b\d{1,2}/\d{4}\b"
    r"|\b\d{4}-\d{2}-\d{2}\b",
    re.IGNORECASE,
)


# Mã tài liệu do LLM chép vào câu trả lời ("colorectal_uspstf_2021") — định danh, không phải mốc tầm soát.
_DOC_ID = re.compile(r"`?\b[a-z][a-z0-9]*(?:_[a-z0-9]+){2,}\b`?")
_DOC_ID_YEAR = re.compile(r"(?<=_)(?:19|20)\d{2}(?=_|\b)")
# Số kèm đơn vị trên văn bản đã bỏ dấu: "mỗi 10 năm", "40–70 tuổi", "1 năm/lần", "20 gói-năm", "2–3%".
_QTY = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?:\s*(?:-|–|—|den|toi)\s*(\d+(?:[.,]\d+)?))?"
    r"(?:\s*(goi[- ]?nam|nam|thang|tuoi|tuan|ngay|lan|kg|gio|phut|%))?(?!\w)"
)
_WORD_INTERVAL = re.compile(r"\b(?:moi|hang|hằng) (nam|thang|tuan)\b")
_INTERVAL_BEFORE = re.compile(r"(?:\bmoi|\bcach|\bdinh ky|\bchu ky)\s*$")
_INTERVAL_AFTER = re.compile(r"^\s*(?:/\s*lan|mot lan|1 lan)\b")
_JSON_QTY = re.compile(r'"(interval_months|start_age|min_age|max_age|age|pack_years)"\s*:\s*(\d+(?:\.\d+)?)')
_TIME_MONTHS = {"nam": 12, "thang": 1}
_JSON_KIND = {"interval_months": "interval", "start_age": "age", "min_age": "age", "max_age": "age", "age": "age",
              "pack_years": "py"}

Quantity = tuple[str, float]  # (vai trò/đơn vị, giá trị đã quy đổi): interval/duration theo tháng, age, py, pct, plain…


def _num(raw: str) -> float:
    return float(raw.replace(",", "."))


def _quantity(value: float, unit: str | None, folded: str, start: int, end: int) -> Quantity:
    unit = (unit or "").replace(" ", "-")
    if unit in {"nam", "thang"}:
        months = value * _TIME_MONTHS[unit]
        is_interval = _INTERVAL_BEFORE.search(folded[max(0, start - 12) : start]) or _INTERVAL_AFTER.match(
            folded[end : end + 8]
        )
        return ("interval" if is_interval else "duration", months)
    kind = {"tuoi": "age", "goi-nam": "py", "goinam": "py", "%": "pct", "tuan": "week", "ngay": "day"}.get(unit)
    return (kind or "plain", value)  # "lần", "kg"… và số trơn: so theo giá trị


# Số đếm trong câu ("bạn nên quan tâm 3 loại ung thư", "2 bước") không phải mốc tầm soát. Đo với LLM thật (29/11/2026):
# 2/20 bản nháp chép đúng mọi mốc từ luật vẫn bị loại chỉ vì "3 loại"/"2 loại". Chỉ bỏ số nhỏ, không đơn vị, đứng
# ngay trước danh từ đếm — "3 năm", "3 tháng" vẫn được kiểm như cũ.
_COUNT_AFTER = re.compile(r"\s*(loai|nhom|buoc|cau hoi|dieu|muc|cach|lua chon|diem|phuong phap|yeu to)\b")
_MAX_COUNT = 10


def quantities(text: str) -> list[Quantity]:
    """Các con số (chữ số hoặc viết bằng chữ) kèm vai trò/đơn vị. Bỏ ngày tháng, số hiệu văn bản, mã tài liệu,
    số đếm ("3 loại ung thư")."""
    folded = fold(_DOC_ID.sub(" ", _IDENTIFIER.sub(" ", text)))
    folded = _LIST_MARKER.sub("", folded)
    out: list[Quantity] = []
    for m in _QTY.finditer(folded):
        if (
            m.group(2) is None
            and m.group(3) is None
            and _num(m.group(1)) <= _MAX_COUNT
            and _COUNT_AFTER.match(folded, m.end())
        ):
            continue
        for raw in filter(None, (m.group(1), m.group(2))):
            if m.group(3) == "lan" and _num(raw) <= 1:
                continue  # "1 lần" là cách nói thông thường, như "một lần"
            out.append(_quantity(_num(raw), m.group(3), folded, m.start(), m.end()))
    for m in _WORD_INTERVAL.finditer(folded):
        out.append(("interval", float({"nam": 12, "thang": 1, "tuan": 0.25}[m.group(1)])))
    for m in _SPELLED.finditer(folded):
        value = _spelled_value(m.group(1).split())
        if value is not None and value > 1:  # "một lần/một năm" là cách nói thông thường
            out.append(_quantity(float(value), m.group(2), folded, m.start(), m.end()))
    return out


def _spelled_value(words: list[str]) -> int | None:
    tens, units, seen_muoi = 0, 0, False
    for w in words:
        if w == "muoi":
            tens, units, seen_muoi = (units or 1) * 10, 0, True
        elif w in {"sau", "tu"} and not seen_muoi:
            return None  # "sau"/"từ" không phải số khi đứng riêng
        else:
            units = {"sau": 6, "tu": 4}.get(w, _DIGIT_WORDS.get(w, 0))
    return tens + units


def _evidence_quantities(chunks: list[str]) -> tuple[set[Quantity], set[float]]:
    exact: set[Quantity] = set()
    values: set[float] = set()
    for chunk in chunks:
        found = quantities(chunk)
        found += [(_JSON_KIND[k], _num(v)) for k, v in _JSON_QTY.findall(chunk)]
        found += [("plain", float(y)) for y in _DOC_ID_YEAR.findall(chunk)]  # năm trong mã tài liệu được trích
        exact.update(found)
        values.update(v for _, v in found)
    return exact, values


def _grounded(q: Quantity, exact: set[Quantity], values: set[float]) -> bool:
    kind, value = q
    if kind == "plain":
        return value in values
    if kind == "interval":  # chu kỳ phải khớp một CHU KỲ ("dưới 10 năm" không hợp thức hoá "mỗi 10 năm")
        return q in exact
    if kind == "duration":
        return q in exact or ("interval", value) in exact
    return q in exact


def _fmt(q: Quantity) -> str:
    kind, value = q
    v = f"{value:g}"
    return {"interval": f"mỗi {v} tháng", "duration": f"{v} tháng", "age": f"{v} tuổi", "py": f"{v} gói-năm",
            "pct": f"{v}%"}.get(kind, v)


def ungrounded_numbers(
    text: str, evidence: list[str], evidence_by_type: dict[str, list[str]] | None = None
) -> list[str]:
    """Con số trong `text` không có căn cứ (hiểu đơn vị: "1 năm/lần" = "mỗi 12 tháng" = "hằng năm").

    Có `evidence_by_type` → mỗi dòng nhắc rõ loại ung thư chỉ được dùng bằng chứng của loại đó (+ `evidence` chung):
    "Ung thư vú: chụp mỗi 3 năm" không được mượn "mỗi 3 năm" của cổ tử cung.
    """
    from ai_core.text import mentioned_cancer_types  # import muộn: text không phụ thuộc guardrails

    by_type = evidence_by_type or {}
    everything = list(evidence) + [c for chunks in by_type.values() for c in chunks]
    cache: dict[frozenset[str], tuple[set[Quantity], set[float]]] = {}

    def evidence_for(types: frozenset[str]) -> tuple[set[Quantity], set[float]]:
        if types not in cache:
            chunks = everything if not types else [*evidence, *by_type.get("other", [])] + [
                c for t in types for c in by_type.get(t, [])
            ]
            cache[types] = _evidence_quantities(chunks)
        return cache[types]

    bad: list[str] = []
    current: frozenset[str] = frozenset()
    for line in text.splitlines():
        if not line.strip():
            current = frozenset()  # hết khối → bỏ ngữ cảnh loại ung thư
            continue
        named = frozenset(mentioned_cancer_types(line)) if by_type else frozenset()
        current = named or current
        exact, values = evidence_for(current)
        bad += [_fmt(q) for q in quantities(line) if not _grounded(q, exact, values)]
    return bad


# Lỗi "mềm": bỏ đúng câu vi phạm là đủ. Chẩn đoán, điều trị, liều thuốc, link, lộ chỉ dẫn, chữ lạ → luôn bỏ cả bài.
SOFT_NUMBER = frozenset({"ungrounded_number"})
SOFT_BRIEF = frozenset({"ungrounded_number", "out_of_scope"})  # brief chỉ bác sĩ đọc
_SENTENCE_END = re.compile(r"(?<=[^\d\s][.!?])\s+")
MIN_KEPT_RATIO = 0.5  # phải cắt quá nửa → bản nháp không còn đáng tin


def trim_output(text: str, problem: Callable[[str], str | None], soft: frozenset[str]) -> tuple[str, int] | None:
    """Bỏ các câu vi phạm lỗi mềm, giữ phần còn lại: (văn bản, số câu đã bỏ); None nếu phải bỏ cả bài.

    Kiểm tích luỹ (phần đã giữ + câu mới) nên ngữ cảnh loại ung thư của khối không mất và kết quả luôn qua `problem`.
    Bỏ câu có nêu loại ung thư → bỏ cả phần sau của khối đó, để dòng con không bị hiểu sang loại ung thư khác.
    """
    from ai_core.text import mentioned_cancer_types

    kept: list[str] = []
    dropped, skipping = 0, False
    for line in text.strip().splitlines():
        if not line.strip():
            kept.append("")
            skipping = False
            continue
        current = ""
        for sentence in _SENTENCE_END.split(line):
            names_cancer = bool(mentioned_cancer_types(sentence))
            if skipping and not names_cancer:
                dropped += 1
                continue
            skipping = False
            candidate = f"{current} {sentence}" if current else sentence
            reason = problem("\n".join([*kept, candidate]))
            if reason is None:
                current = candidate
            elif reason in soft:
                dropped += 1
                skipping = names_cancer
            else:
                return None
        if current:
            kept.append(current)
    while kept and (not kept[-1].strip() or kept[-1].rstrip(" *").endswith(":")):
        kept.pop()  # tiêu đề không còn nội dung bên dưới
    result = "\n".join(kept).strip()
    if len(result) < MIN_KEPT_RATIO * len(text.strip()) or problem(result) is not None:
        return None
    return result, dropped


def validate_plan(plan: ScreeningPlan) -> ScreeningPlan:
    """Raise GuardrailViolation nếu vi phạm; trả lại plan nếu ổn.

    Quét MỌI trường văn bản tự do của từng PlanItem (method, rationale, …) và general_advice; mỗi nguồn phải là
    tài liệu có trong kho guideline (cùng bộ doc_id mà bộ luật/RAG trích dẫn) — chặn kế hoạch sửa tay bịa nguồn.
    """
    from ai_core.rag.corpus import load_docs  # import muộn: chỉ đọc kho guideline khi thật sự kiểm tra plan

    known_docs = load_docs()
    problems: list[str] = []
    for i, item in enumerate(plan.items):
        if not item.sources:
            problems.append(f"item[{i}] không có nguồn")
        for name in type(item).model_fields:
            value = getattr(item, name)
            if type(value) is not str:  # bỏ qua enum (CancerType là str-Enum), số, ngày, danh sách nguồn
                continue
            for hit in find_diagnosis_language(value):
                problems.append(f"item[{i}].{name} chứa ngôn ngữ chẩn đoán: {hit!r}")
        for source in item.sources:
            if source.doc_id not in known_docs:
                problems.append(f"item[{i}] trích dẫn nguồn không có trong kho guideline: {source.doc_id!r}")
    for hit in find_diagnosis_language(plan.general_advice):
        problems.append(f"general_advice chứa ngôn ngữ chẩn đoán: {hit!r}")
    if problems:
        raise GuardrailViolation("; ".join(problems))
    return plan


def generated_text_problem(
    text: str, evidence_by_type: dict[str, list[str]] | None = None, general: list[str] | None = None
) -> str | None:
    """Lý do chặn một văn bản do LLM sinh ra (an toàn nội dung + con số có căn cứ); None nếu đạt.

    `evidence_by_type`: bằng chứng theo loại ung thư (`CancerType` value) — tài liệu, gợi ý của luật.
    `general`: bằng chứng chung (tin nhắn người dùng, intake, tên nguồn).
    """
    if problem := unsafe_output(text):
        return problem
    if ungrounded_numbers(text, list(general or []), evidence_by_type or {}):
        return "ungrounded_number"
    return None
