import type { ReactNode } from "react";
import type { MetricsOut } from "@/types/api";
import { percent } from "@/lib/format";
import {
  AlertTriangle,
  CalendarClock,
  ClipboardCheck,
  FileSearch,
  Gauge,
  MessageSquare,
  Pencil,
  RefreshCw,
  Route,
  Timer,
  type IconType,
} from "@/components/icons";

function Card({
  icon: Icon,
  label,
  value,
  hint,
  accent,
}: {
  icon: IconType;
  label: string;
  value: ReactNode;
  hint?: string;
  accent?: "danger" | "warning" | "doctor";
}) {
  const border =
    accent === "danger"
      ? "border-l-4 border-l-red-500"
      : accent === "warning"
        ? "border-l-4 border-l-amber-500"
        : accent === "doctor"
          ? "border-l-4 border-l-indigo-500"
          : "";
  return (
    <div className={`rounded-lg border border-slate-200 bg-white p-4 ${border}`}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <Icon className="h-4 w-4 shrink-0 text-slate-400" aria-hidden />
      </div>
      <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

const OUTCOME_LABEL: Record<string, string> = {
  llm_ok: "LLM được dùng",
  rules_ok: "Theo luật",
  safe_stop: "Dừng an toàn",
  abstain: "Thiếu căn cứ",
  fallback: "Fallback",
  error: "Lỗi",
};

/** Vấn đề của agent gộp từ trace: lỗi tập trung ở bước nào, cần sửa phần nào. */
export function AgentIssues({ m }: { m: MetricsOut }) {
  const outcomes = Object.entries(m.agent_outcomes ?? {});
  const issues = m.agent_issues ?? [];
  if (!outcomes.length) return null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <p className="text-sm font-semibold text-slate-900">Chẩn đoán agent (từ trace)</p>
      <div className="mt-2 flex flex-wrap gap-2 text-xs">
        {outcomes.map(([k, v]) => (
          <span key={k} className="badge border border-slate-200 bg-slate-50 text-slate-700">
            {OUTCOME_LABEL[k] ?? k}: {v}
          </span>
        ))}
      </div>
      {issues.length > 0 ? (
        <table className="mt-3 w-full text-left text-xs">
          <thead className="text-slate-500">
            <tr>
              <th className="py-1 pr-2 font-medium">Lý do</th>
              <th className="py-1 pr-2 font-medium">Số lượt</th>
              <th className="py-1 pr-2 font-medium">Bước</th>
              <th className="py-1 font-medium">Cần sửa ở</th>
            </tr>
          </thead>
          <tbody>
            {issues.map((i) => (
              <tr key={i.reason} className="border-t border-slate-100 align-top">
                <td className="py-1 pr-2 font-mono text-amber-800">{i.reason}</td>
                <td className="py-1 pr-2">{i.count}</td>
                <td className="py-1 pr-2 font-mono">{i.stage}</td>
                <td className="py-1 text-slate-700">{i.component}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="mt-2 text-xs text-slate-500">Không có lượt fallback / thiếu căn cứ / lỗi.</p>
      )}
    </div>
  );
}

/** Chỉ số vận hành từ GET /doctor/metrics. */
export function MetricsCards({ m }: { m: MetricsOut }) {
  const conversion = m.booking_suggested ? m.linked_consultations / m.booking_suggested : 0;
  const edited = m.encounters_finalized ? m.plans_edited_by_doctor / m.encounters_finalized : 0;
  const waiting = m.appointments_by_status.requested ?? 0;
  const confirmed = m.appointments_by_status.confirmed ?? 0;
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Card
        icon={MessageSquare}
        label="Phiên tư vấn Navigator"
        value={m.consultations}
        hint={`${m.linked_consultations} phiên đã gắn tài khoản`}
      />
      <Card
        icon={AlertTriangle}
        label="Phiên có red-flag"
        value={m.red_flag_consultations}
        hint="Được chuyển khám ưu tiên"
        accent={m.red_flag_consultations > 0 ? "danger" : undefined}
      />
      <Card
        icon={Route}
        label="Chuyển đổi sau gợi ý đặt lịch"
        value={percent(conversion)}
        hint={`${m.linked_consultations} tài khoản / ${m.booking_suggested} lần gợi ý`}
      />
      <Card
        icon={CalendarClock}
        label="Lịch hẹn đang mở"
        value={waiting + confirmed}
        hint={`${waiting} chờ xác nhận, ${confirmed} đã xác nhận`}
        accent={waiting > 0 ? "warning" : undefined}
      />
      <Card icon={ClipboardCheck} label="Lượt khám hoàn tất" value={m.encounters_finalized} accent="doctor" />
      <Card
        icon={Pencil}
        label="Kế hoạch bác sĩ chỉnh sửa"
        value={m.plans_edited_by_doctor}
        hint={`${percent(edited)} lượt khám hoàn tất`}
      />
      <Card
        icon={RefreshCw}
        label="Tỉ lệ fallback của agent"
        value={percent(m.agent_fallback_rate)}
        hint={`Trên ${m.agent_runs} lượt chạy`}
        accent={m.agent_fallback_rate > 0.2 ? "warning" : undefined}
      />
      <Card icon={FileSearch} label="Tỉ lệ thiếu căn cứ" value={percent(m.agent_insufficient_rate)} hint="insufficient_evidence" />
      <Card icon={Timer} label="Độ trễ p50" value={`${Math.round(m.agent_latency_ms_p50)} ms`} />
      <Card
        icon={Gauge}
        label="Độ trễ p95"
        value={`${Math.round(m.agent_latency_ms_p95)} ms`}
        accent={m.agent_latency_ms_p95 > 8000 ? "warning" : undefined}
      />
    </div>
  );
}
