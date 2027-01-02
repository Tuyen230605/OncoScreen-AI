"use client";
import { useLayoutEffect, useRef, useState, type KeyboardEvent, type RefObject } from "react";

type Tone = "patient" | "doctor";

const TAB_INDICATOR: Record<Tone, { bar: string; border: string }> = {
  patient: { bar: "bg-brand-700", border: "border-brand-700" },
  doctor: { bar: "bg-doctor-600", border: "border-doctor-600" },
};

interface Bar {
  x: number;
  width: number;
}

/** Vị trí thanh chỉ báo theo phần tử `data-active="true"`; đồng thời cuộn ngang để tab đang chọn nằm trong khung. */
function useActiveBar(ref: RefObject<HTMLDivElement>, activeKey: string): Bar | null {
  const [bar, setBar] = useState<Bar | null>(null);
  const measured = useRef(false);

  useLayoutEffect(() => {
    const box = ref.current;
    if (!box) return;
    const measure = () => {
      const el = box.querySelector<HTMLElement>('[data-active="true"]');
      setBar(el && el.offsetWidth ? { x: el.offsetLeft, width: el.offsetWidth } : null);
      return el;
    };
    const el = measure();
    if (el && box.scrollWidth > box.clientWidth) {
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      box.scrollTo({
        left: el.offsetLeft - (box.clientWidth - el.offsetWidth) / 2,
        behavior: measured.current && !reduced ? "smooth" : "auto",
      });
    }
    measured.current = true;
    // Đo lại khi đổi cỡ màn hình hoặc khi font nạp xong làm đổi bề rộng nhãn
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    Array.from(box.children).forEach((child) => observer.observe(child));
    return () => observer.disconnect();
  }, [ref, activeKey]);

  return bar;
}

function ActiveBar({ bar, className }: { bar: Bar | null; className: string }) {
  if (!bar) return null;
  return (
    <span
      aria-hidden="true"
      className={`tab-bar ${className}`}
      style={{ transform: `translateX(${bar.x}px) scaleX(${bar.width})` }}
    />
  );
}

/** Tab phụ (lọc, đổi phần trong trang): chữ 14px, không icon, chỉ gạch chân. Panel do trang cha hiển thị. */
export function SubTabs<T extends string>({
  items,
  value,
  onChange,
  tone = "patient",
  label,
  idPrefix,
}: {
  items: Array<{ value: T; label: string; count?: number }>;
  value: T;
  onChange: (value: T) => void;
  tone?: Tone;
  label: string;
  /** Id tab là `${idPrefix}-tab-${value}`, panel là `${idPrefix}-panel`. */
  idPrefix: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const bar = useActiveBar(ref, value);
  const indicator = TAB_INDICATOR[tone];

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const index = items.findIndex((it) => it.value === value);
    const last = items.length - 1;
    const next =
      e.key === "ArrowRight" ? (index === last ? 0 : index + 1)
      : e.key === "ArrowLeft" ? (index <= 0 ? last : index - 1)
      : e.key === "Home" ? 0
      : e.key === "End" ? last
      : -1;
    if (next < 0) return;
    e.preventDefault();
    onChange(items[next].value);
    ref.current?.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus();
  }

  return (
    <div
      ref={ref}
      role="tablist"
      aria-label={label}
      onKeyDown={onKeyDown}
      className="relative flex flex-wrap gap-x-1 gap-y-0.5 border-b border-line sm:flex-nowrap sm:gap-2 sm:overflow-x-auto"
    >
      {items.map((it) => {
        const active = it.value === value;
        return (
          <button
            key={it.value}
            type="button"
            role="tab"
            id={`${idPrefix}-tab-${it.value}`}
            aria-controls={`${idPrefix}-panel`}
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            data-active={active}
            onClick={() => onChange(it.value)}
            className={`min-h-[46px] max-w-full cursor-pointer rounded-t-lg border-b-2 px-3 text-sm transition-colors duration-150 focus-visible:-outline-offset-2 sm:shrink-0 sm:whitespace-nowrap sm:border-transparent ${
              active ? `${indicator.border} font-semibold text-ink` : "border-transparent text-muted-ink hover:bg-surface hover:text-ink"
            }`}
          >
            {it.label}
            {it.count !== undefined && <span className="ml-1.5 text-xs tabular-nums text-slate-500">{it.count}</span>}
          </button>
        );
      })}
      <ActiveBar bar={bar} className={`hidden h-0.5 sm:block ${indicator.bar}`} />
    </div>
  );
}
