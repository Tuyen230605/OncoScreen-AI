"use client";
import { useId, useState } from "react";
import { Collapse } from "@/components/Disclosure";
import { Info } from "@/components/icons";

/**
 * Giới hạn lâm sàng (docs/CLINICAL_LIMITATIONS.md): mọi guideline trong kho tri thức đang ở `review_status: draft`.
 * Hiển thị tĩnh ở mọi nơi có disclaimer, không phụ thuộc API (không đổi contract).
 */
export const CLINICAL_REVIEW_NOTICE =
  "Tài liệu hướng dẫn trong hệ thống chưa được bác sĩ thẩm định (đang ở trạng thái bản nháp); hệ thống chưa được kiểm định lâm sàng.";

/** Dòng ngắn luôn hiện. */
const SHORT_NOTICE = "Chỉ để tham khảo, không thay thế chẩn đoán của bác sĩ.";

/**
 * BẮT BUỘC có trên mọi màn kết quả (S6), mỗi trang MỘT cái, đặt cuối trang. Nguyên văn lấy từ API (`disclaimer`).
 * Dòng ngắn luôn hiện; "Xem chi tiết" mở nguyên văn và giới hạn lâm sàng.
 */
export function Disclaimer({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <aside role="note" aria-label="Lưu ý y khoa" className="text-xs leading-relaxed text-slate-600">
      <p>
        <Info className="mr-1 inline h-3.5 w-3.5 align-[-2px]" aria-hidden="true" />
        {SHORT_NOTICE}{" "}
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-controls={id}
          className="min-h-[24px] cursor-pointer whitespace-nowrap font-medium text-slate-700 underline underline-offset-2 hover:text-slate-900"
        >
          {open ? "Thu gọn" : "Xem chi tiết"}
        </button>
      </p>
      <Collapse open={open} id={id}>
        <div className="max-h-[40vh] space-y-1 overflow-y-auto pb-1 pt-1">
          <p>{text}</p>
          <p>{CLINICAL_REVIEW_NOTICE}</p>
        </div>
      </Collapse>
    </aside>
  );
}
