"use client";

import { useEffect, useState } from "react";
import { useI18n, useRealtime } from "@/components/Providers";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, Modal, PageHeader, errorLabel } from "@/components/ui";
import { api, errorDetail } from "@/lib/api";
import { formatTime } from "@/lib/format";
import type { Device } from "@/lib/types";

export default function DevicesPage() {
  const { t } = useI18n();
  const { devices, online, wsConnected, refreshDevices, selectedId, setSelectedId, selectedDevice } = useRealtime();
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<Device | null>(null);
  const [newName, setNewName] = useState("");
  const [revoking, setRevoking] = useState<Device | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void refreshDevices();
  }, [refreshDevices]);

  const rename = async () => {
    if (!renaming) return;
    const target = renaming;
    setBusy(true);
    setError(null);
    try {
      await api.patch<Device>(`/api/devices/${target.id}`, { name: newName.trim() });
      setRenaming(null);
      setMessage(`${t("devices.rename")}: ${newName.trim()}`);
      await refreshDevices();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  };

  const revoke = async () => {
    if (!revoking) return;
    const target = revoking;
    setBusy(true);
    setError(null);
    try {
      await api.delete(`/api/devices/${target.id}`);
      setRevoking(null);
      setMessage(t("devices.revoke"));
      await refreshDevices();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title={t("devices.title")} subtitle={t("devices.subtitle")} />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {message && <div className="alert alert-success">{message}</div>}

      <div className="split">
        <div className="stack">
          <GlassCard
            title={t("devices.title")}
            subtitle={`${devices.length} · WS ${wsConnected ? "●" : "○"}`}
            actions={<button type="button" className="btn btn-sm" onClick={() => void refreshDevices()}>{t("refresh")}</button>}
          >
            {devices.length === 0 ? (
              <EmptyState title={t("devices.noDevices")} text={t("devices.addNote")} />
            ) : (
              <div className="list">
                {devices.map((device) => {
                  const isOnline = device.online || Boolean(online[device.id]);
                  const active = selectedId === device.id;
                  return (
                    <div className="list-item" key={device.id} style={{ borderColor: active ? "var(--primary)" : undefined }}>
                      <div className="list-main">
                        <strong>{device.name} {active && <Badge tone="primary">✓</Badge>}</strong>
                        <small>{device.os_info || "—"}</small>
                        <small>{t("devices.machineCode")}: <code>{device.machine_code}</code></small>
                        <small>{t("devices.lastSeen")}: {device.last_seen_at ? formatTime(device.last_seen_at) : t("never")}</small>
                      </div>
                      <div className="stack" style={{ gap: 6, alignItems: "flex-end" }}>
                        <Badge tone={isOnline ? "success" : "muted"}>
                          <span className={`status-dot ${isOnline ? "on" : "off"}`} /> {isOnline ? t("online") : t("offline")}
                        </Badge>
                        <div className="row" style={{ gap: 5 }}>
                          <button type="button" className="btn btn-sm" onClick={() => setSelectedId(device.id)} disabled={active}>{t("dashboard.device")}</button>
                          <button type="button" className="btn btn-sm" onClick={() => { setRenaming(device); setNewName(device.name); }}>{t("devices.rename")}</button>
                          <button type="button" className="btn btn-sm btn-danger" onClick={() => setRevoking(device)}>{t("devices.revoke")}</button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </GlassCard>
        </div>

        <div className="stack">
          <GlassCard title={t("devices.addTitle")}>
            <ol className="stack" style={{ gap: 8, paddingInlineStart: 18, margin: 0, fontSize: 13 }}>
              <li>{t("devices.step1")}</li>
              <li>{t("devices.step2")}</li>
              <li>{t("devices.step3")}</li>
              <li>{t("devices.step4")}</li>
            </ol>
            <p className="metric-sub" style={{ marginTop: 12 }}>{t("devices.addNote")}</p>
          </GlassCard>

          <GlassCard title={t("selected_device") || t("dashboard.device")}>
            {selectedDevice ? (
              <dl className="kv">
                <dt>{t("hardware.name")}</dt><dd>{selectedDevice.name}</dd>
                <dt>{t("devices.os")}</dt><dd>{selectedDevice.os_info || "—"}</dd>
                <dt>{t("devices.machineCode")}</dt><dd><code>{selectedDevice.machine_code}</code></dd>
                <dt>{t("devices.linkedAt")}</dt><dd>{formatTime(selectedDevice.created_at)}</dd>
                <dt>{t("devices.status")}</dt><dd>{selectedDevice.online || online[selectedDevice.id] ? t("online") : t("offline")}</dd>
              </dl>
            ) : (
              <p className="metric-sub">{t("selectedDevice") || t("devices.noDevices")}</p>
            )}
          </GlassCard>
        </div>
      </div>

      <Modal
        open={renaming !== null}
        title={t("devices.rename")}
        onClose={() => setRenaming(null)}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setRenaming(null)}>{t("cancel")}</button>
            <button type="button" className="btn btn-primary" onClick={() => void rename()} disabled={busy || !newName.trim()}>{busy ? t("saving") : t("devices.saveName")}</button>
          </>
        }
      >
        <Field label={t("account.displayName")}>
          <input className="input" value={newName} onChange={(event) => setNewName(event.target.value)} maxLength={120} />
        </Field>
      </Modal>

      <Modal
        open={revoking !== null}
        title={t("devices.revoke")}
        onClose={() => setRevoking(null)}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setRevoking(null)}>{t("cancel")}</button>
            <button type="button" className="btn btn-danger" onClick={() => void revoke()} disabled={busy}>{t("confirm")}</button>
          </>
        }
      >
        <p>⚠️ {revoking ? t("devices.revokeConfirm", { name: revoking.name }) : ""}</p>
      </Modal>
    </>
  );
}
