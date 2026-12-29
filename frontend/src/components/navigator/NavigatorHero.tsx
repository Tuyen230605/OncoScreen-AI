import type { ReactNode } from "react";

/** Đầu trang Navigator: dải gradient teal → cyan. `compact` khi đã trò chuyện hoặc đang làm bảng hỏi. */
export function NavigatorHero({
  title,
  description,
  action,
  compact = false,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  compact?: boolean;
}) {
  return (
    <header
      className={`rounded-2xl bg-hero text-white shadow-featured ${
        compact ? "mb-6 flex min-h-[56px] items-center justify-between gap-3 px-5 py-1.5" : "px-5 pb-16 pt-7 sm:px-8 sm:pt-9"
      }`}
    >
      <h1 className={compact ? "text-lg font-semibold" : "text-balance text-2xl font-bold tracking-tight sm:text-3xl"}>
        {title}
      </h1>
      {description && <p className="mt-2 text-sm sm:text-base">{description}</p>}
      {action}
    </header>
  );
}
