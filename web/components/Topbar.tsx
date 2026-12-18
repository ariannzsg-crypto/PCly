"use client";

import { useRouter } from "next/navigation";
import { useAuth, useI18n, useRealtime } from "@/components/Providers";

export default function Topbar() {
  const { t, lang, setLang } = useI18n();
  const { devices, selectedId, setSelectedId, online, wsConnected } = useRealtime();
  const { logout } = useAuth();
  const router = useRouter();

  const selectedOnline = selectedId ? Boolean(online[selectedId]) : false;

  return (
    <header className="topbar glass">
      <div className="topbar-left">
        <span className="topbar-label">{t("dashboard.device")}</span>
        <select
          className="input select device-select"
          value={selectedId || ""}
          onChange={(event) => setSelectedId(event.target.value || null)}
          aria-label={t("dashboard.device")}
        >
          {devices.length === 0 && <option value="">—</option>}
          {devices.map((device) => (
            <option key={device.id} value={device.id}>
              {device.name} · {online[device.id] ? t("online") : t("offline")}
            </option>
          ))}
        </select>
        {selectedId && (
          <span className={`pill ${selectedOnline ? "pill-on" : "pill-off"}`}>
            <span className={`status-dot ${selectedOnline ? "on" : "off"}`} />
            {selectedOnline ? t("online") : t("offline")}
          </span>
        )}
      </div>
      <div className="topbar-right">
        <span className={`pill ${wsConnected ? "pill-on" : "pill-off"}`} title="relay WebSocket">
          <span className={`status-dot ${wsConnected ? "on" : "off"}`} />
          {wsConnected ? "WS" : "WS ·"}
        </span>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setLang(lang === "en" ? "fa" : "en")}>
          {lang === "en" ? "فارسی" : "English"}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm show-mobile"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
        >
          {t("nav.logout")}
        </button>
      </div>
    </header>
  );
}
