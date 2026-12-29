import type { CancerType } from "@/types/api";
import { Ribbon } from "@/components/icons";

/**
 * Màu nhận diện theo loại ung thư (token `cancer.*` trong tailwind.config.ts).
 * CHỈ dùng cho ô icon và viền trái của thẻ; luôn đi kèm tên bệnh bằng chữ.
 */
const STYLE: Record<CancerType, { tile: string; border: string }> = {
  breast: { tile: "bg-cancer-breast-soft text-cancer-breast", border: "border-l-cancer-breast" },
  cervical: { tile: "bg-cancer-cervical-soft text-cancer-cervical", border: "border-l-cancer-cervical" },
  colorectal: { tile: "bg-cancer-colorectal-soft text-cancer-colorectal", border: "border-l-cancer-colorectal" },
  liver: { tile: "bg-cancer-liver-soft text-cancer-liver", border: "border-l-cancer-liver" },
  lung: { tile: "bg-cancer-lung-soft text-cancer-lung", border: "border-l-cancer-lung" },
  prostate: { tile: "bg-cancer-prostate-soft text-cancer-prostate", border: "border-l-cancer-prostate" },
  other: { tile: "bg-slate-100 text-slate-600", border: "border-l-slate-400" },
};

export const cancerBorder = (type: CancerType): string => (STYLE[type] ?? STYLE.other).border;

export function CancerIcon({ type }: { type: CancerType }) {
  return (
    <span
      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${(STYLE[type] ?? STYLE.other).tile}`}
      aria-hidden="true"
    >
      <Ribbon className="h-5 w-5" />
    </span>
  );
}
