"use client";
import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { Role } from "@/types/api";
import { clearSession, getUser, homeFor, loginHref, onSessionExpired } from "@/lib/auth";
import { Brand, SiteFooter } from "@/components/Brand";
import { useScrolled } from "@/lib/useScrolled";
import { Button } from "@/components/Button";
import { NavTabs, type NavTab } from "@/components/Tabs";
import {
  Bell,
  BookOpen,
  CalendarPlus,
  ClipboardList,
  History,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  UserCircle,
  Users,
} from "@/components/icons";

interface NavItem extends NavTab {
  /** Các tiền tố đường dẫn cũng được tính là mục này (vd. trang chi tiết). */
  match?: string[];
}

const PATIENT_NAV: NavItem[] = [
  { href: "/patient", label: "Tổng quan", icon: LayoutDashboard, match: ["/patient/visits"] },
  { href: "/patient/chat", label: "Trợ lý", icon: MessageSquare },
  { href: "/patient/book", label: "Đặt lịch", icon: CalendarPlus },
  { href: "/patient/record", label: "Hồ sơ", icon: History },
  { href: "/patient/reminders", label: "Nhắc lịch", icon: Bell },
  { href: "/patient/education", label: "Tài liệu", icon: BookOpen },
  { href: "/patient/profile", label: "Sức khoẻ", icon: UserCircle },
];

const DOCTOR_NAV: NavItem[] = [
  { href: "/doctor", label: "Hàng chờ khám", icon: ClipboardList, match: ["/doctor/encounters"] },
  { href: "/doctor/patients", label: "Bệnh nhân", icon: Users },
];

function isActive(pathname: string, item: NavItem): boolean {
  if (pathname === item.href) return true;
  if (item.match?.some((p) => pathname.startsWith(p))) return true;
  const isRoot = item.href === "/patient" || item.href === "/doctor";
  return !isRoot && pathname.startsWith(`${item.href}/`);
}

const currentPath = () => `${window.location.pathname}${window.location.search}`;

/**
 * Khung trang theo vai trò:
 * - Chưa đăng nhập → /login?next=<trang hiện tại>
 * - Sai vai trò → về trang của vai trò đó
 * - JWT hết hạn giữa chừng (API trả 401, phiên đã bị xoá) → /login?next=<trang hiện tại>
 */
export function RoleGuard({ role, children }: { role: Role; children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ok, setOk] = useState(false);
  const scrolled = useScrolled();
  const [userName, setUserName] = useState("");

  useEffect(() => {
    const u = getUser();
    if (!u) {
      router.replace(loginHref(currentPath()));
    } else if (u.role !== role) {
      router.replace(homeFor(u.role));
    } else {
      setUserName(u.full_name);
      setOk(true);
    }
  }, [role, router]);

  useEffect(
    () =>
      onSessionExpired(() => {
        setOk(false);
        router.replace(loginHref(currentPath()));
      }),
    [router],
  );

  function handleLogout() {
    clearSession();
    router.replace("/");
  }

  if (!ok) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface">
        <div className="w-full max-w-md space-y-3 px-4" aria-busy="true" aria-label="Đang tải">
          <div className="skeleton h-8 w-40" />
          <div className="skeleton h-24 rounded-xl" />
          <div className="skeleton h-24 rounded-xl" />
        </div>
      </div>
    );
  }

  const isDoctor = role === "doctor";
  const navItems = isDoctor ? DOCTOR_NAV : PATIENT_NAV;
  const roleBadgeClass = isDoctor
    ? "bg-indigo-100 text-indigo-800 border border-indigo-200"
    : "bg-teal-100 text-teal-800 border border-teal-200";

  const nav = (
    <NavTabs
      items={navItems}
      activeHref={navItems.find((item) => isActive(pathname, item))?.href ?? null}
      tone={isDoctor ? "doctor" : "patient"}
      label="Điều hướng chính"
    />
  );

  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <header
        className={`sticky top-0 z-30 border-b transition duration-200 ${
          scrolled ? "border-cyan-200 bg-white/85 shadow-header backdrop-blur-md" : "border-cyan-200 bg-white"
        }`}
      >
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-4 px-4 sm:px-6">
          <Brand
            href={homeFor(role)}
            tone={isDoctor ? "doctor" : "patient"}
            subtitle={isDoctor ? "Cổng bác sĩ hỗ trợ" : "Cổng bệnh nhân"}
          />
          {isDoctor && <div className="hidden min-w-0 flex-1 self-end lg:block">{nav}</div>}
          <div className="ml-auto flex items-center gap-3">
            <div className="hidden flex-col items-end text-right sm:flex">
              <span className="max-w-[12rem] truncate text-sm font-semibold leading-tight text-slate-900">{userName}</span>
              <span className={`badge mt-0.5 text-[10px] ${roleBadgeClass}`}>{isDoctor ? "Bác sĩ hỗ trợ" : "Bệnh nhân"}</span>
            </div>
            <Button variant="ghost" onClick={handleLogout} className="min-w-[44px] px-2.5" aria-label="Đăng xuất">
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">Đăng xuất</span>
            </Button>
          </div>
        </div>
        <div className={`mx-auto max-w-6xl px-2 sm:px-4 ${isDoctor ? "lg:hidden" : ""}`}>{nav}</div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        <div key={pathname} className="panel-enter">
          {children}
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
