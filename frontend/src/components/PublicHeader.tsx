"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { UserOut } from "@/types/api";
import { getUser, homeFor, onSessionExpired } from "@/lib/auth";
import { Brand } from "@/components/Brand";
import { buttonClass } from "@/components/Button";
import { useScrolled } from "@/lib/useScrolled";
import { LayoutDashboard, LogIn, UserPlus } from "@/components/icons";

/** Header trang công khai: Đăng nhập / Đăng ký, hoặc lối vào trang cá nhân nếu đã đăng nhập. */
export function PublicHeader() {
  const [user, setUser] = useState<UserOut | null>(null);
  const [ready, setReady] = useState(false);
  const scrolled = useScrolled();

  useEffect(() => {
    setUser(getUser());
    setReady(true);
  }, []);

  // Phiên đăng nhập hết hạn khi đang ở trang công khai → hiện lại nút Đăng nhập / Đăng ký
  useEffect(() => onSessionExpired(() => setUser(null)), []);

  return (
    <header
      className={`sticky top-0 z-30 border-b transition duration-200 ${
        scrolled ? "border-cyan-200 bg-white/85 shadow-header backdrop-blur-md" : "border-transparent bg-white"
      }`}
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-2 px-4 sm:gap-3 sm:px-6">
        <Brand />
        <nav className="flex items-center gap-1 sm:gap-2" aria-label="Tài khoản">
          {!ready ? (
            <div className="skeleton h-9 w-36 rounded-lg" aria-hidden="true" />
          ) : user ? (
            <Link href={homeFor(user.role)} className={buttonClass(user.role === "doctor" ? "doctor" : "secondary")}>
              <LayoutDashboard className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{user.role === "doctor" ? "Cổng bác sĩ" : "Trang của tôi"}</span>
              <span className="sm:hidden">Vào trang</span>
            </Link>
          ) : (
            <>
              <Link href="/login" className={buttonClass("ghost", "md", "whitespace-nowrap px-2 sm:px-3")}>
                <LogIn className="hidden h-4 w-4 sm:block" aria-hidden="true" />
                Đăng nhập
              </Link>
              <Link href="/register" className={buttonClass("secondary", "md", "whitespace-nowrap px-3")}>
                <UserPlus className="hidden h-4 w-4 sm:block" aria-hidden="true" />
                Đăng ký
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
