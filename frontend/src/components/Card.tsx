import type { HTMLAttributes } from "react";

export type CardTier = "featured" | "default";

/**
 * Bậc nổi bật của thẻ (SKILL.md 3.4). Bậc phụ không dùng thẻ.
 * - `featured`: viền thương hiệu + bóng rõ, tối đa 1–2 mục mỗi màn.
 * - `default`: viền mảnh, bóng rất nhẹ.
 */
export function Card({
  tier = "default",
  className = "",
  ...props
}: HTMLAttributes<HTMLElement> & { tier?: CardTier }) {
  return <section className={`${tier === "featured" ? "card-featured" : "card-padded"} ${className}`} {...props} />;
}
