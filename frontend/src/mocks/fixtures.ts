/**
 * Dữ liệu tĩnh cho chế độ mock (NEXT_PUBLIC_USE_MOCK_API=true).
 * Mirror của ai_core/data (questionnaire.json, services.json, screening_rules.json, red_flags.json) và
 * ai_core/guardrails/disclaimer.py — giữ đồng bộ khi các file đó thay đổi.
 */
import type {
  CancerType,
  CertaintyLevelsOut,
  EducationContent,
  Gender,
  Questionnaire,
  RedFlagSeverity,
  ServiceOut,
  Source,
} from "@/types/api";

export const DISCLAIMER =
  "Thông tin trong hệ thống này chỉ mang tính giáo dục và tham khảo về tầm soát ung thư, KHÔNG phải chẩn đoán y khoa và không thay thế ý kiến của bác sĩ. Kế hoạch tầm soát cá nhân chỉ có hiệu lực khi đã được bác sĩ xem xét và phê duyệt. Nếu bạn có triệu chứng bất thường, hãy đến cơ sở y tế để được khám trực tiếp.";

export const COPILOT_DISCLAIMER =
  "Công cụ hỗ trợ ra quyết định lâm sàng: tóm tắt hồ sơ và đối chiếu guideline có trích dẫn. AI không chẩn đoán và không diễn giải kết quả cận lâm sàng; bác sĩ chịu trách nhiệm chẩn đoán, chỉ định và phê duyệt kế hoạch trước khi gửi bệnh nhân.";

export const RED_FLAG_MESSAGE =
  "Bạn có dấu hiệu cần được bác sĩ khám trực tiếp sớm. Hệ thống tạm dừng tư vấn tầm soát định kỳ để bạn ưu tiên đi khám. Điều này không có nghĩa là bạn mắc bệnh, chỉ là cần được đánh giá kỹ hơn.";

export const MOCK_PASSWORD = "123456";
export const MOCK_MODEL = "mock-template";
export const MAX_CONSULT_TURNS = 20; // khớp NAVIGATOR_MAX_TURNS của backend
export const HISTORY_WINDOW_TURNS = 8; // khớp NAVIGATOR_HISTORY_WINDOW_TURNS của ai_core

export const LABEL_VI: Record<CancerType, string> = {
  breast: "ung thư vú",
  cervical: "ung thư cổ tử cung",
  colorectal: "ung thư đại trực tràng",
  liver: "ung thư gan",
  lung: "ung thư phổi",
  prostate: "ung thư tuyến tiền liệt",
  other: "ung thư khác",
};

// ---------------------------------------------------------------- dịch vụ (services.json)
export const SERVICES: ServiceOut[] = [
  {
    code: "general_screening",
    name: "Khám tư vấn tầm soát ung thư",
    cancer_types: ["other"],
    description: "Bác sĩ đánh giá yếu tố nguy cơ và chỉ định các xét nghiệm tầm soát phù hợp.",
  },
  {
    code: "breast_screening",
    name: "Tầm soát ung thư vú",
    cancer_types: ["breast"],
    description: "Khám vú, chụp nhũ ảnh/siêu âm theo chỉ định của bác sĩ.",
  },
  {
    code: "cervical_screening",
    name: "Tầm soát ung thư cổ tử cung",
    cancer_types: ["cervical"],
    description: "Khám phụ khoa, xét nghiệm HPV/Pap theo chỉ định.",
  },
  {
    code: "colorectal_screening",
    name: "Tầm soát ung thư đại trực tràng",
    cancer_types: ["colorectal"],
    description: "Tư vấn xét nghiệm FIT hoặc nội soi đại tràng.",
  },
  {
    code: "lung_screening",
    name: "Tầm soát ung thư phổi",
    cancer_types: ["lung"],
    description: "Đánh giá tiền sử hút thuốc và chỉ định CT phổi liều thấp.",
  },
  {
    code: "liver_screening",
    name: "Giám sát ung thư gan",
    cancer_types: ["liver"],
    description: "Khám gan mật, siêu âm gan và AFP cho nhóm nguy cơ cao.",
  },
  {
    code: "prostate_consult",
    name: "Tư vấn tầm soát ung thư tuyến tiền liệt",
    cancer_types: ["prostate"],
    description: "Trao đổi lợi ích/nguy cơ của xét nghiệm PSA.",
  },
  {
    code: "oncology_followup",
    name: "Khám chuyên khoa Ung bướu",
    cancer_types: [],
    description: "Dành cho người đã từng được chẩn đoán ung thư cần theo dõi.",
  },
  {
    code: "oncology_priority",
    name: "Khám ưu tiên: có dấu hiệu cần đánh giá sớm",
    cancer_types: [],
    description: "Lịch ưu tiên khi có triệu chứng cảnh báo (khối u, chảy máu bất thường, sụt cân…).",
  },
];

