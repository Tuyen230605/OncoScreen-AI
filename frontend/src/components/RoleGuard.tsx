"use client";
import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { Role } from "@/types/api";
import { clearSession, getUser, homeFor, loginHref, onSessionExpired } from "@/lib/auth";
import { Brand, SiteFooter } from "@/components/Brand";
import { Button } from "@/components/Button";
import {
  Bell,
  BookOpen,
  CalendarPlus,
  ChevronDown,
  ClipboardList,
  History,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  UserCircle,
  Users,
  type IconType,
} from "@/components/icons";

interface NavItem {
  href: string;
  label: string;
  icon: IconType;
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
  const [userName, setUserName] = useState("");
  const [openMenuPath, setOpenMenuPath] = useState<string | null>(null);
  const menuToggle = useRef<HTMLButtonElement>(null);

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
  const activeHref = navItems.find((item) => isActive(pathname, item))?.href;
  const menuOpen = openMenuPath === pathname;
  const roleLabel = isDoctor ? "Bác sĩ hỗ trợ" : "Bệnh nhân";

  return (
    <div className="min-h-screen bg-surface lg:grid lg:grid-cols-[224px_minmax(0,1fr)] xl:grid-cols-[244px_minmax(0,1fr)]">
      <a href="#workspace" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-3">
        Đến nội dung chính
      </a>
      <header
        className="sticky top-0 z-30 border-b border-line bg-white lg:h-dvh lg:border-b-0 lg:border-r"
        onKeyDown={(event) => {
          if (event.key === "Escape" && menuOpen) {
            setOpenMenuPath(null);
            menuToggle.current?.focus();
          }
        }}
      >
        <div className="flex max-h-[100dvh] flex-col lg:h-full lg:overflow-y-auto">
          <div className="flex min-h-16 shrink-0 items-center justify-between gap-2 px-4 sm:px-6 lg:min-h-[84px] lg:border-b lg:border-line lg:px-5">
            <Brand href={homeFor(role)} tone={role} subtitle={isDoctor ? "Cổng bác sĩ hỗ trợ" : "Cổng bệnh nhân"} />
            <div className="flex items-center gap-1 lg:hidden">
              <button
                type="button"
                ref={menuToggle}
                className="btn-secondary px-2.5"
                aria-expanded={menuOpen}
                aria-controls="workspace-navigation"
                onClick={() => setOpenMenuPath(menuOpen ? null : pathname)}
              >
                Menu
                <ChevronDown className={`h-4 w-4 transition-transform ${menuOpen ? "rotate-180" : ""}`} aria-hidden="true" />
              </button>
              <Button variant="ghost" onClick={handleLogout} className="min-w-[44px] px-2.5" aria-label="Đăng xuất">
                <LogOut className="h-[18px] w-[18px]" aria-hidden="true" />
              </Button>
            </div>
          </div>
          <nav
            id="workspace-navigation"
            aria-label="Điều hướng chính"
            className={`max-h-[calc(75dvh-4rem)] overflow-y-auto border-t border-line p-3 sm:px-5 lg:block lg:max-h-none lg:border-0 lg:px-3 lg:py-5 ${menuOpen ? "block" : "hidden"}`}
          >
            <ul className="space-y-1">
              {navItems.map(({ href, label, icon: Icon }) => {
                const active = href === activeHref;
                const activeStyle = isDoctor
                  ? "border-doctor-100 bg-doctor-50 text-doctor-700"
                  : "border-brand-100 bg-brand-50 text-brand-800";
                return (
                  <li key={href}>
                    <Link
                      href={href}
                      onClick={() => setOpenMenuPath(null)}
                      aria-current={active ? "page" : undefined}
                      className={`flex min-h-[46px] items-center gap-3 rounded-lg border px-3 text-sm transition-colors ${
                        active ? `font-semibold ${activeStyle}` : "border-transparent font-medium text-muted-ink hover:bg-surface hover:text-ink"
                      }`}
                    >
                      <Icon className="h-[19px] w-[19px] shrink-0" aria-hidden="true" />
                      {label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
          <div className="mt-auto hidden items-center gap-2.5 border-t border-line px-3 py-4 lg:flex">
            <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-full text-sm font-semibold ${isDoctor ? "bg-doctor-50 text-doctor-700" : "bg-brand-50 text-brand-800"}`} aria-hidden="true">
              <UserCircle className="h-[19px] w-[19px]" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="break-words text-sm font-semibold leading-snug text-ink">{userName}</p>
              <p className="mt-0.5 text-xs text-muted-ink">{roleLabel}</p>
            </div>
            <Button variant="ghost" onClick={handleLogout} className="min-w-[44px] px-2.5" aria-label="Đăng xuất" title="Đăng xuất">
              <LogOut className="h-[18px] w-[18px]" aria-hidden="true" />
            </Button>
          </div>
        </div>
      </header>

      <div className="flex min-h-screen min-w-0 flex-col">
        <main id="workspace" tabIndex={-1} className="site-container flex-1 py-6 sm:py-8 lg:py-9">
          {children}
        </main>
        <SiteFooter />
      </div>
    </div>
  );
}
