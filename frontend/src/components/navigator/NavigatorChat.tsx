"use client";
import { RichText } from "@/components/SimpleMarkdown";
import { FormEvent, KeyboardEvent, type ReactNode, type Ref, useCallback, useEffect, useRef, useState } from "react";
import type {
  Answer,
  CertaintyLevelsOut,
  ConsultationOut,
  MessageDocument,
  ModelOption,
  NavigatorMessageIn,
  Questionnaire,
  ServiceOut,
  Source,
  UserOut,
} from "@/types/api";
import { api } from "@/lib/api";
import { getUser, onSessionExpired } from "@/lib/auth";
import { clearConsult, getStoredConsult, saveConsult, type StoredConsult } from "@/lib/consult";
import { errorMessage, isStatus } from "@/lib/errors";
import { DEFAULT_DISCLAIMER } from "@/lib/labels";
import { Disclaimer } from "@/components/Disclaimer";
import { SourceList } from "@/components/SourceList";
import { Button } from "@/components/Button";
import { Collapse, DisclosureChevron } from "@/components/Disclosure";
import { TypingDots } from "@/components/TypingDots";
import { InlineError, SkeletonList } from "@/components/ui";
import { NavigatorHero } from "@/components/navigator/NavigatorHero";
import { QuickCheckForm, valuesFromIntake } from "@/components/navigator/QuickCheckForm";
import { hasBookingAction, RedFlagResultAlert, ResultPanel } from "@/components/navigator/ResultPanel";
import { CertaintySelector, FULL_LEVEL, LevelChip, certaintyBadge } from "@/components/navigator/CertaintySelector";
import { AlertTriangle, ArrowRight, ListChecks, MessageSquare, RefreshCw, Send, Settings } from "@/components/icons";

const QUICK_PROMPTS = [
  "Tôi 45 tuổi, nữ, mẹ từng bị ung thư vú",
  "Ai nên tầm soát ung thư đại trực tràng?",
];

const MAX_LEN = 2000;

const SESSION_EXPIRED_NOTE =
  "Phiên đăng nhập đã hết hạn. Bạn vẫn có thể hỏi trợ lý ẩn danh, hoặc đăng nhập lại để tiếp tục cuộc trò chuyện của tài khoản.";

/** Khoá lưu phiên tư vấn theo phiên đăng nhập *hiện tại* (đọc lại storage vì phiên có thể vừa hết hạn giữa chừng). */
function currentOwner(): string | null {
  const u = getUser();
  return u?.role === "patient" ? u.id : null;
}

/**
 * Chat với Navigator (dùng chung cho trang công khai "/" và "/patient/chat").
 * - Ẩn danh: phiên lưu `{id, access_token}` ở localStorage, gửi lại qua X-Consult-Token.
 * - Bệnh nhân đã đăng nhập: phiên tạo bằng Bearer (gắn tài khoản), CTA dẫn thẳng tới đặt lịch.
 * - Mã phiên chỉ bị xoá khi backend xác nhận phiên không còn truy cập được (401/404); lỗi mạng/máy chủ thì giữ lại
 *   để thử lại, vì backend chỉ trả `access_token` một lần.
 * - Bố cục một cột (SKILL.md 5.3): `intro` và `outro` chỉ hiện ở màn bắt đầu; mỗi màn một nút chính.
 */
