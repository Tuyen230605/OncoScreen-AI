"use client";
import { useId, useState, type ReactNode } from "react";
import { ChevronDown } from "@/components/icons";

/** Vùng mở/thu gọn: trượt + mờ dần. Khi đóng, nội dung bị ẩn với bàn phím và trình đọc màn hình. */
export function Collapse({
  open,
  id,
  className = "",
  children,
}: {
  open: boolean;
  id?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div id={id} className={`collapse-panel ${className}`} data-open={open}>
      <div className="-mx-1 min-h-0 overflow-hidden px-1">{children}</div>
    </div>
  );
}

export function DisclosureChevron({ open }: { open: boolean }) {
  return (
    <ChevronDown
      className={`h-4 w-4 shrink-0 transition-transform duration-200 ${open ? "rotate-180" : ""}`}
      aria-hidden="true"
    />
  );
}

/** Dòng tiêu đề bấm để mở phần nội dung phụ. */
export function Disclosure({
  title,
  className = "",
  children,
}: {
  title: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className={className}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={id}
        className="btn-quiet w-full justify-between text-left"
      >
        <span className="min-w-0">{title}</span>
        <DisclosureChevron open={open} />
      </button>
      <Collapse open={open} id={id}>
        <div className="pb-1 pt-2">{children}</div>
      </Collapse>
    </div>
  );
}