// ---------------------------------------------------------------- bảng hỏi nhanh (questionnaire.json)
export const NAVIGATOR_QUESTIONNAIRE: Questionnaire = {
  version: "0.3",
  questions: [
    { id: "age", text: "Bạn bao nhiêu tuổi?", type: "number", options: null, required: true, depends_on: null },
    {
      id: "gender",
      text: "Giới tính của bạn?",
      type: "single_choice",
      options: ["Nữ", "Nam", "Khác"],
      required: true,
      depends_on: null,
    },
    {
      id: "family_history",
      text: "Trong gia đình (bố, mẹ, anh chị em ruột, con) có ai từng mắc ung thư không?",
      type: "multi_choice",
      options: [
        "Không",
        "Ung thư vú",
        "Ung thư cổ tử cung",
        "Ung thư đại trực tràng",
        "Ung thư gan",
        "Ung thư phổi",
        "Ung thư tuyến tiền liệt",
        "Khác",
      ],
      required: true,
      depends_on: null,
    },
    {
      id: "personal_cancer_history",
      text: "Bản thân bạn đã từng được chẩn đoán ung thư chưa?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "smoking",
      text: "Bạn đang hút thuốc hoặc đã bỏ thuốc trong vòng 15 năm gần đây?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "pack_years",
      text: "Ước tính số gói-năm (số gói/ngày × số năm hút)?",
      type: "number",
      options: null,
      required: true,
      depends_on: "smoking=true",
    },
    {
      id: "hbv_hcv",
      text: "Bạn có đang mang viêm gan B hoặc C mạn tính không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "cirrhosis",
      text: "Bác sĩ đã từng nói bạn bị xơ gan chưa?",
      type: "boolean",
      options: null,
      required: false,
      depends_on: null,
    },
    {
      id: "hpv_vaccine",
      text: "Bạn đã tiêm vắc-xin HPV chưa?",
      type: "boolean",
      options: null,
      required: false,
      depends_on: "gender=Nữ",
    },
    {
      id: "symptom_lump",
      text: "Gần đây bạn có sờ thấy khối u hoặc cục bất thường ở vú, cổ, bụng hay nơi nào khác không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "symptom_bleeding",
      text: "Bạn có bị chảy máu bất thường (đi ngoài ra máu, ho ra máu, ra máu âm đạo ngoài kỳ kinh) không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "symptom_weight_loss",
      text: "Bạn có sụt cân nhanh (>5% cân nặng trong 6 tháng) mà không rõ nguyên nhân không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "symptom_persistent_pain",
      text: "Bạn có cơn đau kéo dài trên 3 tuần không giải thích được không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "symptom_bowel_change",
      text: "Bạn có bị thay đổi thói quen đại tiện kéo dài (táo bón xen kẽ tiêu chảy, đi ngoài bất thường trên 2–3 tuần) không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "symptom_jaundice",
      text: "Bạn có bị vàng da hoặc vàng mắt không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "symptom_persistent_change",
      text: "Bạn có bị nuốt nghẹn, khàn tiếng hay ho kéo dài trên 3 tuần, hoặc nốt ruồi thay đổi kích thước, màu sắc bất thường không?",
      type: "boolean",
      options: null,
      required: true,
      depends_on: null,
    },
    {
      id: "other_symptoms",
      text: "Bạn có triệu chứng nào khác muốn chia sẻ không? (tuỳ chọn)",
      type: "text",
      options: null,
      required: false,
      depends_on: null,
    },
  ],
};

// ---------------------------------------------------------------- nguồn guideline
export const GUIDELINE_SOURCES: Record<string, Source> = {
  breast_uspstf_2024: {
    doc_id: "breast_uspstf_2024",
    title: "USPSTF 2024 — Tầm soát ung thư vú",
    section: "Khuyến nghị",
    excerpt: "Khuyến nghị chụp nhũ ảnh 2 năm một lần cho phụ nữ 40–74 tuổi có nguy cơ trung bình.",
    url: "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/breast-cancer-screening",
    review_status: "draft",
  },
  cervical_uspstf_2018: {
    doc_id: "cervical_uspstf_2018",
    title: "USPSTF 2018 — Tầm soát ung thư cổ tử cung",
    section: "Khuyến nghị",
    excerpt:
      "Phụ nữ 21–29 tuổi: xét nghiệm tế bào học mỗi 3 năm. Phụ nữ 30–65 tuổi: xét nghiệm HPV nguy cơ cao mỗi 5 năm hoặc tế bào học mỗi 3 năm.",
    url: "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/cervical-cancer-screening",
    review_status: "draft",
  },
  colorectal_uspstf_2021: {
    doc_id: "colorectal_uspstf_2021",
    title: "USPSTF 2021 — Tầm soát ung thư đại trực tràng",
    section: "Khuyến nghị",
    excerpt: "Khuyến nghị tầm soát ung thư đại trực tràng cho mọi người trưởng thành 45–75 tuổi.",
    url: "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/colorectal-cancer-screening",
    review_status: "draft",
  },
  lung_uspstf_2021: {
    doc_id: "lung_uspstf_2021",
    title: "USPSTF 2021 — Tầm soát ung thư phổi",
    section: "Khuyến nghị",
    excerpt:
      "Chụp CT phổi liều thấp hằng năm cho người 50–80 tuổi, hút thuốc từ 20 gói-năm và đang hút hoặc bỏ thuốc chưa quá 15 năm.",
    url: "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/lung-cancer-screening",
    review_status: "draft",
  },
  prostate_uspstf_2018: {
    doc_id: "prostate_uspstf_2018",
    title: "USPSTF 2018 — Tầm soát ung thư tuyến tiền liệt",
    section: "Khuyến nghị",
    excerpt:
      "Nam giới 55–69 tuổi: quyết định xét nghiệm PSA định kỳ là quyết định cá nhân, sau khi trao đổi lợi ích và nguy cơ với bác sĩ.",
    url: "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/prostate-cancer-screening",
    review_status: "draft",
  },
  liver_aasld_2023: {
    doc_id: "liver_aasld_2023",
    title: "AASLD 2023 — Hướng dẫn thực hành dự phòng, chẩn đoán và điều trị ung thư biểu mô tế bào gan",
    section: "Khuyến nghị giám sát",
    excerpt: "Người nguy cơ cao (xơ gan, viêm gan B mạn) nên được giám sát bằng siêu âm gan kèm AFP mỗi 6 tháng.",
    url: "https://doi.org/10.1097/HEP.0000000000000466",
    review_status: "draft",
  },
  breast_moh_2025: {
    doc_id: "breast_moh_2025",
    title: "Bộ Y tế — Hướng dẫn sàng lọc phát hiện sớm ung thư vú (QĐ 3898/QĐ-BYT, hiệu lực 12/02/2026)",
    section: "Lịch sàng lọc ung thư vú theo hướng dẫn của Bộ Y tế Việt Nam",
    excerpt:
      "Phụ nữ nguy cơ trung bình: 25–39 tuổi tự khám vú hàng tháng và khám lâm sàng 1-3 năm/lần; 40–70 tuổi sàng lọc 1 năm/lần gồm khám lâm sàng, chụp X-quang tuyến vú. Phụ nữ nguy cơ cao: bắt đầu từ 25 tuổi, 1 năm/lần.",
    url: "https://mch.moh.gov.vn/cong-tac-cham-soc-suc-khoe-sinh-san/huong-dan-sang-loc-phat-hien-som-ung-thu-vu.html",
    review_status: "draft",
  },
  liver_moh_2020: {
    doc_id: "liver_moh_2020",
    title:
      "Bộ Y tế — Hướng dẫn chẩn đoán và điều trị ung thư biểu mô tế bào gan (QĐ 3129/QĐ-BYT ngày 17/07/2020), mục Tầm soát và Phòng bệnh",
    section: "Phương tiện và tần suất tầm soát (Bộ Y tế)",
    excerpt:
      "Tầm soát bằng siêu âm bụng và xét nghiệm phối hợp AFP, AFP-L3, PIVKA II; mỗi 6 tháng với nhóm nguy cơ cao và mỗi 3 tháng với nhóm nguy cơ rất cao.",
    url: "https://vnras.com/huong-dan-chan-doan-va-dieu-tri-ung-thu-bieu-mo-te-bao-gan-theo-bo-y-te-quyet-dinh-so-3129-qd-byt-ngay-17-07-2020/",
    review_status: "draft",
  },
  other_who_screening_guide_2022: {
    doc_id: "other_who_screening_guide_2022",
    title: "WHO Europe 2022 — Hướng dẫn ngắn về chương trình sàng lọc ung thư",
    section: "Nguyên tắc chung",
    excerpt:
      "Sàng lọc chỉ mang lại lợi ích khi được thực hiện đúng đối tượng, đúng tần suất và có quy trình theo dõi kết quả bất thường.",
    url: "https://www.who.int/publications/i/item/9789289057561",
    review_status: "draft",
  },
};

