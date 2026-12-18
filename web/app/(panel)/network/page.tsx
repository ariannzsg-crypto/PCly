"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, GlassCard, MetricCard, PageHeader, Sparkline, Spinner } from "@/components/ui";
import { formatBytes, formatNumber } from "@/lib/format";

type NetInterface = { name: string; up: boolean; speed_mbps: number | null; addresses: string[]; bytes_sent: number | null; bytes_recv: number | null };
type NetSample = { t: number; down: number | null; up: number | null; ping: number | null };
type NetStatus = {
  net_down: number | null;
  net_up: number | null;
  ping_ms: number | null;
  interfaces: NetInterface[];
  totals: { bytes_sent: number; bytes_recv: number } | null;
  history: NetSample[];
  per_app: { supported: boolean; items: unknown[]; reason: string };
};
type Diagnosis = { checks: { name: string; ok: boolean; detail: string }[]; issues: string[]; ok: boolean };

function normalize(values: (number | null)[]): (number | null)[] {
  const nums = values.filter((v): v is number => v !== null && !Number.isNaN(v));
  const max = Math.max(1, ...nums);
  return values.map((v) => (v === null ? null : (v / max) * 100));
}

export default function NetworkPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [status, setStatus] = useState<NetStatus | null>(null);
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<NetStatus>("network.status");
    if (result.ok && result.data) setStatus(result.data);
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setStatus(null);
    setDiagnosis(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
    if (!isOnline) return;
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [load, isOnline]);

  const diagnose = async () => {
    setDiagnosis(null);
    const result = await call<Diagnosis>("network.diagnose");
    if (result.ok && result.data) setDiagnosis(result.data);
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("network.title")} subtitle={t("network.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const fmt = (value: number | null | undefined, digits = 0) => (value === null || value === undefined ? null : formatNumber(value, digits));
  const history = status?.history || [];
  const down = history.map((h) => h.down);
  const up = history.map((h) => h.up);

  return (
    <>
      <PageHeader
        title={t("network.title")}
        subtitle={t("network.subtitle")}
        actions={
          <>
            <button type="button" className="btn btn-sm" onClick={() => void diagnose()} disabled={!isOnline || busy !== null}>
              {busy === "network.diagnose" ? <Spinner /> : t("network.diagnose")}
            </button>
          </>
        }
      />
      <ErrorBanner message={error} />
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}
      {!status && isOnline && <GlassCard><Spinner label={t("loading")} /></GlassCard>}
      {!isOnline && !status && <div className="alert">⚠️ {t("dashboard.offlineHint")}</div>}

      {status && (
        <>
          <div className="metric-grid">
            <MetricCard label={`${t("network.download")}`} value={fmt(status.net_down, 0)} unit="Kbit/s" icon="↓" progress={null} />
            <MetricCard label={`${t("network.upload")}`} value={fmt(status.net_up, 0)} unit="Kbit/s" icon="↑" progress={null} />
            <MetricCard label={t("network.ping")} value={fmt(status.ping_ms, 1)} unit="ms" icon="◎" progress={null} />
            <MetricCard label={t("hardware.total")} value={status.totals ? formatBytes(status.totals.bytes_recv) : null} unit={status.totals ? `↓ / ${formatBytes(status.totals.bytes_sent)} ↑` : undefined} icon="▤" progress={null} />
          </div>

          <GlassCard title={t("network.history")} subtitle="Kbit/s · last samples">
            {down.filter((v) => v !== null).length < 2 ? (
              <p className="metric-sub">{t("dashboard.waiting")}</p>
            ) : (
              <div className="stack" style={{ gap: 10 }}>
                <div>
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <span className="metric-label">↓ {t("network.download")}</span>
                    <span className="metric-label">{fmt(status.net_down)} Kbit/s</span>
                  </div>
                  <Sparkline values={normalize(down)} color="var(--primary)" height={78} />
                </div>
                <div>
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <span className="metric-label">↑ {t("network.upload")}</span>
                    <span className="metric-label">{fmt(status.net_up)} Kbit/s</span>
                  </div>
                  <Sparkline values={normalize(up)} color="var(--accent)" height={64} />
                </div>
              </div>
            )}
          </GlassCard>

          <div className="split">
            <GlassCard title={t("network.interfaces")}>
              {status.interfaces.length === 0 ? (
                <p className="metric-sub">{t("unavailable")}</p>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead><tr><th>{t("network.interface")}</th><th>{t("network.status")}</th><th>{t("network.address")}</th><th>{t("network.speed")}</th></tr></thead>
                    <tbody>
                      {status.interfaces.map((iface) => (
                        <tr key={iface.name}>
                          <td>{iface.name}</td>
                          <td><Badge tone={iface.up ? "success" : "muted"}>{iface.up ? t("network.up") : t("network.down")}</Badge></td>
                          <td>{iface.addresses.length > 0 ? iface.addresses.join(", ") : "—"}</td>
                          <td>{iface.speed_mbps ? `${iface.speed_mbps} ${t("network.mbps")}` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </GlassCard>

            <GlassCard title={t("network.perApp")}>
              <div className="alert alert-warning">
                {t("network.perAppUnavailable")}
                <div className="metric-sub" style={{ marginTop: 6 }}><code>{status.per_app.reason}</code></div>
              </div>
            </GlassCard>
          </div>
        </>
      )}

      {diagnosis && (
        <GlassCard title={t("network.checks")} actions={<Badge tone={diagnosis.ok ? "success" : "warning"}>{diagnosis.ok ? t("network.allOk") : `${diagnosis.issues.length} ${t("network.issues")}`}</Badge>}>
          <div className="list">
            {diagnosis.checks.map((check) => (
              <div className="list-item" key={check.name}>
                <div className="list-main">
                  <strong>{check.name}</strong>
                  <small>{check.detail}</small>
                </div>
                <Badge tone={check.ok ? "success" : "danger"}>{check.ok ? "✓" : "✕"}</Badge>
              </div>
            ))}
          </div>
        </GlassCard>
      )}
    </>
  );
}
