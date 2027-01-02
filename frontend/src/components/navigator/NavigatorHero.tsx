import type { ReactNode } from "react";
import Image from "next/image";
import { ClipboardCheck, MessageSquare } from "@/components/icons";

export function NavigatorHero({
  title,
  description,
  action,
  compact = false,
  illustrated = false,
}: {
  title: ReactNode;
  description?: string;
  action?: ReactNode;
  compact?: boolean;
  illustrated?: boolean;
}) {
  if (illustrated) {
    return (
      <header className="grid overflow-hidden rounded-2xl border border-line bg-hero md:grid-cols-2 lg:rounded-[24px]">
        <div className="flex flex-col justify-center px-5 py-7 sm:px-9 sm:py-10 lg:px-12 lg:py-12 xl:px-14">
          <h1 className="max-w-[15ch] text-[2rem] font-bold leading-[1.16] tracking-tight text-ink sm:text-[2.75rem] lg:text-5xl">
            {title}
          </h1>
          <p className="mt-4 max-w-[42ch] text-sm leading-relaxed text-muted-ink sm:text-base">{description}</p>
          <ul className="mt-5 flex flex-wrap gap-x-5 gap-y-2 border-t border-brand-700/15 pt-4 text-xs font-medium text-brand-900 sm:mt-7 sm:pt-5">
            <li className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4" aria-hidden="true" />
              Hỏi không cần tài khoản
            </li>
            <li className="flex items-center gap-2">
              <ClipboardCheck className="h-4 w-4" aria-hidden="true" />
              Kế hoạch do bác sĩ duyệt
            </li>
          </ul>
        </div>
        <div className="relative min-h-[160px] overflow-hidden border-t border-line sm:min-h-[230px] md:border-l md:border-t-0 lg:min-h-[328px]">
          <Image
            src="/screening-consultation.webp"
            alt=""
            fill
            priority
            unoptimized
            sizes="(min-width: 1280px) 608px, (min-width: 768px) 50vw, 100vw"
            className="object-cover object-[center_20%]"
          />
        </div>
      </header>
    );
  }

  return (
    <header
      className={`border-line ${
        compact ? "mb-6 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b pb-3" : "mb-5 rounded-2xl border bg-hero px-5 py-6 sm:px-8 sm:py-8"
      }`}
    >
      <div>
        <h1 className={compact ? "text-xl font-semibold tracking-tight text-ink" : "page-title"}>{title}</h1>
        {description && <p className="page-subtitle">{description}</p>}
      </div>
      {action}
    </header>
  );
}