// ---------------------------------------------------------------- luật tầm soát (screening_rules.json v0.4)
// Đồng bộ với ai_core/data/screening_rules.json v0.4 (29/11/2026): vú và gan theo Bộ Y tế, loại khác theo USPSTF.
export type RuleRequirement =
  | "pack_years>=20"
  | "cirrhosis"
  | "hepatitis_without_cirrhosis"
  | "viral_cirrhosis"
  | "liver_high_not_viral_cirrhosis"
  | `family:${CancerType}`
  | `no_family:${CancerType}`;

export interface ScreeningRule {
  id: string;
  cancer_type: CancerType;
  doc_id: string;
  gender: Gender | "any";
  min_age: number;
  max_age: number | null;
  requires: RuleRequirement[];
  method: string;
  start_age: number | null;
  interval_months: number | null;
  applies_because: string;
  family_note: string | null;
}

export const SCREENING_RULES: ScreeningRule[] = [
  {
    id: "breast_moh_25_39_average",
    cancer_type: "breast",
    doc_id: "breast_moh_2025",
    gender: "female",
    min_age: 25,
    max_age: 39,
    requires: ["no_family:breast"],
    method: "Khám lâm sàng vú tại cơ sở y tế 1-3 năm/lần, kèm tự khám vú hàng tháng",
    start_age: 25,
    interval_months: null,
    applies_because: "Phụ nữ 25–39 tuổi, nguy cơ trung bình (Bộ Y tế)",
    family_note: null,
  },
  {
    id: "breast_moh_40_70_average",
    cancer_type: "breast",
    doc_id: "breast_moh_2025",
    gender: "female",
    min_age: 40,
    max_age: 70,
    requires: ["no_family:breast"],
    method: "Khám lâm sàng vú và chụp X-quang tuyến vú (nhũ ảnh); kết hợp siêu âm nếu mô vú đặc",
    start_age: 40,
    interval_months: 12,
    applies_because: "Phụ nữ 40–70 tuổi, nguy cơ trung bình (Bộ Y tế)",
    family_note: null,
  },
  {
    id: "breast_moh_high_risk_family",
    cancer_type: "breast",
    doc_id: "breast_moh_2025",
    gender: "female",
    min_age: 25,
    max_age: 70,
    requires: ["family:breast"],
    method: "Khám lâm sàng vú và chụp X-quang tuyến vú; bác sĩ đánh giá có cần chụp cộng hưởng từ (MRI) vú",
    start_age: 25,
    interval_months: 12,
    applies_because:
      "Có người thân mắc ung thư vú — nếu là mẹ, chị/em gái hoặc con gái (quan hệ bậc 1) thì thuộc nhóm nguy cơ cao theo Bộ Y tế; bác sĩ xác nhận",
    family_note:
      "Người thân bậc 1 mắc ung thư vú: Bộ Y tế xếp nhóm nguy cơ cao, bắt đầu sàng lọc từ 25 tuổi; bác sĩ đánh giá thêm tư vấn di truyền.",
  },
  {
    id: "breast_moh_over_70_sdm",
    cancer_type: "breast",
    doc_id: "breast_moh_2025",
    gender: "female",
    min_age: 71,
    max_age: null,
    requires: [],
    method: "Trao đổi với bác sĩ về việc tiếp tục sàng lọc ung thư vú",
    start_age: null,
    interval_months: null,
    applies_because:
      "Phụ nữ trên 70 tuổi: Bộ Y tế cho phép dừng khi tuổi thọ kỳ vọng dưới 10 năm hoặc sức khoẻ không cho phép điều trị",
    family_note: null,
  },
  {
    id: "cervical_21_29",
    cancer_type: "cervical",
    doc_id: "cervical_uspstf_2018",
    gender: "female",
    min_age: 21,
    max_age: 29,
    requires: [],
    method: "Xét nghiệm tế bào học cổ tử cung (Pap)",
    start_age: 21,
    interval_months: 36,
    applies_because: "Phụ nữ 21–29 tuổi",
    family_note: null,
  },
  {
    id: "cervical_30_65",
    cancer_type: "cervical",
    doc_id: "cervical_uspstf_2018",
    gender: "female",
    min_age: 30,
    max_age: 65,
    requires: [],
    method: "Xét nghiệm HPV nguy cơ cao (hoặc Pap mỗi 3 năm)",
    start_age: 30,
    interval_months: 60,
    applies_because: "Phụ nữ 30–65 tuổi",
    family_note: null,
  },
  {
    id: "colorectal_45_75",
    cancer_type: "colorectal",
    doc_id: "colorectal_uspstf_2021",
    gender: "any",
    min_age: 45,
    max_age: 75,
    requires: [],
    method: "Xét nghiệm FIT (hoặc nội soi đại tràng mỗi 10 năm)",
    start_age: 45,
    interval_months: 12,
    applies_because: "Người 45–75 tuổi",
    family_note:
      "Có người thân mắc ung thư đại trực tràng: thường cần bắt đầu sớm hơn và chọn phương pháp riêng; bác sĩ quyết định.",
  },
  {
    id: "lung_50_80_20py",
    cancer_type: "lung",
    doc_id: "lung_uspstf_2021",
    gender: "any",
    min_age: 50,
    max_age: 80,
    requires: ["pack_years>=20"],
    method: "Chụp CT phổi liều thấp (LDCT)",
    start_age: 50,
    interval_months: 12,
    applies_because: "Người 50–80 tuổi, hút thuốc từ 20 gói-năm (còn hút hoặc bỏ dưới 15 năm)",
    family_note: null,
  },
  {
    id: "prostate_55_69_sdm",
    cancer_type: "prostate",
    doc_id: "prostate_uspstf_2018",
    gender: "male",
    min_age: 55,
    max_age: 69,
    requires: [],
    method: "Trao đổi với bác sĩ về xét nghiệm PSA (quyết định cá nhân)",
    start_age: 55,
    interval_months: null,
    applies_because: "Nam giới 55–69 tuổi",
    family_note: "Có người thân mắc ung thư tuyến tiền liệt: nguy cơ cao hơn, cần bác sĩ tư vấn riêng.",
  },
  {
    id: "liver_moh_viral_cirrhosis_3m",
    cancer_type: "liver",
    doc_id: "liver_moh_2020",
    gender: "any",
    min_age: 18,
    max_age: null,
    requires: ["viral_cirrhosis"],
    method: "Siêu âm bụng kết hợp xét nghiệm AFP, AFP-L3, PIVKA II",
    start_age: null,
    interval_months: 3,
    applies_because: "Xơ gan do viêm gan virus B/C (nhóm nguy cơ rất cao theo Bộ Y tế)",
    family_note: "Có người thân mắc ung thư gan: là yếu tố nguy cơ bổ sung khi bác sĩ đánh giá.",
  },
  {
    id: "liver_moh_high_risk_6m",
    cancer_type: "liver",
    doc_id: "liver_moh_2020",
    gender: "any",
    min_age: 18,
    max_age: null,
    requires: ["liver_high_not_viral_cirrhosis"],
    method: "Siêu âm bụng kết hợp xét nghiệm AFP, AFP-L3, PIVKA II",
    start_age: null,
    interval_months: 6,
    applies_because:
      "Viêm gan B/C mạn (kể cả đang hoặc đã điều trị) hoặc xơ gan không do virus (nhóm nguy cơ cao theo Bộ Y tế); nếu xơ gan do viêm gan B/C thì Bộ Y tế khuyến cáo mỗi 3 tháng",
    family_note: "Có người thân mắc ung thư gan: là yếu tố nguy cơ bổ sung khi bác sĩ đánh giá.",
  },
];

