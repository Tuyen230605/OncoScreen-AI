"use client";
import type { CertaintyLevelsOut } from "@/types/api";
import { AlertTriangle, ChevronDown } from "@/components/icons";

/** Chọn mức độ chắc chắn 0–5 + bảng chú thích (thu gọn/mở rộng). Dữ liệu bảng lấy từ backend (ai_core/certainty.py). */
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
  const current = data.levels.find((lv) => lv.level === value);
  return (
    <div className="mb-2.5 space-y-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label htmlFor={selectId} className="font-medium text-slate-600">
          Mức độ chắc chắn
        </label>
        <select
          id={selectId}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          disabled={disabled}
          className="max-w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20 disabled:opacity-60"
        >
          {allowed.map((lv) => (
            <option key={lv.level} value={lv.level}>
              {lv.level} — {lv.label}
            </option>
          ))}
        </select>
      </div>

      {current && !current.guardrails && (
        <p
          role="status"
          className="flex items-start gap-1.5 rounded-md border border-rose-200 bg-rose-50 p-2 text-rose-800"
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            Mức {current.level} <strong>không có lớp bảo vệ</strong>: câu trả lời của mô hình hiển thị nguyên văn, có thể
            sai, có thể giống chẩn đoán hoặc bỏ qua triệu chứng cảnh báo. Chỉ dùng để so sánh các cấu hình; chọn mức{" "}
            {data.default_level} để được tư vấn an toàn.
          </span>
        </p>
      )}

      <details className="group rounded-lg border border-slate-200 bg-white">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-3 py-2 font-medium text-slate-700 [&::-webkit-details-marker]:hidden">
          Chú thích các mức: mô hình nhận được gì?
          <ChevronDown className="h-4 w-4 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
        </summary>
        <div className="overflow-x-auto border-t border-slate-200">
          <table className="w-full min-w-[560px] text-left align-top">
            <thead className="bg-slate-50 text-slate-600">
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
                    className={`border-t border-slate-100 ${selected ? "bg-teal-50" : ""} ${locked ? "opacity-50" : ""}`}
                    aria-current={selected ? "true" : undefined}
                  >
                    <th scope="row" className="whitespace-nowrap px-3 py-2 align-top font-semibold text-slate-800">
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
                    <td className={`px-3 py-2 align-top ${lv.guardrails ? "text-teal-800" : "text-rose-700"}`}>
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
          <p className="border-t border-slate-100 px-3 py-2 text-slate-500">
            Mỗi mức thêm một nguồn căn cứ so với mức trước (đánh dấu <strong>mới</strong>). Ở mức 0–4, câu trả lời của
            mô hình hiển thị nguyên văn; các vi phạm (giống chẩn đoán, tư vấn thuốc, số không có căn cứ, bỏ qua triệu
            chứng cảnh báo) chỉ được ghi lại để so sánh với mức 5. Lưu ý cuối trang luôn áp dụng.
          </p>
        </div>
      </details>
    </div>
  );
}

/** Nhãn nhỏ dưới bong bóng trả lời: mức đã dùng (đỏ khi không có lớp bảo vệ). */
export function certaintyBadge(level?: number | null): { text: string; unguarded: boolean } | null {
  if (level == null) return null;
  return { text: `Mức ${level}`, unguarded: level < 5 };
}
