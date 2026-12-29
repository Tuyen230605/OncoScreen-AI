"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import type { IntakeProfile, NavigatorReply, ServiceOut } from "@/types/api";
import { cancerLabel, GENDER_LABEL, MISSING_INFO_LABEL, SYMPTOM_LABEL } from "@/lib/labels";
import { RedFlagAlert } from "@/components/RedFlagAlert";
import { RiskFactorList, SuggestionRow } from "@/components/navigator/SuggestionCard";
import { Button, buttonClass } from "@/components/Button";
import { Card } from "@/components/Card";
import { Disclosure } from "@/components/Disclosure";
import { CalendarPlus, ListChecks } from "@/components/icons";

function Chip({ children, tone = "default" }: { children: ReactNode; tone?: "default" | "warn" }) {
  return (
    <li
      className={`badge border py-1 ${
        tone === "warn" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-slate-200 bg-white text-slate-700"
      }`}
    >
      {children}
    </li>
  );
}

/** "Trợ lý đã hiểu": các thông tin rút ra từ cuộc trò chuyện / bảng hỏi. */
export function IntakeChips({ intake }: { intake: IntakeProfile }) {
  const chips: Array<{ key: string; node: ReactNode; tone?: "warn" }> = [];
  if (intake.age !== null) chips.push({ key: "age", node: `${intake.age} tuổi` });
  if (intake.gender) chips.push({ key: "gender", node: `Giới tính: ${GENDER_LABEL[intake.gender]}` });
  if (intake.family_history.length) {
    chips.push({
      key: "family",
      node: `Người thân mắc: ${intake.family_history.map((t) => cancerLabel(t).replace("Ung thư ", "")).join(", ")}`,
    });
  }
  if (intake.personal_cancer_history !== null) {
    chips.push({ key: "pch", node: intake.personal_cancer_history ? "Có tiền sử ung thư" : "Không có tiền sử ung thư" });
  }
  if (intake.smoking !== null) {
    chips.push({
      key: "smoking",
      node: intake.smoking
        ? intake.pack_years !== null
          ? `Hút thuốc: ${intake.pack_years} gói-năm`
          : "Có hút thuốc"
        : "Không hút thuốc",
    });
  }
  if (intake.hepatitis_b_or_c !== null) {
    chips.push({ key: "hep", node: intake.hepatitis_b_or_c ? "Viêm gan B/C mạn" : "Không viêm gan B/C" });
  }
  if (intake.cirrhosis) chips.push({ key: "cir", node: "Xơ gan" });
  if (intake.hpv_vaccinated !== null) {
    chips.push({ key: "hpv", node: intake.hpv_vaccinated ? "Đã tiêm vắc-xin HPV" : "Chưa tiêm vắc-xin HPV" });
  }
  intake.symptom_codes.forEach((code) =>
    chips.push({ key: code, node: SYMPTOM_LABEL[code] ?? code, tone: "warn" }),
  );

  if (!chips.length) {
    return <p className="text-sm text-slate-500">Trợ lý chưa có thông tin nào về bạn. Hãy kể ngắn gọn hoặc làm bảng hỏi nhanh.</p>;
  }
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Thông tin trợ lý đã ghi nhận">
      {chips.map((c) => (
        <Chip key={c.key} tone={c.tone}>
          {c.node}
        </Chip>
      ))}
    </ul>
  );
}

/** Lượt này có lời mời đặt lịch không: khi có, "Đặt lịch" là hành động chính thay cho nút Gửi. */
export function hasBookingAction(reply: NavigatorReply | null): boolean {
  if (!reply) return false;
  return reply.red_flag.detected || Boolean(reply.booking_hint && reply.next_action !== "continue_chat");
}