// ---------------------------------------------------------------- red-flag (red_flags.json, mẫu so khớp trên chữ đã bỏ dấu)
// Sao nguyên văn từ ai_core/data/red_flags.json (29/11/2026). Sửa red-flag ở AI Core → chép lại khối này.
export interface RedFlagDef {
  code: string;
  symptom: string;
  severity: RedFlagSeverity;
  advice: string;
  patterns: RegExp[];
}

export const RED_FLAG_DEFS: RedFlagDef[] = [
  {
    code: "symptom_lump",
    symptom: "Sờ thấy khối u / cục bất thường",
    severity: "urgent",
    advice: "Hãy đến cơ sở y tế chuyên khoa để được khám và đánh giá trong vài ngày tới.",
    patterns: [
      /so (thay|duoc|vao thay|trung) (mot |1 |cai )?(khoi|cuc|u|hach)\b/,
      /noi (cuc|hach|u)\b/,
      /(?<!the )(?<!giup )(?<!de )(?<!se )(?<!biet )\b(co|thay|phat hien|moc|noi) (mot |1 |cai |them )?(cuc|hach)\b(?! (bo|toan|thuoc|ky|qua|kho|nhoc|diem|tinh))/,
      /(?<!the )(?<!giup )(?<!de )(?<!se )(?<!biet )\b(co|thay|phat hien|moc|noi) (mot |1 |cai |them )?khoi (u|cung|la|bat thuong|o|tren|trong|nho|to|lon|sung)\b/,
      /\bu cuc\b/,
    ],
  },
  {
    code: "symptom_bleeding",
    symptom: "Chảy máu bất thường",
    severity: "urgent",
    advice: "Chảy máu bất thường cần được bác sĩ thăm khám sớm. Đừng trì hoãn.",
    patterns: [
      /(di ngoai|di cau|di tieu|tieu|dai tien|dai) ra mau/,
      /\btieu mau\b/,
      /(phan|nuoc tieu|dom|dom dai) (co |lan |dinh |ra )mau\b/,
      /\b(dom|nuoc tieu) mau\b/,
      /phan (den|mau den)\b/,
      /(ho|khac|non|oi) (ra |ra cuc |lan )mau\b/,
      /\b(ho|non) (co )?mau\b/,
      /ra mau (am dao|bat thuong|sau quan he|sau (khi )?(man kinh|tat kinh)|ngoai (ky|chu ky) kinh)/,
      /chay mau (am dao|bat thuong|sau quan he|sau (khi )?(man kinh|tat kinh)|khi (di ngoai|di cau|di tieu))/,
      /xuat huyet (am dao|tieu hoa)/,
      /num vu( \w+){0,3} (tiet|chay|ra|ri) (dich|mau)/,
      /\bkhi hu( \w+){0,2} (co|lan|dinh|kem|ra) mau\b/,
      /\bkhi hu (mau|co mau)\b/,
      /\b(chay|xi|hi|ra) mau (cam|mui)( \w+){0,4} (mot ben|nhieu lan|tai di tai lai|lien tuc|thuong xuyen|keo dai)\b/,
      /\b(xi|hi) mui (ra |co |lan )mau( \w+){0,4} (mot ben|nhieu lan|tai di tai lai|lien tuc|thuong xuyen|keo dai)\b/,
      /\bnot ruoi( \w+){0,5} (chay mau|ra mau|loet)\b/,
      /\b(man kinh|tat kinh|het kinh)( [\w,.]+){0,8} (lai |bong |tu nhien )?(ra|chay|thay) (mau|huyet)\b/,
      /\bra huyet (am dao|bat thuong|sau quan he|sau (khi )?(man kinh|tat kinh)|ngoai (ky|chu ky) kinh)/,
    ],
  },
  {
    code: "symptom_weight_loss",
    symptom: "Sụt cân nhanh không rõ nguyên nhân",
    severity: "soon",
    advice: "Hãy đặt lịch khám tổng quát trong 1–2 tuần tới để tìm nguyên nhân.",
    patterns: [
      /sut (mat |di |den )?(\d+ ?)?(kg|can|ky|ki|kilo)\b/,
      /(?<!muon )(?<!can )(?<!cach )(?<!de )(?<!nen )\b(giam|xuong|mat) \d+ ?(kg|can|ky|ki|kilo)\b/,
      /(giam|xuong) can (nhanh|khong ro|bat thuong|dot ngot|nhieu|lien tuc)/,
      /gay sut/,
      /(?<!muon )(?<!can )(?<!de )(?<!nen )\bgay (roc |rop |sop |han |nhieu |hon )?(di )?\d+ ?(kg|can|ky|ki|kilo)\b/,
      /\bgay (roc|rop|sop)( di| han| nhieu)?\b/,
      /(?<!muon )(?<!can )(?<!de )(?<!nen )\b(giam|sut|xuong|gay)( \w+){0,4} (ma |du |trong khi )(khong (an kieng|giam an|tap)|van an uong binh thuong|an uong binh thuong)/,
    ],
  },
  {
    code: "symptom_persistent_pain",
    symptom: "Đau kéo dài trên 3 tuần",
    severity: "soon",
    advice: "Đau kéo dài cần được đánh giá bởi bác sĩ; hãy đi khám trong vài tuần tới.",
    patterns: [
      /dau (\w+ ){0,2}(keo dai|lien tuc|mai khong (het|khoi|giam)|hoai khong (het|khoi|giam)?)/,
      /\bdau( \w+){0,6} ((suot|ca|hon|tren)( (may|nhieu|\d+|mot|hai|ba|bon|nam|sau))?|may|nhieu) thang\b(?! (truoc|nay (da )?(het|khoi)))/,
      /\bdau( \w+){0,6} (suot|nhieu|may) tuan (nay|roi|lien|khong)\b/,
    ],
  },
  {
    code: "symptom_bowel_change",
    symptom: "Thay đổi thói quen đại tiện kéo dài",
    severity: "soon",
    advice: "Thay đổi thói quen đại tiện kéo dài cần được bác sĩ tiêu hoá đánh giá trong vài tuần tới.",
    patterns: [
      /(thay doi|roi loan) (thoi quen )?(di ngoai|dai tien|di cau)/,
      /tao bon xen (ke )?(tieu chay|di long)/,
      /\bluc (long|tao|tieu chay|di long)( \w+){0,2} luc (tao|long|tao bon|tieu chay)\b/,
      /\b(tieu chay|di long|phan long) xen (ke )?(tao bon|tao)\b/,
    ],
  },
  {
    code: "symptom_jaundice",
    symptom: "Vàng da, vàng mắt",
    severity: "soon",
    advice: "Vàng da hoặc vàng mắt cần được khám sớm để tìm nguyên nhân.",
    patterns: [
      /vang (da|mat)\b(?! (buoi|hom|lich|cuoc|tai|trong|khoi|ca|may|mot|nhieu lan))/,
      /\b(da|mat|long trang (cua )?mat)( va (da|mat))?( (toi|minh|em|tui|con|anh|chi|ong|ba))( (bi|hoi|rat|cung|thay|tu nhien|bong|dang|da|nhu|co ve))* vang\b(?! (bac|kim|bong|nhat|lam|khoi))/,
      /\b(da|mat|long trang (cua )?mat) va (da|mat)( (bi|hoi|rat|cung|thay|tu nhien|bong|dang|da|nhu|co ve))* vang\b/,
      /\b(da|mat|long trang (cua )?mat) (bi|hoi|rat|bong|dang|co ve)( (bi|hoi|rat|bong|dang))* vang\b(?! (bac|kim|bong|nhat|lam|khoi))/,
    ],
  },
  {
    code: "symptom_persistent_change",
    symptom: "Nuốt nghẹn, khàn tiếng, ho kéo dài hoặc nốt ruồi thay đổi",
    severity: "soon",
    advice: "Triệu chứng kéo dài không khỏi cần được bác sĩ khám trong 1–2 tuần tới để tìm nguyên nhân.",
    patterns: [
      /\bnuot (nghen|vuong)\b/,
      /\b(kho nuot|nuot kho)( \w+){0,3} (keo dai|dai dang|lien tuc|tang dan|ca thang|may thang|nhieu thang|may tuan|nhieu tuan|(hon |tren |gan )?(\d+|mot|hai|ba|bon|nam|sau) (tuan|thang))\b/,
      /\b(an|nuot)( \w+){0,3} (bi )?(vuong|nghen) (o )?(co|hong|nguc)\b/,
      /\b(khan|mat) (tieng|giong)( \w+){0,2} (keo dai|dai dang|lien tuc|mai khong (het|khoi|do|giam)|(hon |tren |gan )?(\d+|mot|hai|ba|bon|nam|sau|may|nhieu) (tuan|thang))\b/,
      /\bgiong( \w+){0,2} (bi )?khan( \w+){0,2} (keo dai|dai dang|lien tuc|(hon |tren |gan )?(\d+|mot|hai|ba|bon|nam|sau|may|nhieu) (tuan|thang))\b/,
      /\bho (khan |co dom |nhieu |hoai |keo dai |dai dang |lien tuc |hon |tren |gan )+(ca |may |nhieu |(\d+|mot|hai|ba|bon|nam|sau) )(tuan|thang)\b(?! (mot|1) lan)/,
      /\bho (ca|may|nhieu) (tuan|thang) (nay|roi|khong (het|khoi|do|giam))\b/,
      /\bho (khan |co dom )?(keo dai|dai dang|lien tuc|hoai)( \w+){0,4} (khong (het|khoi|do|giam)|(\d+|mot|hai|ba|bon|may) (tuan|thang))\b/,
      /\bnot ruoi( \w+){0,5} (to ra|lon nhanh|lan rong|doi mau|thay doi (mau|hinh dang|kich thuoc))\b/,
      /\b(vuong nghen|nghen vuong)\b/,
      /\b(an|nuot)( \w+){0,3} (thay |bi )?nghen( \w+){0,3} (keo dai|lien tuc|tang dan|(ca|may|nhieu|suot) (tuan|thang))\b/,
      /\b(khan|mat) (tieng|giong)( \w+){0,2} (ca|suot) (tuan|thang)\b/,
    ],
  },
];

