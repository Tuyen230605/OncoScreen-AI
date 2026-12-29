import type { ButtonHTMLAttributes } from "react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "doctor" | "quiet";

const VARIANT: Record<ButtonVariant, string> = {
  primary: "btn-primary",
  secondary: "btn-secondary",
  ghost: "btn-ghost",
  danger: "btn-danger",
  doctor: "btn-doctor",
  quiet: "btn-quiet",
};

/** Class nút cho `<Link>`; nút thường dùng `<Button>`. `quiet`: nút chữ bậc phụ (mở nguồn, chi tiết, tuỳ chọn). */
export function buttonClass(variant: ButtonVariant = "secondary", size: "md" | "lg" = "md", className = ""): string {
  return [VARIANT[variant], size === "lg" ? "btn-lg" : "", className].filter(Boolean).join(" ");
}

export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; size?: "md" | "lg" }) {
  return <button type={type} className={buttonClass(variant, size, className)} {...props} />;
}
