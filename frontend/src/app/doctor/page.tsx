"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { reminderTopic } from "@/lib/labels";
import { addDaysISO, formatDate, formatDateTime, todayISO } from "@/lib/format";
import type { AppointmentOut, AppointmentStatus, Page, ReminderOut } from "@/types/api";
import { DateInput } from "@/components/DateInput";
import { AppointmentStatusBadge, PriorityBadge } from "@/components/StatusBadge";
import { SubTabs } from "@/components/Tabs";
import { EmptyState, InlineError, SectionTitle, SkeletonList } from "@/components/ui";
import {
  Bell,
  CalendarCheck,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Play,
  RefreshCw,
  Stethoscope,
} from "@/components/icons";

const TABS: Array<{ label: string; value: AppointmentStatus | "" }> = [
  { label: "Tất cả", value: "" },
  { label: "Chờ xác nhận", value: "requested" },
  { label: "Đã xác nhận", value: "confirmed" },
  { label: "Đã khám", value: "completed" },
  { label: "Đã huỷ", value: "cancelled" },
];

function QueueRow({
  appt,
  onChanged,
}: {
  appt: AppointmentOut;
  onChanged: () => void;
}) {
  const router = useRouter();
  const [date, setDate] = useState(appt.preferred_date >= todayISO() ? appt.preferred_date : todayISO());
  const [busy, setBusy] = useState<"confirm" | "start" | null>(null);
  const [error, setError] = useState("");
  const urgent = appt.priority === "urgent";
  const highlightUrgency = urgent && appt.status !== "completed" && appt.status !== "cancelled";
  const canStart = (appt.status === "requested" || appt.status === "confirmed") && !appt.encounter_id;

  async function confirm() {
    setBusy("confirm");
    setError("");
    try {
      await api.confirmAppointment(appt.id, { scheduled_date: date });
      onChanged();
    } catch (err) {
      setError(errorMessage(err, "Chưa xác nhận được lịch."));
    } finally {
      setBusy(null);
    }
  }

  async function start() {
    setBusy("start");
    setError("");
    try {
      const enc = await api.startAppointment(appt.id);
      router.push(`/doctor/encounters/${enc.id}`);
    } catch (err) {
      setError(errorMessage(err, "Chưa bắt đầu được lượt khám."));
      setBusy(null);
    }
  }

  return (
    <li
      className={`card space-y-3 p-4 sm:p-5 ${
        highlightUrgency ? "border-red-200 border-l-4 border-l-red-500 bg-red-50" : ""
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <Link
            href={`/doctor/patients/${appt.patient_id}`}
            className="break-words font-semibold text-ink underline-offset-2 hover:text-doctor-700 hover:underline"
          >
            {appt.patient_name}
          </Link>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-ink">
            <span>{appt.service_name}</span>
            <span>
              {appt.scheduled_date
                ? `Lịch khám ${formatDate(appt.scheduled_date)}`
                : `Mong muốn ${formatDate(appt.preferred_date)}`}
            </span>
            <span className="text-xs text-slate-500">Đặt lúc {formatDateTime(appt.created_at)}</span>
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <PriorityBadge priority={appt.priority} />
          <AppointmentStatusBadge status={appt.status} />
        </div>
      </div>
      {appt.reason && <p className="max-w-prose text-sm text-slate-700">Lý do: {appt.reason}</p>}

      {(appt.status === "requested" || canStart || appt.encounter_id) && (
        <div className={`flex flex-col gap-2 border-t pt-3 sm:flex-row sm:flex-wrap sm:items-end ${highlightUrgency ? "border-red-200" : "border-line"}`}>
          {appt.status === "requested" && (
            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <div>
                <label htmlFor={`confirm-date-${appt.id}`} className="label text-xs">
                  Ngày khám xác nhận
                </label>
                <DateInput
                  id={`confirm-date-${appt.id}`}
                  min={todayISO()}
                  max={addDaysISO(todayISO(), 180)}
                  value={date}
                  onChange={setDate}
                />
              </div>
              <button type="button" className="btn-secondary" onClick={() => void confirm()} disabled={busy !== null || !date}>
                {busy === "confirm" ? <span className="spinner" aria-hidden="true" /> : <CalendarCheck className="h-4 w-4" aria-hidden="true" />}
                Xác nhận lịch
              </button>
            </div>
          )}
          {canStart && (
            <button type="button" className="btn-doctor" onClick={() => void start()} disabled={busy !== null}>
              {busy === "start" ? (
                <>
                  <span className="spinner" aria-hidden="true" />
                  Đang chuẩn bị tóm tắt…
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" aria-hidden="true" />
                  Bắt đầu khám
                </>
              )}
            </button>
          )}
          {appt.encounter_id && (
            <Link href={`/doctor/encounters/${appt.encounter_id}`} className={appt.status === "completed" ? "btn-secondary" : "btn-doctor"}>
              <Stethoscope className="h-4 w-4" aria-hidden="true" />
              {appt.status === "completed" ? "Xem lượt khám" : "Mở phiên khám"}
            </Link>
          )}
        </div>
      )}
      {error && <InlineError message={error} />}
    </li>
  );
}

/** Trang chính của bác sĩ hỗ trợ: hàng chờ lịch hẹn (ưu tiên trước) và nhắc lịch đến hạn. */
export default function DoctorDashboard() {
  const [status, setStatus] = useState<AppointmentStatus | "">("");
  const [page, setPage] = useState(1);
  const [queue, setQueue] = useState<Page<AppointmentOut> | null>(null);
  const [queueError, setQueueError] = useState("");
  const [due, setDue] = useState<ReminderOut[]>([]);

  const loadQueue = useCallback(() => {
    setQueueError("");
    setQueue(null);
    api
      .listDoctorAppointments(status || undefined, page)
      .then(setQueue)
      .catch((err) => setQueueError(errorMessage(err, "Chưa tải được hàng chờ.")));
  }, [status, page]);

  const loadDue = useCallback(() => {
    api.listDueReminders().then(setDue).catch(() => setDue([]));
  }, []);

  useEffect(loadQueue, [loadQueue]);
  useEffect(loadDue, [loadDue]);

  const refreshAll = () => {
    loadQueue();
    loadDue();
  };
  const totalPages = queue ? Math.max(1, Math.ceil(queue.total / queue.page_size)) : 1;

  return (
    <div className="space-y-8">
      <header className="page-header flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="page-title">Hàng chờ khám</h1>
          <p className="page-subtitle">Lịch ưu tiên luôn hiển thị trước.</p>
        </div>
        <button type="button" onClick={refreshAll} className="btn-secondary self-start sm:self-auto">
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Làm mới
        </button>
      </header>

      <div className={`grid items-start gap-5 ${due.length > 0 ? "xl:grid-cols-[minmax(0,1fr)_292px]" : ""}`}>
        <section className="min-w-0 space-y-4" aria-label="Danh sách lịch hẹn">
          <SubTabs
            items={TABS}
            value={status}
            onChange={(next) => {
              setStatus(next);
              setPage(1);
            }}
            tone="doctor"
            label="Lọc trạng thái lịch hẹn"
            idPrefix="queue"
          />

          <div key={status} id="queue-panel" role="tabpanel" aria-labelledby={`queue-tab-${status}`} className="panel-enter space-y-4">
            {queueError && <InlineError message={queueError} onRetry={loadQueue} />}
            {!queue && !queueError && <SkeletonList rows={3} height="h-28" />}
            {queue && queue.items.length === 0 && (
              <div className="card-padded">
                <EmptyState
                  icon={ClipboardList}
                  title="Không có lịch hẹn"
                  text={status ? "Không có lịch hẹn ở trạng thái đã chọn." : "Chưa có bệnh nhân đặt lịch."}
                  action={
                    status ? (
                      <button type="button" onClick={() => setStatus("")} className="btn-secondary">
                        Hiển thị tất cả
                      </button>
                    ) : (
                      <Link href="/doctor/patients" className="btn-secondary">
                        Xem danh sách bệnh nhân
                      </Link>
                    )
                  }
                />
              </div>
            )}
            {queue && queue.items.length > 0 && (
              <ul className="space-y-3">
                {queue.items.map((a) => (
                  <QueueRow key={a.id} appt={a} onChanged={refreshAll} />
                ))}
              </ul>
            )}
            {queue && totalPages > 1 && (
              <div className="flex items-center justify-between gap-2 text-sm">
                <button type="button" className="btn-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                  Trước
                </button>
                <span className="text-slate-600">
                  Trang {page}/{totalPages}
                </span>
                <button type="button" className="btn-secondary" disabled={page >= totalPages} onClick={() => setPage(page + 1)}>
                  Sau
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
        </section>

        {due.length > 0 && (
          <section className="card-padded" aria-label="Nhắc lịch đã đến hạn">
            <SectionTitle icon={Bell} title={`Nhắc lịch đã đến hạn (${due.length})`} tone="doctor" />
            <ul className="divide-y divide-line">
              {due.map((r) => (
                <li key={r.id} className="space-y-1 py-3 text-sm first:pt-0 last:pb-0">
                  <p>
                    <strong className="font-semibold text-slate-900">{r.method}</strong>
                    <span className="text-slate-600">
                      {" "}
                      ({reminderTopic(r)}), hạn {formatDate(r.due_date)}
                    </span>
                  </p>
                  <Link
                    href={`/doctor/patients/${r.patient_id}`}
                    className="inline-flex min-h-[44px] items-center text-sm font-semibold text-doctor-700 underline-offset-2 hover:underline"
                  >
                    Xem hồ sơ
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}