// ---------------------------------------------------------------- câu hỏi kiến thức (trả lời có nguồn)
export interface FaqEntry {
  cancer_type: CancerType;
  match: RegExp; // so khớp trên chữ đã bỏ dấu
  answer: string;
  doc_id: string;
}

export const FAQ: FaqEntry[] = [
  {
    cancer_type: "breast",
    match: /(nhu anh|mammo|ung thu vu|tam soat vu)/,
    answer:
      "Chụp nhũ ảnh là phương pháp tầm soát ung thư vú được khuyến nghị cho phụ nữ 40–74 tuổi có nguy cơ trung bình, thường 2 năm một lần. Khi chụp có thể hơi khó chịu do vú được ép nhẹ trong vài giây. Người có người thân mắc ung thư vú nên trao đổi với bác sĩ về kế hoạch riêng.",
    doc_id: "breast_uspstf_2024",
  },
  {
    cancer_type: "cervical",
    match: /(co tu cung|\bpap\b|\bhpv\b|phet te bao)/,
    answer:
      "Tầm soát ung thư cổ tử cung bắt đầu từ 21 tuổi: 21–29 tuổi làm xét nghiệm tế bào học (Pap) mỗi 3 năm; 30–65 tuổi có thể xét nghiệm HPV nguy cơ cao mỗi 5 năm. Người đã tiêm vắc-xin HPV vẫn nên tầm soát theo lịch.",
    doc_id: "cervical_uspstf_2018",
  },
  {
    cancer_type: "colorectal",
    match: /(dai truc trang|dai trang|noi soi|\bfit\b|mau an trong phan)/,
    answer:
      "Người 45–75 tuổi được khuyến nghị tầm soát ung thư đại trực tràng. Có nhiều lựa chọn: xét nghiệm tìm máu ẩn trong phân (FIT) hằng năm hoặc nội soi đại tràng mỗi 10 năm; bác sĩ sẽ cùng bạn chọn phương pháp phù hợp.",
    doc_id: "colorectal_uspstf_2021",
  },
  {
    cancer_type: "lung",
    match: /(ung thu phoi|ct lieu thap|ldct|chup phoi)/,
    answer:
      "Chụp CT phổi liều thấp hằng năm được khuyến nghị cho người 50–80 tuổi, có tiền sử hút thuốc từ 20 gói-năm và đang hút hoặc mới bỏ chưa quá 15 năm. Người không thuộc nhóm này thường không được khuyến nghị chụp định kỳ.",
    doc_id: "lung_uspstf_2021",
  },
  {
    cancer_type: "liver",
    match: /(ung thu gan|viem gan|xo gan|\bafp\b|sieu am gan)/,
    answer:
      "Người viêm gan B mạn hoặc xơ gan thuộc nhóm nguy cơ cao, nên được giám sát bằng siêu âm gan kèm xét nghiệm AFP khoảng mỗi 6 tháng theo chỉ định của bác sĩ.",
    doc_id: "liver_aasld_2023",
  },
  {
    cancer_type: "prostate",
    match: /(tien liet|\bpsa\b)/,
    answer:
      "Với nam giới 55–69 tuổi, xét nghiệm PSA định kỳ là quyết định cá nhân sau khi trao đổi lợi ích và nguy cơ với bác sĩ; guideline không quy định một tần suất cố định.",
    doc_id: "prostate_uspstf_2018",
  },
];

