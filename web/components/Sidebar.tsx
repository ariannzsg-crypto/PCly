"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth, useI18n, useRealtime } from "@/components/Providers";

const GROUPS: { title: string; items: { href: string; key: string; icon: string }[] }[] = [
  {
    title: "nav.sectionMonitor",
    items: [
      { href: "/dashboard", key: "nav.dashboard", icon: "◈" },
      { href: "/hardware", key: "nav.hardware", icon: "❖" },
      { href: "/gaming", key: "nav.gaming", icon: "◆" },
      { href: "/network", key: "nav.network", icon: "◎" },
      { href: "/notifications", key: "nav.notifications", icon: "◉" },
    ],
  },
  {
    title: "nav.sectionControl",
    items: [
      { href: "/recording", key: "nav.recording", icon: "●" },
      { href: "/rgb", key: "nav.rgb", icon: "✺" },
      { href: "/fan", key: "nav.fan", icon: "✻" },
      { href: "/gpu", key: "nav.gpu", icon: "▣" },
      { href: "/windows", key: "nav.windows", icon: "▤" },
      { href: "/files", key: "nav.files", icon: "▧" },
      { href: "/devices", key: "nav.devices", icon: "▥" },
    ],
  },
  {
    title: "nav.sectionAccount",
    items: [
      { href: "/settings", key: "nav.settings", icon: "◇" },
      { href: "/themes", key: "nav.themes", icon: "❂" },
      { href: "/security", key: "nav.security", icon: "⬡" },
    ],
  },
];

export default function Sidebar() {
  const { t } = useI18n();
  const { user, logout } = useAuth();
  const { wsConnected, devices } = useRealtime();
  const pathname = usePathname();
  const router = useRouter();

  const onlineCount = devices.filter((device) => device.online).length;

  return (
    <aside className="sidebar glass">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">
          <span>P</span>
        </div>
        <div>
          <div className="brand-name">PCly</div>
          <div className="brand-tag">{t("tagline")}</div>
        </div>
      </div>

      <nav className="nav" aria-label="Main navigation">
        {GROUPS.map((group) => (
          <div className="nav-group" key={group.title}>
            <div className="nav-group-title">{t(group.title)}</div>
            {group.items.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link key={item.href} href={item.href} className={`nav-item ${active ? "active" : ""}`} aria-current={active ? "page" : undefined}>
                  <span className="nav-icon" aria-hidden="true">{item.icon}</span>
                  <span>{t(item.key)}</span>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="sidebar-foot">
        <div className="live-pill">
          <span className={`status-dot ${wsConnected ? "on" : "off"}`} />
          <span>{wsConnected ? t("dashboard.live") : t("offline")}</span>
          <span className="live-count">{onlineCount}/{devices.length}</span>
        </div>
        <div className="user-chip">
          <span className="avatar" aria-hidden="true">{(user?.display_name || "P").slice(0, 1).toUpperCase()}</span>
          <div className="user-meta">
            <strong>{user?.display_name || "—"}</strong>
            <small>{user?.email || (user?.telegram_username ? `@${user.telegram_username}` : "Telegram")}</small>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
          >
            {t("nav.logout")}
          </button>
        </div>
      </div>
    </aside>
  );
}
