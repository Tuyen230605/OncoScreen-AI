import Link from "next/link";
import { HeartPulse } from "@/components/icons";

/** Logo dùng chung. Không gắn thương hiệu bệnh viện thật — bệnh viện cấu hình khi triển khai. */
export function Brand({
  href = "/",
  tone = "patient",
  subtitle = "Trợ lý tầm soát ung thư",
}: {
  href?: string;
  tone?: "patient" | "doctor";
  subtitle?: string;
}) {
  return (
    <Link href={href} className="flex min-h-[44px] shrink-0 items-center gap-2 rounded-lg sm:gap-2.5" aria-label="OncoScreen AI, về trang chính">
      <span
        className={`flex h-8 w-8 items-center justify-center rounded-lg text-white sm:h-10 sm:w-10 ${
          tone === "doctor" ? "bg-doctor-600" : "bg-brand-700"
        }`}
      >
        <HeartPulse className="h-5 w-5" aria-hidden="true" />
      </span>
      <span className="flex flex-col">
        <span className="text-sm font-bold leading-tight tracking-tight text-ink sm:text-base">OncoScreen AI</span>
        <span className="hidden text-[11px] font-medium text-muted-ink min-[365px]:block">{subtitle}</span>
      </span>
    </Link>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t border-line bg-white py-5 text-xs leading-relaxed text-muted-ink">
      <div className="site-container flex flex-col items-center justify-between gap-2 text-center xl:flex-row xl:text-left">
        <span>OncoScreen AI hỗ trợ tìm hiểu và theo dõi tầm soát ung thư tại bệnh viện.</span>
        <span className="flex flex-wrap items-center justify-center gap-x-2">
          <span>Không chẩn đoán</span>
          <span className="inline-block h-2.5 w-px bg-slate-300" aria-hidden="true" />
          <span>Kế hoạch do bác sĩ duyệt</span>
          <span className="inline-block h-2.5 w-px bg-slate-300" aria-hidden="true" />
          <span>
            Cấp cứu:{" "}
            <a href="tel:115" className="font-semibold text-slate-700 underline-offset-2 hover:underline">
              115
            </a>
          </span>
        </span>
      </div>
    </footer>
  );
}