export function NavigatorChat({
  mode,
  intro,
  outro,
}: {
  mode: "public" | "patient";
  intro?: ReactNode;
  outro?: ReactNode;
}) {
  const [user, setUser] = useState<UserOut | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [restoring, setRestoring] = useState(false);
  const [showOptions, setShowOptions] = useState(false);
  const [consult, setConsult] = useState<ConsultationOut | null>(null);
  const [consultToken, setConsultToken] = useState<string | null>(null);
  /** Phiên đã lưu nhưng chưa tải lại được (lỗi mạng/máy chủ): tin nhắn kế tiếp vẫn gửi vào phiên này. */
  const [unrestored, setUnrestored] = useState<StoredConsult | null>(null);
  const [restoreError, setRestoreError] = useState("");
  const [services, setServices] = useState<ServiceOut[]>([]);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [certainty, setCertainty] = useState<CertaintyLevelsOut | null>(null);
  const [selectedLevel, setSelectedLevel] = useState<number>(FULL_LEVEL);
  const [questionnaire, setQuestionnaire] = useState<Questionnaire | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formLoading, setFormLoading] = useState(false);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const latestQuestionRef = useRef<HTMLLIElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const patient = user?.role === "patient" ? user : null;
  const storageOwner = patient?.id ?? null;

  const restore = useCallback((stored: StoredConsult, owner: string | null) => {
    setInitializing(true);
    setRestoring(true);
    setRestoreError("");
    api
      .getConsultation(stored.id, stored.access_token)
      .then((c) => {
        setConsult(c);
        setConsultToken(stored.access_token);
        setUnrestored(null);
      })
      .catch((err) => {
        if (isStatus(err, 401) || isStatus(err, 404)) {
          // Phiên không còn truy cập được. Nếu do phiên đăng nhập vừa hết hạn thì giữ con trỏ của tài khoản
          // (đăng nhập lại sẽ khôi phục được).
          if (currentOwner() === owner) clearConsult(owner);
          setUnrestored(null);
        } else {
          setUnrestored(stored);
          setRestoreError(errorMessage(err, "Chưa tải lại được cuộc trò chuyện trước đó."));
        }
      })
      .finally(() => {
        setInitializing(false);
        setRestoring(false);
      });
  }, []);

  // Khôi phục phiên đang dở (nếu còn hợp lệ)
  useEffect(() => {
    const u = getUser();
    setUser(u);
    const owner = u?.role === "patient" ? u.id : null;
    const stored = getStoredConsult(owner);
    api.listServices().then(setServices).catch(() => setServices([]));
    api
      .listNavigatorModels()
      .then((res) => {
        setModels(res.models);
        setSelectedModel((prev) => (prev && res.models.some((m) => m.id === prev) ? prev : res.default_id));
      })
      .catch(() => setModels([]));
    api
      .getCertaintyLevels()
      .then((res) => {
        setCertainty(res);
        setSelectedLevel((prev) => Math.max(prev, res.min_level));
      })
      .catch(() => setCertainty(null));
    if (stored) restore(stored, owner);
    else setInitializing(false);
  }, [restore]);

  // JWT hết hạn (API đã xoá phiên): chuyển sang chế độ ẩn danh; cuộc trò chuyện của tài khoản vẫn được giữ
  useEffect(
    () =>
      onSessionExpired(() => {
        setUser(null);
        setConsult(null);
        setConsultToken(null);
        setUnrestored(null);
        setRestoreError("");
        setError(SESSION_EXPIRED_NOTE);
      }),
    [],
  );

  // Đưa câu hỏi mới nhất lên đầu màn hình để đọc câu trả lời từ đầu
  const messageCount = consult?.messages.length ?? 0;
  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    latestQuestionRef.current?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  }, [messageCount, pending, showForm]);

  const ensureConsult = useCallback(async (): Promise<{ id: string; token: string | null }> => {
    if (consult) return { id: consult.id, token: consultToken };
    if (unrestored) return { id: unrestored.id, token: unrestored.access_token };
    const created = await api.createConsultation();
    // Lưu theo phiên đăng nhập sau khi gọi API: nếu JWT vừa hết hạn, phiên mới là phiên ẩn danh
    saveConsult({ id: created.consultation.id, access_token: created.access_token }, currentOwner());
    setConsult(created.consultation);
    setConsultToken(created.access_token);
    return { id: created.consultation.id, token: created.access_token };
  }, [consult, consultToken, unrestored]);

  async function send(body: NavigatorMessageIn, label: string): Promise<boolean> {
    if (sending || consult?.turn_limit_reached) return false;
    setSending(true);
    setPending(label);
    setError("");
    try {
      const c = await ensureConsult();
      const updated = await api.sendConsultMessage(c.id, body, c.token);
      setConsult(updated);
      setConsultToken(c.token);
      setUnrestored(null);
      setRestoreError("");
      return true;
    } catch (err) {
      if (isStatus(err, 401) || isStatus(err, 404)) {
        setConsult(null);
        setConsultToken(null);
        setUnrestored(null);
        setRestoreError("");
        if (currentOwner() === storageOwner) {
          clearConsult(storageOwner);
          setError("Phiên tư vấn trước đã hết hiệu lực. Mình đã mở cuộc trò chuyện mới, bạn vui lòng gửi lại.");
        } else {
          // JWT vừa hết hạn: phiên của tài khoản không truy cập được ở chế độ ẩn danh, giữ lại để đăng nhập lại
          setError(SESSION_EXPIRED_NOTE);
        }
      } else if (isStatus(err, 409)) {
        // Phiên đã đủ số lượt (vd. mở ở tab khác): khoá ô nhập, mời mở cuộc hội thoại mới
        setConsult((prev) => (prev ? { ...prev, turn_limit_reached: true } : prev));
        setError(errorMessage(err, "Cuộc hội thoại đã đạt giới hạn lượt. Vui lòng bắt đầu cuộc hội thoại mới."));
      } else {
        setError(errorMessage(err, "Chưa gửi được tin nhắn. Vui lòng thử lại."));
      }
      return false;
    } finally {
      setSending(false);
      setPending(null);
    }
  }

  async function sendMessage(text: string) {
    const value = text.trim();
    if (!value) return;
    if (value.length > MAX_LEN) {
      setError(`Tin nhắn tối đa ${MAX_LEN} ký tự.`);
      return;
    }
    setInput("");
    const ok = await send({ message: value, ...turnOptions() }, value);
    if (!ok) setInput(value);
    inputRef.current?.focus();
  }

  /** Tuỳ chọn gửi kèm mỗi lượt: model và mức độ chắc chắn (chỉ gửi khi backend có bảng mức). */
  function turnOptions(): Pick<NavigatorMessageIn, "model_id" | "certainty_level"> {
    return {
      ...(selectedModel ? { model_id: selectedModel } : {}),
      ...(certainty ? { certainty_level: selectedLevel } : {}),
    };
  }

  async function sendAnswers(answers: Answer[]) {
    const ok = await send(
      { answers, ...turnOptions() },
      `Đã trả lời bảng hỏi nhanh (${answers.length} câu).`,
    );
    if (ok) setShowForm(false);
  }

  async function openQuickCheck() {
    setError("");
    setShowForm(true);
    if (questionnaire) return;
    setFormLoading(true);
    try {
      setQuestionnaire(await api.getNavigatorQuestionnaire());
    } catch (err) {
      setShowForm(false);
      setError(errorMessage(err, "Chưa tải được bảng hỏi nhanh."));
    } finally {
      setFormLoading(false);
    }
  }

  function resetConversation() {
    clearConsult(storageOwner);
    setConsult(null);
    setConsultToken(null);
    setUnrestored(null);
    setRestoreError("");
    setShowForm(false);
    setError("");
    setInput("");
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void sendMessage(input);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void sendMessage(input);
    }
  }

  const messages = consult?.messages ?? [];
  const reply = consult?.last_reply ?? null;
  const lastAssistantIndex = messages.map((m) => m.role).lastIndexOf("assistant");
  // Tin đang gửi nằm chung danh sách: khi có câu trả lời, bong bóng giữ nguyên key nên không chạy lại hiệu ứng
  const thread: ConsultationOut["messages"] =
    pending === null ? messages : [...messages, { role: "user", content: pending, at: "" }];
  const lastUserIndex = thread.map((m) => m.role).lastIndexOf("user");
  const limitReached = Boolean(consult?.turn_limit_reached);
  const started = messages.length > 0 || pending !== null;
  const showStart = !started && !restoring && !showForm;
  const redFlag = Boolean(reply?.red_flag.detected);
  // Red-flag: ô nhập không dính đáy để không che cảnh báo và nút đặt lịch ưu tiên
  const composerSticky = started && !redFlag;
  const sendIsPrimary = !hasBookingAction(reply);
  const busy = sending || initializing;
  const turnsUsed = consult?.turn_count ?? 0;
  const turnsLeft = consult ? consult.max_turns - consult.turn_count : null;
  const hasOptions = Boolean(certainty) || models.length > 1 || turnsUsed > 0;
  const disclaimer = <Disclaimer text={reply?.disclaimer ?? DEFAULT_DISCLAIMER} />;
  const publicIntro = showStart && mode === "public";

  return (
    <div className={publicIntro ? undefined : "mx-auto w-full max-w-3xl"}>
      {/* Vùng nội dung phía trên ô nhập */}
      <div>
        {showStart && intro}
        {!showStart && (
          <NavigatorHero
            compact
            title="Trợ lý tầm soát"
            action={
              (consult || unrestored) && !showForm ? (
                <Button onClick={resetConversation} disabled={sending} variant="quiet">
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  Trò chuyện mới
                </Button>
              ) : null
            }
          />
        )}

        {restoring ? (
          <SkeletonList rows={3} height="h-14" />
        ) : showForm ? (
          <div className="space-y-8 pb-8">
            {error && <InlineError message={error} />}
            {formLoading || !questionnaire ? (
              <SkeletonList rows={4} height="h-12" />
            ) : (
              <QuickCheckForm
                questionnaire={questionnaire}
                initial={valuesFromIntake(consult?.intake)}
                submitting={sending}
                onSubmit={(answers) => void sendAnswers(answers)}
                onCancel={() => setShowForm(false)}
              />
            )}
            {disclaimer}
          </div>
        ) : started ? (
          <div className="space-y-8 pb-8">
            <ol className="space-y-6" aria-label="Cuộc trò chuyện" aria-live="polite">
              {thread.map((m, i) => {
                if (m.role === "user") {
                  return (
                    <UserMessage
                      key={i}
                      content={m.content}
                      itemRef={i === lastUserIndex ? latestQuestionRef : undefined}
                    />
                  );
                }
                const latest = i === lastAssistantIndex ? reply : null;
                return (
                  <AssistantMessage
                    key={i}
                    content={m.content}
                    model={m.model}
                    latencyMs={m.latency_ms}
                    level={m.certainty_level}
                    sources={latest?.sources}
                    documents={m.documents}
                    alert={
                      latest?.red_flag.detected && consult ? (
                        <RedFlagResultAlert reply={latest} consultId={consult.id} isPatient={Boolean(patient)} />
                      ) : null
                    }
                    onOpenQuickCheck={
                      // ResultPanel đã có nút này khi còn thiếu thông tin; red-flag không mời làm bảng hỏi
                      latest?.insufficient_evidence && !latest.red_flag.detected && latest.missing_info.length === 0
                        ? () => void openQuickCheck()
                        : undefined
                    }
                  />
                );
              })}
              {sending && <TypingIndicator />}
            </ol>
            {!sending && (
              <ResultPanel
                reply={reply}
                intake={consult?.intake ?? null}
                consultId={consult?.id ?? null}
                isPatient={Boolean(patient)}
                services={services}
                onOpenQuickCheck={() => void openQuickCheck()}
              />
            )}
          </div>
        ) : null}
      </div>

      {/* Ô nhập: trong dòng ở màn bắt đầu, dính đáy khi đã trò chuyện */}
      {!showForm && !restoring && (
        <div
          className={
            composerSticky
              ? "sticky bottom-0 z-20 -mx-2 rounded-t-xl border border-b-0 border-line bg-white px-2 pb-2 pt-2 shadow-featured sm:-mx-3 sm:px-3"
              : started
                ? "pb-8"
                : publicIntro
                  ? "card-padded mx-auto mt-5 max-w-4xl sm:mt-7"
                  : "card-padded"
          }
        >
          {limitReached ? (
            <TurnLimitNotice
              maxTurns={consult?.max_turns ?? 0}
              onRestart={resetConversation}
              disabled={sending}
              primary={sendIsPrimary}
            />
          ) : (
            <div className={started ? "space-y-1" : "space-y-3"}>
              {showStart && (
                <h2 className="flex items-center gap-2.5 text-base font-semibold text-ink sm:text-lg">
                  <MessageSquare className="h-5 w-5 text-brand-700" aria-hidden="true" />
                  Hỏi trợ lý
                </h2>
              )}
              {restoreError && unrestored && (
                <div className="space-y-1">
                  <InlineError message={restoreError} onRetry={() => restore(unrestored, storageOwner)} />
                  {!started && (
                    <Button onClick={resetConversation} disabled={sending} variant="quiet">
                      <RefreshCw className="h-4 w-4" aria-hidden="true" />
                      Trò chuyện mới
                    </Button>
                  )}
                </div>
              )}
              {error && <InlineError message={error} />}
              {turnsLeft !== null && turnsLeft > 0 && turnsLeft <= 3 && (
                <p className="text-sm font-medium text-amber-800" role="status">
                  Còn {turnsLeft} lượt trong cuộc hội thoại này.
                </p>
              )}
              <form
                onSubmit={onSubmit}
                className="flex items-end gap-1.5 rounded-xl border border-slate-300 bg-surface p-1.5 transition-colors duration-150 hover:border-brand-600 focus-within:border-brand-700 focus-within:ring-2 focus-within:ring-brand-700/20 sm:gap-2 sm:p-2"
              >
                <label htmlFor={`navigator-input-${mode}`} className="sr-only">
                  Nhập câu hỏi cho trợ lý
                </label>
                <textarea
                  id={`navigator-input-${mode}`}
                  ref={inputRef}
                  rows={started ? 1 : 2}
                  maxLength={MAX_LEN}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={onKeyDown}
                  disabled={busy}
                  placeholder="Nhập câu hỏi"
                  className="max-h-40 min-h-[44px] min-w-0 flex-1 resize-none bg-transparent px-2 py-2.5 text-base text-slate-900 outline-none placeholder:text-slate-500 focus-visible:outline-none"
                />
                {certainty && (
                  <LevelChip
                    level={selectedLevel}
                    expanded={showOptions}
                    controls={`navigator-options-${mode}`}
                    onClick={() => setShowOptions((v) => !v)}
                  />
                )}
                <Button
                  type="submit"
                  disabled={busy || !input.trim()}
                  variant={sendIsPrimary ? "primary" : "secondary"}
                  size="lg"
                  className="shrink-0 px-3 sm:px-4"
                  aria-label="Gửi tin nhắn"
                >
                  {sending ? <span className="spinner" aria-hidden="true" /> : <Send className="h-5 w-5" aria-hidden="true" />}
                  <span className="hidden sm:inline">Gửi</span>
                </Button>
              </form>
              <div className="flex flex-wrap items-center justify-between gap-x-3">
                <Button
                  onClick={() => void openQuickCheck()}
                  disabled={busy}
                  variant={started ? "quiet" : "secondary"}
                  size={started ? "md" : "lg"}
                >
                  <ListChecks className="h-4 w-4" aria-hidden="true" />
                  Bảng hỏi nhanh
                </Button>
                {hasOptions && (
                  <Button
                    onClick={() => setShowOptions((v) => !v)}
                    aria-expanded={showOptions}
                    aria-controls={`navigator-options-${mode}`}
                    variant="quiet"
                  >
                    <Settings className="h-4 w-4" aria-hidden="true" />
                    Tuỳ chọn
                    <DisclosureChevron open={showOptions} />
                  </Button>
                )}
              </div>
              {hasOptions && (
                <Collapse open={showOptions} id={`navigator-options-${mode}`}>
                  <div
                    className={`card mb-1 space-y-4 p-4 ${started ? "max-h-[45vh] overflow-y-auto" : ""}`}
                  >
                  {certainty && (
                    <CertaintySelector
                      data={certainty}
                      value={selectedLevel}
                      onChange={setSelectedLevel}
                      disabled={busy}
                      idSuffix={mode}
                    />
                  )}
                  {models.length > 1 && (
                    <div>
                      <label htmlFor={`navigator-model-${mode}`} className="label">
                        Mô hình trả lời
                      </label>
                      <select
                        id={`navigator-model-${mode}`}
                        value={selectedModel}
                        onChange={(e) => setSelectedModel(e.target.value)}
                        disabled={busy}
                        className="input disabled:opacity-60"
                      >
                        {models.map((opt) => (
                          <option key={opt.id} value={opt.id}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                  {consult && turnsUsed > 0 && <TurnCounter consult={consult} />}
                  </div>
                </Collapse>
              )}
            </div>
          )}
          {started && <div className="pt-1">{disclaimer}</div>}
        </div>
      )}

      {/* Phần dưới ô nhập, chỉ ở màn bắt đầu */}
      {showStart && (
        <div className="mx-auto mt-5 max-w-4xl space-y-5 pb-8">
          <div className="space-y-2" role="group" aria-labelledby={`navigator-prompts-${mode}`}>
            <p id={`navigator-prompts-${mode}`} className="text-sm font-semibold text-ink">Gợi ý câu hỏi</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {QUICK_PROMPTS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => void sendMessage(p)}
                  disabled={busy}
                  className="flex min-h-[44px] cursor-pointer items-center justify-between gap-2 rounded-lg border border-line bg-white px-3 py-2 text-left text-sm text-ink transition-colors hover:border-brand-600 hover:bg-brand-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {p}
                  <ArrowRight className="h-4 w-4 shrink-0 text-brand-700" aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
          {outro}
          {disclaimer}
        </div>
      )}
    </div>
  );
}

function formatLatency(ms?: number | null): string | null {
  if (ms == null || !Number.isFinite(ms)) return null;
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
}

/** Câu trả lời của trợ lý: chữ trần; cảnh báo đứng trước nội dung, mức và nguồn luôn hiện bên dưới. */
function AssistantMessage({
  content,
  model,
  latencyMs,
  level,
  sources = [],
  documents,
  alert,
  onOpenQuickCheck,
}: {
  content: string;
  model?: string | null;
  latencyMs?: number | null;
  level?: number | null;
  sources?: Source[];
  documents?: MessageDocument[] | null;
  alert?: ReactNode;
  /** Có khi trợ lý thiếu căn cứ: thêm một dòng gợi ý nhẹ, không dùng khung cảnh báo. */
  onOpenQuickCheck?: () => void;
}) {
  const [showDetails, setShowDetails] = useState(false);
  const latencyText = formatLatency(latencyMs);
  const badge = certaintyBadge(level);
  const hasDetails = Boolean(model || latencyText || documents);
  return (
    <li className={`space-y-4 ${alert ? "" : "animate-rise"}`}>
      {alert}
      <div>
        <span className="sr-only">Trợ lý: </span>
        {/* Ô cảnh báo red-flag đã chứa đủ nội dung (khoa, thời điểm, 115): không lặp lại bằng chữ bên dưới. */}
        {!alert && (
          <div className="text-base leading-relaxed text-slate-800">
            <RichText source={content} />
          </div>
        )}
        {onOpenQuickCheck && (
          <p className="mt-2 text-base leading-relaxed text-slate-600">
            <button
              type="button"
              onClick={onOpenQuickCheck}
              className="cursor-pointer font-medium text-teal-700 underline underline-offset-2 hover:text-teal-800"
            >
              Trả lời bảng hỏi nhanh
            </button>{" "}
            để nhận thêm thông tin.
          </p>
        )}
        {(badge || hasDetails || sources.length > 0) && (
          <div className="mt-1 flex flex-wrap items-center gap-x-5">
            <SourceList sources={sources} inline />
            {badge && (
              <span
                className={`badge ${
                  badge.unguarded ? "border border-amber-300 bg-amber-50 text-amber-900" : "bg-slate-100 text-slate-600"
                }`}
              >
                {badge.unguarded && <AlertTriangle className="h-3 w-3" aria-hidden="true" />}
                {badge.text}
              </span>
            )}
            {hasDetails && (
              <Button
                onClick={() => setShowDetails((v) => !v)}
                aria-expanded={showDetails}
                variant="quiet"
              >
                Chi tiết
                <DisclosureChevron open={showDetails} />
              </Button>
            )}
            {hasDetails && (
              <Collapse open={showDetails} className="order-last basis-full">
              <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-slate-500">
                {model && (
                  <div className="flex gap-1.5">
                    <dt>Mô hình:</dt>
                    <dd className="text-slate-700">{model}</dd>
                  </div>
                )}
                {latencyText && (
                  <div className="flex gap-1.5">
                    <dt>Thời gian:</dt>
                    <dd className="text-slate-700">{latencyText}</dd>
                  </div>
                )}
              </dl>
              {documents && <DocumentList documents={documents} />}
              </Collapse>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

/** Tài liệu của câu trả lời, trong "Chi tiết": phân biệt cái được trích dẫn với cái chỉ tìm được. */
function DocumentList({ documents }: { documents: MessageDocument[] }) {
  if (documents.length === 0) {
    return <p className="mt-2 text-sm text-slate-500">Câu trả lời này không dùng tài liệu.</p>;
  }
  const groups: Array<[string, MessageDocument[]]> = [
    ["Tài liệu được trích dẫn", documents.filter((d) => d.cited)],
    ["Tài liệu tìm được, không trích dẫn", documents.filter((d) => !d.cited)],
  ];
  return (
    <div className="mt-2 space-y-2 text-sm text-slate-600">
      {groups.map(
        ([label, items]) =>
          items.length > 0 && (
            <div key={label}>
              <p className="font-medium text-slate-700">{label}:</p>
              <ul className="list-disc space-y-1 pl-5">
                {items.map((d) => (
                  <li key={d.doc_id} className="break-words">
                    {d.url ? (
                      <a
                        href={d.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-teal-700 underline underline-offset-2 hover:text-teal-800"
                      >
                        {d.title}
                      </a>
                    ) : (
                      d.title
                    )}
                    {d.section && ` (${d.section})`}
                    {d.review_status !== "reviewed" && <span className="text-slate-500">, chưa thẩm định</span>}
                  </li>
                ))}
              </ul>
            </div>
          ),
      )}
    </div>
  );
}

function UserMessage({ content, itemRef }: { content: string; itemRef?: Ref<HTMLLIElement> }) {
  return (
    <li ref={itemRef} className="flex animate-rise scroll-mt-32 justify-end">
      <div className="min-w-0 max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-brand-700 px-4 py-2.5 text-base leading-relaxed text-white">
        <span className="sr-only">Bạn: </span>
        {content}
      </div>
    </li>
  );
}

function TypingIndicator() {
  return (
    <li>
      <TypingDots label="Trợ lý đang soạn trả lời" />
    </li>
  );
}

/** Số lượt đã dùng và ghi chú khi các lượt cũ đã được tóm tắt (nằm trong "Tuỳ chọn"). */
function TurnCounter({ consult }: { consult: ConsultationOut }) {
  return (
    <p className="text-sm text-slate-600">
      Đã dùng {consult.turn_count}/{consult.max_turns} lượt.
      {consult.turn_count > consult.history_window_turns &&
        ` Trợ lý nhớ nguyên văn ${consult.history_window_turns} lượt gần nhất, các lượt trước được tóm tắt.`}
    </p>
  );
}

function TurnLimitNotice({
  maxTurns,
  onRestart,
  disabled,
  primary,
}: {
  maxTurns: number;
  onRestart: () => void;
  disabled: boolean;
  primary: boolean;
}) {
  return (
    <div role="status" className="flex flex-col gap-3 py-1 sm:flex-row sm:items-center sm:justify-between">
      <p className="flex items-start gap-2 text-sm font-medium text-amber-900">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
        Cuộc hội thoại đã đủ {maxTurns} lượt.
      </p>
      <Button
        onClick={onRestart}
        disabled={disabled}
        variant={primary ? "primary" : "secondary"}
        size="lg"
      >
        <RefreshCw className="h-4 w-4" aria-hidden="true" />
        Bắt đầu cuộc hội thoại mới
      </Button>
    </div>
  );
}