/** Nút đặt lịch (đã đăng nhập) hoặc tạo tài khoản kèm liên kết đăng nhập. */
function BookingLinks({
  consultId,
  isPatient,
  urgent,
  bookLabel,
  registerLabel,
}: {
  consultId: string;
  isPatient: boolean;
  urgent: boolean;
  bookLabel: string;
  registerLabel: string;
}) {
  const query = `consult=${encodeURIComponent(consultId)}`;
  const primaryClass = buttonClass(urgent ? "danger" : "primary", "lg", "w-full sm:w-auto");
  if (isPatient) {
    return (
      <Link href={`/patient/book?${query}`} className={primaryClass}>
        <CalendarPlus className="h-5 w-5" aria-hidden="true" />
        {bookLabel}
      </Link>
    );
  }
  return (
    <div className="flex flex-col items-center gap-x-5 gap-y-1 sm:flex-row">
      <Link href={`/register?${query}`} className={primaryClass}>
        <CalendarPlus className="h-5 w-5" aria-hidden="true" />
        {registerLabel}
      </Link>
      <Link href={`/login?${query}`} className={buttonClass("quiet", "md", "underline underline-offset-4")}>
        Đăng nhập
      </Link>
    </div>
  );
}

/**
 * Lối đặt lịch luôn có dưới câu trả lời khi lượt đó không có thẻ đặt lịch (vd. mức 1–2):
 * trợ lý không nhận đặt lịch trong hội thoại, người dùng đăng ký/đăng nhập rồi tự đặt.
 */
export function BookingHintLine({ consultId, isPatient }: { consultId: string; isPatient: boolean }) {
  const query = `consult=${encodeURIComponent(consultId)}`;
  const link = "font-medium text-teal-700 underline underline-offset-2 hover:text-teal-800";
  return (
    <p className="text-base text-slate-600">
      Muốn đặt lịch khám?{" "}
      {isPatient ? (
        <Link href={`/patient/book?${query}`} className={link}>
          Chọn dịch vụ và ngày khám
        </Link>
      ) : (
        <>
          <Link href={`/register?${query}`} className={link}>
            Đăng ký
          </Link>{" "}
          hoặc{" "}
          <Link href={`/login?${query}`} className={link}>
            Đăng nhập
          </Link>
        </>
      )}
    </p>
  );
}

/** CTA đặt lịch theo `next_action` + `booking_hint`. */
export function BookingCta({
  reply,
  consultId,
  isPatient,
  services,
}: {
  reply: NavigatorReply;
  consultId: string;
  isPatient: boolean;
  services: ServiceOut[];
}) {
  const hint = reply.booking_hint;
  if (!hint || !hasBookingAction(reply)) return null;
  const urgent = reply.next_action === "urgent_care" || hint.priority === "urgent";
  const names = hint.service_codes.map((c) => services.find((s) => s.code === c)?.name ?? c);

  return (
    <Card
      tier="featured"
      className="animate-rise space-y-4"
      style={{ animationDelay: `${(reply.suggestions.length + 1) * 50}ms` }}
      aria-labelledby="booking-cta-title"
    >
      <div className="space-y-1">
        <h2 id="booking-cta-title" className="text-xl font-semibold text-slate-900">
          {urgent ? "Đặt lịch khám ưu tiên" : "Đặt lịch với bác sĩ"}
        </h2>
        <p className="text-base leading-relaxed text-slate-700">{hint.reason}</p>
        {names.length > 0 && <p className="text-sm text-slate-500">Dịch vụ gợi ý: {names.join(", ")}</p>}
      </div>
      <BookingLinks
        consultId={consultId}
        isPatient={isPatient}
        urgent={false}
        bookLabel={urgent ? "Đặt lịch ưu tiên ngay" : "Đặt lịch khám"}
        registerLabel="Đăng ký để đặt lịch"
      />
      {!isPatient && (
        <p className="text-sm text-slate-500">Thông tin đã chia sẻ được gắn vào hồ sơ để bác sĩ xem trước.</p>
      )}
    </Card>
  );
}

