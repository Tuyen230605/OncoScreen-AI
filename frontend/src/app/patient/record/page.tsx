"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { DEFAULT_DISCLAIMER } from "@/lib/labels";
import type { PatientRecordOut } from "@/types/api";
import { Disclaimer } from "@/components/Disclaimer";
import { RecordTimeline } from "@/components/RecordTimeline";
import {
  AppointmentList,
  ConsultationList,
  EncounterList,
  ProfileSummary,
  ReminderList,
} from "@/components/RecordSections";
import { SubTabs } from "@/components/Tabs";
import { EmptyState, InlineError, SkeletonList } from "@/components/ui";
import { History, UserCircle } from "@/components/icons";

type Tab = "timeline" | "appointments" | "visits" | "consultations";

const TABS: Array<{ value: Tab; label: string }> = [
  { value: "timeline", label: "Dòng thời gian" },
  { value: "appointments", label: "Lịch hẹn" },
  { value: "visits", label: "Lượt khám" },
  { value: "consultations", label: "Tư vấn" },
];

/** Hồ sơ xuyên suốt (góc nhìn bệnh nhân): mọi mốc từ tư vấn, đặt lịch, khám tới nhắc lịch. */
export default function PatientRecordPage() {
  const [record, setRecord] = useState<PatientRecordOut | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("timeline");

  const load = useCallback(() => {
    setError("");
    api
      .getMyRecord()
      .then(setRecord)
      .catch((err) => setError(errorMessage(err, "Chưa tải được hồ sơ.")));
  }, []);
  useEffect(load, [load]);

  return (
    <div className="space-y-6">
      <header className="page-header">
        <h1 className="page-title">Hồ sơ xuyên suốt</h1>
      </header>

      {error && <InlineError message={error} onRetry={load} />}
      {!record && !error && <SkeletonList rows={4} height="h-16" />}

      {record && (
        <>
          <section className="card-padded">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                <UserCircle className="h-5 w-5 text-teal-700" aria-hidden="true" />
                Thông tin sức khoẻ
              </h2>
              <Link href="/patient/profile" className="text-sm font-semibold text-teal-700 underline-offset-2 hover:underline">
                Cập nhật
              </Link>
            </div>
            <ProfileSummary profile={record.profile} />
          </section>

          <SubTabs items={TABS} value={tab} onChange={setTab} label="Phần hồ sơ" idPrefix="record" />

          <section
            key={tab}
            id="record-panel"
            role="tabpanel"
            aria-labelledby={`record-tab-${tab}`}
            className="card-padded panel-enter"
          >
            {tab === "timeline" &&
              (record.timeline.length ? (
                <RecordTimeline events={record.timeline} />
              ) : (
                <EmptyState
                  icon={History}
                  title="Chưa có mốc nào"
                  action={
                    <Link href="/patient/chat" className="btn-primary">
                      Trò chuyện với trợ lý
                    </Link>
                  }
                />
              ))}
            {tab === "appointments" && <AppointmentList appointments={record.appointments} />}
            {tab === "visits" && (
              <div className="space-y-5">
                <EncounterList
                  encounters={record.encounters}
                  appointments={record.appointments}
                  hrefFor={(e) => (e.status === "finalized" ? `/patient/visits/${e.id}` : null)}
                />
                <div>
                  <h3 className="mb-2 text-sm font-semibold text-slate-900">Lịch tái khám và tầm soát</h3>
                  <ReminderList reminders={record.reminders} />
                </div>
              </div>
            )}
            {tab === "consultations" && <ConsultationList consultations={record.consultations} />}
          </section>

          {/* Hồ sơ chứa hội thoại & gợi ý của trợ lý → luôn kèm lưu ý y khoa (S6) */}
          <Disclaimer
            text={record.consultations.find((c) => c.last_reply)?.last_reply?.disclaimer ?? DEFAULT_DISCLAIMER}
          />
        </>
      )}
    </div>
  );
}
