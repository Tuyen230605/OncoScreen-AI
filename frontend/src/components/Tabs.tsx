"use client";
import Link from "next/link";
import { useLayoutEffect, useRef, useState, type KeyboardEvent, type RefObject } from "react";
import type { IconType } from "@/components/icons";

type Tone = "patient" | "doctor";

const TONE: Record<Tone, { active: string; icon: string; bar: string }> = {
  patient: { active: "bg-teal-50 font-semibold text-teal-800", icon: "text-teal-700", bar: "bg-teal-700" },
  doctor: { active: "bg-indigo-50 font-semibold text-indigo-700", icon: "text-indigo-600", bar: "bg-indigo-600" },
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

export interface NavTab {
  href: string;
  label: string;
  icon: IconType;
}

/** Tab chính (điều hướng): icon + nhãn 16px, nền thương hiệu nhạt, thanh chỉ báo trượt sang tab mới. */
export function NavTabs({
  items,
  activeHref,
  tone = "patient",
  label,
}: {
  items: NavTab[];
  activeHref: string | null;
  tone?: Tone;
  label: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const bar = useActiveBar(ref, activeHref ?? "");
  const t = TONE[tone];
  return (
    <nav aria-label={label} className="min-w-0">
      <div ref={ref} className="no-scrollbar relative flex items-stretch gap-1 overflow-x-auto">
        {items.map((item) => {
          const active = item.href === activeHref;
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              data-active={active}
              aria-current={active ? "page" : undefined}
              className={`flex min-h-[48px] shrink-0 items-center gap-2 whitespace-nowrap rounded-t-lg px-3.5 text-base transition-colors duration-150 focus-visible:-outline-offset-2 ${
                active ? t.active : "font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className={`h-5 w-5 shrink-0 ${active ? t.icon : "text-slate-500"}`} aria-hidden />
              {item.label}
            </Link>
          );
        })}
        <ActiveBar bar={bar} className={`h-[3px] ${t.bar}`} />
      </div>
    </nav>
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
      className="no-scrollbar relative flex gap-4 overflow-x-auto border-b border-cyan-200"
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
            className={`min-h-[44px] shrink-0 whitespace-nowrap px-1 text-sm transition-colors duration-150 focus-visible:-outline-offset-2 ${
              active ? "font-medium text-slate-900" : "text-slate-500 hover:text-slate-900"
            }`}
          >
            {it.label}
            {it.count !== undefined && <span className="ml-1.5 text-xs tabular-nums text-slate-500">{it.count}</span>}
          </button>
        );
      })}
      <ActiveBar bar={bar} className={`h-0.5 ${TONE[tone].bar}`} />
    </div>
  );
}