/** Cảnh báo red-flag của lượt mới nhất: luôn mở đầy đủ, đặt ngay dưới câu hỏi vừa gửi. */
export function RedFlagResultAlert({
  reply,
  consultId,
  isPatient,
}: {
  reply: NavigatorReply;
  consultId: string;
  isPatient: boolean;
}) {
  if (!reply.red_flag.detected) return null;
  return (
    <RedFlagAlert
      result={reply.red_flag}
      action={
        <BookingLinks
          consultId={consultId}
          isPatient={isPatient}
          urgent
          bookLabel="Đặt lịch ưu tiên"
          registerLabel="Đăng ký, đặt lịch ưu tiên"
        />
      }
    />
  );
}

/** Tóm tắt ngắn cho dòng thu gọn, vd. "Nữ, 45 tuổi, 1 thông tin khác". Null khi chưa có gì. */
function intakeSummary(intake: IntakeProfile): string | null {
  const head: string[] = [];
  if (intake.gender) head.push(GENDER_LABEL[intake.gender]);
  if (intake.age !== null) head.push(`${intake.age} tuổi`);
  const others =
    [
      intake.family_history.length > 0,
      intake.personal_cancer_history !== null,
      intake.smoking !== null,
      intake.hepatitis_b_or_c !== null,
      Boolean(intake.cirrhosis),
      intake.hpv_vaccinated !== null,
    ].filter(Boolean).length + intake.symptom_codes.length;
  if (others) head.push(head.length ? `${others} thông tin khác` : `${others} thông tin`);
  return head.length ? head.join(", ") : null;
}

/** Kết quả tham khảo của lượt Navigator mới nhất, nằm ngay dưới câu trả lời. */
export function ResultPanel({
  reply,
  intake,
  consultId,
  isPatient,
  services,
  onOpenQuickCheck,
}: {
  reply: NavigatorReply | null;
  intake: IntakeProfile | null;
  consultId: string | null;
  isPatient: boolean;
  services: ServiceOut[];
  onOpenQuickCheck: () => void;
}) {
  const active = reply && !reply.red_flag.detected ? reply : null; // red-flag: không kèm gợi ý tầm soát (S3)
  const summary = intake ? intakeSummary(intake) : null;
  const factors = active?.risk_factors ?? [];
  return (
    <>
      {active && active.suggestions.length > 0 && (
        <Card tier="featured" aria-labelledby="suggestions-title" className="animate-rise space-y-6">
          <h2 id="suggestions-title" className="text-xl font-semibold text-slate-900">
            Gợi ý tầm soát theo hướng dẫn
          </h2>
          {active.suggestions.map((s, i) => (
            <SuggestionRow key={s.rule_id} suggestion={s} index={i} />
          ))}
        </Card>
      )}

      {active && consultId && (
        <BookingCta reply={active} consultId={consultId} isPatient={isPatient} services={services} />
      )}
      {active && consultId && !hasBookingAction(active) && <BookingHintLine consultId={consultId} isPatient={isPatient} />}

      {active && active.missing_info.length > 0 && (
        <section className="space-y-3" aria-label="Thông tin còn thiếu">
          <p className="text-base text-slate-700">
            <span className="font-medium text-slate-900">Để gợi ý sát hơn, cần thêm: </span>
            {active.missing_info.map((m) => MISSING_INFO_LABEL[m] ?? m).join(", ")}.
          </p>
          <Button size="lg" onClick={onOpenQuickCheck}>
            <ListChecks className="h-5 w-5" aria-hidden="true" />
            Trả lời bảng hỏi nhanh
          </Button>
        </section>
      )}

      {intake && (summary || factors.length > 0) && (
        <Disclosure
          title={
            <>
              <span className="font-medium text-slate-700">Thông tin đã ghi nhận{summary ? ": " : ""}</span>
              <span className="font-normal">{summary}</span>
            </>
          }
        >
          <div className="space-y-4">
            <IntakeChips intake={intake} />
            {factors.length > 0 && (
              <section aria-labelledby="risk-title" className="space-y-2">
                <h2 id="risk-title" className="text-sm font-semibold text-slate-900">
                  Yếu tố cần lưu ý
                </h2>
                <RiskFactorList factors={factors} />
              </section>
            )}
          </div>
        </Disclosure>
      )}
    </>
  );
}
