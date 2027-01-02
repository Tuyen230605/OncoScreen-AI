"use client";
import { ClipboardEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { Calendar } from "@/components/icons";

function splitISO(iso: string): { day: string; month: string; year: string } {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
  if (!m) return { day: "", month: "", year: "" };
  return { year: m[1], month: m[2], day: m[3] };
}

function toValidISO(day: string, month: string, year: string): string | null {
  if (!day || !month || year.length !== 4) return null;
  const d = Number(day);
  const m = Number(month);
  const y = Number(year);
  if (!Number.isInteger(d) || !Number.isInteger(m) || !Number.isInteger(y)) return null;
  if (m < 1 || m > 12 || d < 1 || d > 31 || y < 1900 || y > 9999) return null;
  const dt = new Date(y, m - 1, d);
  if (dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return null;
  return `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

/**
 * Ô nhập ngày DD/MM/YYYY thân thiện bàn phím + lịch chọn ngày chuẩn của trình duyệt.
 *
 * Khác `<input type="date">` mặc định của Chromium (gõ thêm chữ số thứ 5 ở năm đẩy chữ số đầu ra ngoài,
 * vd. `2027` + `7` → `0277`): mỗi phần có giới hạn cứng (`maxLength` 2/2/4), nhập đủ ngày tự chuyển tháng,
 * đủ tháng tự chuyển năm, đủ 4 chữ số năm thì chặn thêm ký tự.
 */
export function DateInput({
  id,
  value,
  onChange,
  min,
  max,
  required,
  className = "",
  "aria-describedby": ariaDescribedBy,
}: {
  id?: string;
  value: string;
  onChange: (isoDate: string) => void;
  min?: string;
  max?: string;
  required?: boolean;
  className?: string;
  "aria-describedby"?: string;
}) {
  const initial = splitISO(value);
  const [day, setDay] = useState(initial.day);
  const [month, setMonth] = useState(initial.month);
  const [year, setYear] = useState(initial.year);
  const lastEmittedRef = useRef(value);
  const openingPickerRef = useRef(false);

  const dayRef = useRef<HTMLInputElement>(null);
  const monthRef = useRef<HTMLInputElement>(null);
  const yearRef = useRef<HTMLInputElement>(null);
  const pickerRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (value === lastEmittedRef.current) return;
    lastEmittedRef.current = value;
    const parsed = splitISO(value);
    setDay(parsed.day);
    setMonth(parsed.month);
    setYear(parsed.year);
  }, [value]);

  function emit(nextDay: string, nextMonth: string, nextYear: string) {
    const valid = toValidISO(nextDay, nextMonth, nextYear);
    const nextValue = valid ?? "";
    if (nextValue !== lastEmittedRef.current) {
      lastEmittedRef.current = nextValue;
      onChange(nextValue);
    }
  }

  function handleDayChange(raw: string) {
    const digits = raw.replace(/\D/g, "").slice(0, 2);
    setDay(digits);
    emit(digits, month, year);
    if (digits.length === 2) {
      monthRef.current?.focus();
      monthRef.current?.select();
    }
  }

  function handleMonthChange(raw: string) {
    const digits = raw.replace(/\D/g, "").slice(0, 2);
    setMonth(digits);
    emit(day, digits, year);
    if (digits.length === 2) {
      yearRef.current?.focus();
      yearRef.current?.select();
    }
  }

  function handleYearChange(raw: string) {
    // Chặn cứng ở 4 chữ số: đã nhập đủ 2027 mà gõ thêm số sẽ không đẩy số đầu ra thành 0277.
    const digits = raw.replace(/\D/g, "").slice(0, 4);
    setYear(digits);
    emit(day, month, digits);
  }

  function handlePaste(e: ClipboardEvent<HTMLInputElement>) {
    const text = e.clipboardData.getData("text").trim();
    let parsed: { day: string; month: string; year: string } | null = null;
    const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(text);
    const dmy = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(text);
    if (iso) {
      parsed = { year: iso[1], month: iso[2].padStart(2, "0"), day: iso[3].padStart(2, "0") };
    } else if (dmy) {
      parsed = { day: dmy[1].padStart(2, "0"), month: dmy[2].padStart(2, "0"), year: dmy[3] };
    }
    if (parsed) {
      e.preventDefault();
      setDay(parsed.day);
      setMonth(parsed.month);
      setYear(parsed.year);
      emit(parsed.day, parsed.month, parsed.year);
    }
  }

  function onSegmentKeyDown(
    segment: "day" | "month" | "year",
    e: KeyboardEvent<HTMLInputElement>,
  ) {
    const input = e.currentTarget;
    if (e.key === "/" || e.key === "-" || e.key === ".") {
      e.preventDefault();
      if (segment === "day") {
        monthRef.current?.focus();
        monthRef.current?.select();
      } else if (segment === "month") {
        yearRef.current?.focus();
        yearRef.current?.select();
      }
      return;
    }
    if (e.key === "Backspace" && input.value === "") {
      if (segment === "month") {
        e.preventDefault();
        dayRef.current?.focus();
      } else if (segment === "year") {
        e.preventDefault();
        monthRef.current?.focus();
      }
      return;
    }
    if (e.key === "ArrowRight" && input.selectionStart === input.value.length && input.selectionEnd === input.value.length) {
      if (segment === "day") {
        e.preventDefault();
        monthRef.current?.focus();
        monthRef.current?.select();
      } else if (segment === "month") {
        e.preventDefault();
        yearRef.current?.focus();
        yearRef.current?.select();
      }
      return;
    }
    if (e.key === "ArrowLeft" && input.selectionStart === 0 && input.selectionEnd === 0) {
      if (segment === "month") {
        e.preventDefault();
        dayRef.current?.focus();
        dayRef.current?.select();
      } else if (segment === "year") {
        e.preventDefault();
        monthRef.current?.focus();
        monthRef.current?.select();
      }
    }
  }

  function handlePickerChange(iso: string) {
    const parsed = splitISO(iso);
    setDay(parsed.day);
    setMonth(parsed.month);
    setYear(parsed.year);
    lastEmittedRef.current = iso;
    onChange(iso);
  }

  function openCalendar() {
    const picker = pickerRef.current;
    if (!picker) return;
    openingPickerRef.current = true;
    try {
      if (typeof picker.showPicker === "function") {
        picker.showPicker();
      } else {
        picker.focus();
        picker.click();
      }
    } catch {
      picker.focus();
    } finally {
      setTimeout(() => {
        openingPickerRef.current = false;
      }, 0);
    }
  }

  const segCls =
    "bg-transparent text-center text-sm text-slate-900 placeholder:text-slate-500 focus:outline-none";

  return (
    <div
      className={`input flex items-center justify-between gap-1 py-2 focus-within:border-brand-700 focus-within:ring-2 focus-within:ring-brand-700/20 ${className}`}
    >
      <div className="flex items-center gap-0.5 tabular-nums">
        <input
          ref={dayRef}
          type="text"
          inputMode="numeric"
          maxLength={2}
          placeholder="dd"
          aria-label="Ngày"
          aria-describedby={ariaDescribedBy}
          value={day}
          onChange={(e) => handleDayChange(e.target.value)}
          onBlur={(e) => {
            const cur = e.currentTarget.value.replace(/\D/g, "");
            if (cur.length === 1) {
              const padded = cur.padStart(2, "0");
              setDay(padded);
              emit(padded, month, year);
            }
          }}
          onKeyDown={(e) => onSegmentKeyDown("day", e)}
          onPaste={handlePaste}
          className={`${segCls} w-7`}
        />
        <span className="select-none text-slate-400" aria-hidden="true">
          /
        </span>
        <input
          ref={monthRef}
          type="text"
          inputMode="numeric"
          maxLength={2}
          placeholder="mm"
          aria-label="Tháng"
          aria-describedby={ariaDescribedBy}
          value={month}
          onChange={(e) => handleMonthChange(e.target.value)}
          onBlur={(e) => {
            const cur = e.currentTarget.value.replace(/\D/g, "");
            if (cur.length === 1) {
              const padded = cur.padStart(2, "0");
              setMonth(padded);
              emit(day, padded, year);
            }
          }}
          onKeyDown={(e) => onSegmentKeyDown("month", e)}
          onPaste={handlePaste}
          className={`${segCls} w-8`}
        />
        <span className="select-none text-slate-400" aria-hidden="true">
          /
        </span>
        <input
          ref={yearRef}
          type="text"
          inputMode="numeric"
          maxLength={4}
          placeholder="yyyy"
          aria-label="Năm"
          aria-describedby={ariaDescribedBy}
          value={year}
          onChange={(e) => handleYearChange(e.target.value)}
          onKeyDown={(e) => onSegmentKeyDown("year", e)}
          onPaste={handlePaste}
          className={`${segCls} w-12`}
        />
      </div>

      {/* Nút mở lịch chuẩn của trình duyệt; giữ `<input type="date" id={id}>` để tương thích label, lịch gốc và E2E */}
      <div className="relative flex h-6 w-6 shrink-0 items-center justify-center rounded text-slate-500 hover:bg-slate-100 hover:text-slate-700">
        <Calendar className="pointer-events-none h-4 w-4" aria-hidden="true" />
        <input
          ref={pickerRef}
          id={id}
          type="date"
          min={min}
          max={max}
          required={required}
          tabIndex={-1}
          aria-label="Chọn ngày từ lịch"
          value={value}
          onChange={(e) => handlePickerChange(e.target.value)}
          onClick={(e) => {
            e.preventDefault();
            openCalendar();
          }}
          onFocus={() => {
            if (!openingPickerRef.current) {
              dayRef.current?.focus();
              dayRef.current?.select();
            }
          }}
          className="absolute inset-0 h-full w-full cursor-pointer opacity-[0.01]"
        />
      </div>
    </div>
  );
}