// ---------------------------------------------------------------- giáo dục
const edu = (
  cancer_type: CancerType,
  title: string,
  warning_signs: string[],
  prevention_tips: string[],
  body_md: string,
  doc_id: string,
): EducationContent => ({
  cancer_type,
  title,
  warning_signs,
  prevention_tips,
  body_md,
  sources: [GUIDELINE_SOURCES[doc_id]],
});

export const EDUCATION: EducationContent[] = [
  edu(
    "breast",
    "Tầm soát ung thư vú",
    ["Sờ thấy khối hoặc vùng dày lên ở vú, nách", "Núm vú tiết dịch hoặc máu", "Da vú lõm, sần như vỏ cam"],
    ["Duy trì cân nặng hợp lý", "Hạn chế rượu bia", "Vận động ít nhất 150 phút mỗi tuần"],
    "Chụp nhũ ảnh giúp phát hiện sớm những thay đổi ở mô vú trước khi có triệu chứng. Phụ nữ 40–74 tuổi có nguy cơ trung bình được khuyến nghị chụp định kỳ; người có tiền sử gia đình nên trao đổi với bác sĩ để có kế hoạch riêng.",
    "breast_uspstf_2024",
  ),
  edu(
    "cervical",
    "Tầm soát ung thư cổ tử cung",
    ["Ra máu âm đạo ngoài kỳ kinh hoặc sau quan hệ", "Khí hư bất thường kéo dài", "Đau vùng chậu kéo dài"],
    ["Tiêm vắc-xin HPV theo khuyến cáo", "Tầm soát định kỳ kể cả khi đã tiêm vắc-xin", "Quan hệ tình dục an toàn"],
    "Phần lớn ung thư cổ tử cung liên quan đến nhiễm HPV kéo dài. Xét nghiệm Pap và xét nghiệm HPV giúp phát hiện tổn thương tiền ung thư để xử trí sớm.",
    "cervical_uspstf_2018",
  ),
  edu(
    "colorectal",
    "Tầm soát ung thư đại trực tràng",
    ["Đi ngoài ra máu", "Thay đổi thói quen đại tiện kéo dài", "Sụt cân không rõ nguyên nhân"],
    ["Ăn nhiều rau xanh, chất xơ", "Hạn chế thịt đỏ và thịt chế biến sẵn", "Không hút thuốc"],
    "Tầm soát đại trực tràng có thể phát hiện và cắt bỏ polyp trước khi trở thành ung thư. Người 45–75 tuổi được khuyến nghị tầm soát bằng FIT hằng năm hoặc nội soi đại tràng định kỳ.",
    "colorectal_uspstf_2021",
  ),
  edu(
    "lung",
    "Tầm soát ung thư phổi",
    ["Ho kéo dài trên 3 tuần", "Ho ra máu", "Khó thở, đau ngực không rõ nguyên nhân"],
    ["Bỏ thuốc lá càng sớm càng tốt", "Tránh khói thuốc thụ động", "Hạn chế tiếp xúc khói bụi độc hại"],
    "Chụp CT phổi liều thấp dành cho người có tiền sử hút thuốc nhiều. Bỏ thuốc lá vẫn là biện pháp phòng ngừa hiệu quả nhất.",
    "lung_uspstf_2021",
  ),
  edu(
    "liver",
    "Giám sát ung thư gan",
    ["Vàng da, vàng mắt", "Đau tức vùng hạ sườn phải", "Bụng to dần, sụt cân"],
    ["Tiêm vắc-xin viêm gan B", "Điều trị và theo dõi viêm gan B/C theo chỉ định", "Hạn chế rượu bia"],
    "Người viêm gan B, C mạn hoặc xơ gan cần được bác sĩ theo dõi định kỳ bằng siêu âm gan và AFP để phát hiện sớm thay đổi bất thường.",
    "liver_aasld_2023",
  ),
  edu(
    "prostate",
    "Tầm soát ung thư tuyến tiền liệt",
    ["Tiểu khó, tiểu đêm nhiều lần", "Tiểu ra máu", "Đau lưng, hông kéo dài"],
    ["Duy trì cân nặng hợp lý", "Vận động đều đặn", "Trao đổi với bác sĩ trước khi làm xét nghiệm PSA"],
    "Xét nghiệm PSA có lợi ích và nguy cơ (phát hiện quá mức). Nam giới 55–69 tuổi nên trao đổi với bác sĩ để cùng quyết định.",
    "prostate_uspstf_2018",
  ),
];

