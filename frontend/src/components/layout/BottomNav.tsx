"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpen, HandCoins, House, Mic, Package, type LucideIcon } from "lucide-react";
import { useLanguage } from "@/i18n/language";
import { labels, type Label } from "@/i18n/labels";

interface NavItem {
  href: string;
  icon: LucideIcon;
  label: Label;
  /** Other sections this tab stands for (bills live under the books). */
  also?: string[];
}

const left: NavItem[] = [
  { href: "/dashboard", icon: House, label: labels.navHome },
  { href: "/inventory", icon: Package, label: labels.navStock },
];
const right: NavItem[] = [
  { href: "/baaki", icon: HandCoins, label: labels.navBaaki },
  { href: "/bookkeeping", icon: BookOpen, label: labels.navHisab, also: ["/bills"] },
];

function NavLink({ item, active }: { item: NavItem; active: boolean }) {
  const { t } = useLanguage();
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={`flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 rounded-control text-caption ${
        active ? "text-terracotta-700" : "text-ink-muted"
      }`}
    >
      <span
        className={`flex h-8 w-14 items-center justify-center rounded-full transition-colors ${active ? "bg-rose-100" : ""}`}
      >
        <Icon aria-hidden className="size-6" strokeWidth={active ? 2.4 : 2} />
      </span>
      <span className={active ? "font-medium" : undefined}>{t(item.label)}</span>
    </Link>
  );
}

/** Mobile bottom navigation: 4 labelled tabs plus a raised assistant button. */
export function BottomNav() {
  const { t } = useLanguage();
  const pathname = usePathname();
  const matches = (href: string) => pathname === href || pathname.startsWith(`${href}/`);
  const isActive = (href: string, also: string[] = []) => [href, ...also].some(matches);

  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-20 border-t border-sage-300/40 bg-surface/95 pb-[env(safe-area-inset-bottom)] shadow-[0_-4px_16px_-8px_rgb(31_30_29/0.12)] backdrop-blur"
    >
      <div className="mx-auto flex max-w-lg items-end px-2">
        {left.map((item) => (
          <NavLink key={item.href} item={item} active={isActive(item.href, item.also)} />
        ))}

        <Link
          href="/assistant"
          aria-current={isActive("/assistant") ? "page" : undefined}
          className="-mt-6 flex flex-1 flex-col items-center gap-0.5 text-caption text-ink-muted"
        >
          <span className="flex size-16 items-center justify-center rounded-full bg-gradient-to-br from-terracotta-500 to-terracotta-700 text-white shadow-lg ring-4 ring-canvas">
            <Mic aria-hidden className="size-7" />
          </span>
          <span className="pb-1">{t(labels.navAssistant)}</span>
        </Link>

        {right.map((item) => (
          <NavLink key={item.href} item={item} active={isActive(item.href, item.also)} />
        ))}
      </div>
    </nav>
  );
}
