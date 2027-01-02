import type { ReactNode } from "react";
import Image from "next/image";
import { Brand } from "@/components/Brand";
import { ClipboardCheck } from "@/components/icons";

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <header className="border-b border-line bg-white">
        <div className="site-container flex min-h-16 items-center sm:min-h-[72px]">
          <Brand />
        </div>
      </header>
      <main className="site-container grid flex-1 items-start gap-8 py-6 sm:py-10 lg:grid-cols-2 lg:gap-14 lg:py-12">
        <aside className="hidden overflow-hidden rounded-2xl border border-line bg-hero lg:block">
          <div className="relative aspect-[4/3] overflow-hidden">
            <Image
              src="/screening-consultation.webp"
              alt=""
              fill
              unoptimized
              sizes="(min-width: 1280px) 580px, 50vw"
              className="object-cover"
            />
          </div>
          <div className="flex items-start gap-3 p-7 xl:p-8">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-white text-brand-700">
              <ClipboardCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="font-semibold text-ink">Theo dõi hành trình tầm soát</p>
              <p className="mt-1 text-sm leading-relaxed text-muted-ink">
                Xem lịch hẹn, kết luận của bác sĩ và kế hoạch tầm soát trong hồ sơ của bạn.
              </p>
            </div>
          </div>
        </aside>
        <div className="flex min-w-0 justify-center lg:pt-3">{children}</div>
      </main>
    </div>
  );
}
