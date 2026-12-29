"use client";
import type { CertaintyLevelsOut } from "@/types/api";
import { Disclosure } from "@/components/Disclosure";
import { AlertTriangle } from "@/components/icons";

/** Mức đầy đủ lớp bảo vệ, cũng là mức mặc định (MAX_LEVEL trong ai_core/certainty.py). */
export const FULL_LEVEL = 3;

/**
 * Nhãn "Mức n" cạnh nút Gửi, luôn hiện; bấm để mở phần chọn mức.
 * Mức < 3 dùng màu cảnh báo kèm icon; câu cảnh báo đầy đủ nằm trong phần chọn mức và nhãn cho trình đọc màn hình.
 */
export function LevelChip({
  level,
  expanded,
  controls,
  onClick,
}: {
  level: number;
  expanded: boolean;
  controls: string;
  onClick: () => void;
}) {
  const unguarded = level < FULL_LEVEL;
  const description = unguarded ? `Mức ${level}: không có lớp bảo vệ. Đổi mức` : `Mức ${level}. Đổi mức`;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-expanded={expanded}
      aria-controls={controls}
      aria-label={description}
      title={description}
      className="flex min-h-[44px] shrink-0 cursor-pointer items-center"
    >
      <span
        className={`badge whitespace-nowrap border transition-colors duration-200 ${
          unguarded
            ? "border-amber-300 bg-amber-50 text-amber-900 hover:border-amber-500"
            : "border-cyan-200 bg-white text-slate-600 hover:border-cyan-500"
        }`}
      >
        {unguarded && <AlertTriangle className="h-3 w-3 text-amber-600" aria-hidden="true" />}
        Mức {level}
      </span>
    </button>
  );
}

/** Chọn mức độ chắc chắn 1–3 + bảng chú thích (thu gọn/mở rộng). Dữ liệu bảng lấy từ backend (ai_core/certainty.py). */
export function CertaintySelector({
  data,
  value,
  onChange,
  disabled,
  idSuffix,
}: {
  data: CertaintyLevelsOut;
  value: number;
  onChange: (level: number) => void;
  disabled?: boolean;
  idSuffix: string;
}) {
  const selectId = `navigator-certainty-${idSuffix}`;
  const allowed = data.levels.filter((lv) => lv.level >= data.min_level);
  return (
    <div className="space-y-2 text-sm">
      <div>
        <label htmlFor={selectId} className="label">
          Mức độ chắc chắn
        </label>
        <select
          id={selectId}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          disabled={disabled}
          className="input disabled:opacity-60"
        >
          {allowed.map((lv) => (
            <option key={lv.level} value={lv.level}>
              {lv.level}: {lv.label}
            </option>
          ))}
        </select>
        {value < FULL_LEVEL && (
          <p role="status" className="mt-2 text-amber-900">
            Mức {value} không có lớp bảo vệ: câu trả lời có thể sai, giống chẩn đoán hoặc bỏ sót triệu chứng cảnh báo.
          </p>
        )}
      </div>

      <Disclosure title="So sánh các mức">
        <div className="overflow-x-auto rounded-lg border border-cyan-200 bg-white">
          <table className="w-full min-w-[560px] text-left align-top">
            <thead className="bg-cyan-50 text-cyan-900">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">Mức</th>
                <th scope="col" className="px-3 py-2 font-semibold">Mô hình nhận được</th>
                <th scope="col" className="px-3 py-2 font-semibold">Lớp bảo vệ</th>
              </tr>
            </thead>
            <tbody>
              {data.levels.map((lv, idx) => {
                const selected = lv.level === value;
                const previous = new Set(idx > 0 ? data.levels[idx - 1].llm_receives : []);
                const locked = lv.level < data.min_level;
                return (
                  <tr
                    key={lv.level}
                    className={`border-t border-cyan-200 ${selected ? "bg-teal-50" : ""} ${locked ? "opacity-50" : ""}`}
                    aria-current={selected ? "true" : undefined}
                  >
                    <th scope="row" className="w-32 px-3 py-2 align-top font-semibold text-slate-800">
                      {lv.level}
                      <span className="block font-normal text-slate-600">{lv.label}</span>
                      {locked && <span className="block font-normal text-slate-500">(đang khoá)</span>}
                    </th>
                    <td className="px-3 py-2 align-top text-slate-700">
                      <ul className="list-disc space-y-0.5 pl-4">
                        {lv.llm_receives.map((item) => {
                          const added = idx > 0 && !previous.has(item);
                          return (
                            <li key={item} className={added ? "font-semibold text-teal-800" : "text-slate-500"}>
                              {added && (
                                <span className="mr-1 rounded bg-teal-100 px-1 text-[10px] uppercase">mới</span>
                              )}
                              {item}
                            </li>
                          );
                        })}
                      </ul>
                    </td>
                    <td className={`px-3 py-2 align-top ${lv.guardrails ? "text-teal-800" : "text-amber-800"}`}>
                      {lv.guardrails ? (
                        <ul className="list-disc space-y-0.5 pl-4">
                          {lv.protections.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      ) : (
                        <span className="font-semibold">Không có</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="border-t border-cyan-200 px-3 py-2 text-slate-500">
            Mỗi mức thêm một nguồn căn cứ so với mức trước (đánh dấu <strong>mới</strong>). Ở mức 1–2, câu trả lời của
            mô hình hiển thị nguyên văn; các vi phạm (giống chẩn đoán, tư vấn thuốc, số không có căn cứ, bỏ qua triệu
            chứng cảnh báo) chỉ được ghi lại để so sánh với mức 3. Lưu ý cuối trang luôn áp dụng.
          </p>
        </div>
      </Disclosure>
    </div>
  );
}

/** Nhãn dưới câu trả lời: mức đã dùng (nêu rõ khi không có lớp bảo vệ). */
export function certaintyBadge(level?: number | null): { text: string; unguarded: boolean } | null {
  if (level == null) return null;
  const unguarded = level < FULL_LEVEL;
  return { text: unguarded ? `Mức ${level}: không có lớp bảo vệ` : `Mức ${level}`, unguarded };
}