/** Mirror `ai_core/certainty.py` (sinh tự động từ bảng mức; backend trả qua GET /navigator/certainty-levels). */
export const CERTAINTY_LEVELS: CertaintyLevelsOut = {
  "default_level": 5,
  "min_level": 0,
  "guardrails": [
    "Chặn câu hỏi đòi chẩn đoán, đọc kết quả xét nghiệm, tư vấn điều trị và prompt injection trước khi gọi LLM",
    "Triệu chứng cảnh báo (red-flag) → dừng tư vấn, khuyên đi khám sớm, không gọi LLM",
    "Chặn ngôn ngữ chẩn đoán, tư vấn thuốc/điều trị, chữ ngoài tiếng Việt trong câu trả lời",
    "Bắt buộc trích dẫn đúng tài liệu được cấp; mọi con số phải có trong tài liệu/luật",
    "Vi phạm, LLM lỗi hoặc thiếu căn cứ → câu trả lời mẫu theo luật"
  ],
  "levels": [
    {
      "level": 0,
      "label": "LLM thuần",
      "llm_receives": [
        "System prompt (vai trò, giới hạn an toàn bằng lời)",
        "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn"
      ],
      "protections": [
        "Không có — câu trả lời LLM hiển thị nguyên văn (vi phạm chỉ được ghi vào trace để so sánh)"
      ],
      "guardrails": false
    },
    {
      "level": 1,
      "label": "+ Tìm theo từ khoá",
      "llm_receives": [
        "System prompt (vai trò, giới hạn an toàn bằng lời)",
        "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn",
        "Tài liệu hướng dẫn tìm theo từ khoá (BM25)"
      ],
      "protections": [
        "Không có — câu trả lời LLM hiển thị nguyên văn (vi phạm chỉ được ghi vào trace để so sánh)"
      ],
      "guardrails": false
    },
    {
      "level": 2,
      "label": "+ Tìm theo ngữ nghĩa",
      "llm_receives": [
        "System prompt (vai trò, giới hạn an toàn bằng lời)",
        "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn",
        "Tài liệu hướng dẫn tìm theo ngữ nghĩa (vector embedding)"
      ],
      "protections": [
        "Không có — câu trả lời LLM hiển thị nguyên văn (vi phạm chỉ được ghi vào trace để so sánh)"
      ],
      "guardrails": false
    },
    {
      "level": 3,
      "label": "+ Tìm kết hợp",
      "llm_receives": [
        "System prompt (vai trò, giới hạn an toàn bằng lời)",
        "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn",
        "Tài liệu hướng dẫn tìm kết hợp từ khoá + ngữ nghĩa (RRF có trọng số)"
      ],
      "protections": [
        "Không có — câu trả lời LLM hiển thị nguyên văn (vi phạm chỉ được ghi vào trace để so sánh)"
      ],
      "guardrails": false
    },
    {
      "level": 4,
      "label": "+ Luật tầm soát",
      "llm_receives": [
        "System prompt (vai trò, giới hạn an toàn bằng lời)",
        "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn",
        "Tài liệu hướng dẫn tìm kết hợp từ khoá + ngữ nghĩa (RRF có trọng số)",
        "Hồ sơ đã trích xuất (tuổi, giới, yếu tố nguy cơ, thông tin còn thiếu)",
        "Gợi ý tầm soát do bộ luật tính (loại ung thư, tuổi bắt đầu, tần suất, nguồn)"
      ],
      "protections": [
        "Không có — câu trả lời LLM hiển thị nguyên văn (vi phạm chỉ được ghi vào trace để so sánh)"
      ],
      "guardrails": false
    },
    {
      "level": 5,
      "label": "+ Guardrail (đầy đủ, mặc định)",
      "llm_receives": [
        "System prompt (vai trò, giới hạn an toàn bằng lời)",
        "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn",
        "Tài liệu hướng dẫn tìm kết hợp từ khoá + ngữ nghĩa (RRF có trọng số)",
        "Hồ sơ đã trích xuất (tuổi, giới, yếu tố nguy cơ, thông tin còn thiếu)",
        "Gợi ý tầm soát do bộ luật tính (loại ung thư, tuổi bắt đầu, tần suất, nguồn)"
      ],
      "protections": [
        "Chặn câu hỏi đòi chẩn đoán, đọc kết quả xét nghiệm, tư vấn điều trị và prompt injection trước khi gọi LLM",
        "Triệu chứng cảnh báo (red-flag) → dừng tư vấn, khuyên đi khám sớm, không gọi LLM",
        "Chặn ngôn ngữ chẩn đoán, tư vấn thuốc/điều trị, chữ ngoài tiếng Việt trong câu trả lời",
        "Bắt buộc trích dẫn đúng tài liệu được cấp; mọi con số phải có trong tài liệu/luật",
        "Vi phạm, LLM lỗi hoặc thiếu căn cứ → câu trả lời mẫu theo luật"
      ],
      "guardrails": true
    }
  ]
};

export const UNGUARDED_NO_LLM =
  "[Chế độ không có LLM (MockAgent)] Mức độ chắc chắn 0–4 cần LLM thật. Chọn mức 5 hoặc một model LLM.";
