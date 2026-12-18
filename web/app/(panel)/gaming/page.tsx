"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, Modal, PageHeader, Spinner } from "@/components/ui";
import { formatNumber, formatTime } from "@/lib/format";

type GameEntry = {
  id: string;
  name: string;
  path: string;
  source: string;
  profile_supported: boolean;
  running: boolean;
  profile: { profile_name: string; settings: { resolution?: string; fps_limit?: number; notes?: string } } | null;
};

type GamingList = {
  games: GameEntry[];
  running: string[];
  active: string | null;
  fps: number | null;
  frame_time_ms: number | null;
  fps_available: boolean;
};

type Session = {
  game_id: string;
  game_name: string;
  started_at: string;
  duration_s: number;
  sample_count: number;
  avg_fps: number | null;
  min_fps: number | null;
  avg_frame_time_ms: number | null;
  avg_cpu_temp: number | null;
  max_cpu_temp: number | null;
  avg_gpu_temp: number | null;
  max_gpu_temp: number | null;
  avg_cpu_usage: number | null;
  avg_gpu_usage: number | null;
  avg_ram_usage: number | null;
};

type GamingHistory = { sessions: Session[]; sample_count: number };

export default function GamingPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [list, setList] = useState<GamingList | null>(null);
  const [history, setHistory] = useState<GamingHistory | null>(null);
  const [editing, setEditing] = useState<GameEntry | null>(null);
  const [profileName, setProfileName] = useState("");
  const [resolution, setResolution] = useState("1080p");
  const [fpsLimit, setFpsLimit] = useState("0");
  const [notes, setNotes] = useState("");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const games = await call<GamingList>("gaming.list");
    if (games.ok && games.data) setList(games.data);
    const hist = await call<GamingHistory>("gaming.history");
    if (hist.ok && hist.data) setHistory(hist.data);
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setList(null);
    setHistory(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
    if (!isOnline) return;
    const timer = setInterval(() => void load(), 8000);
    return () => clearInterval(timer);
  }, [load, isOnline]);

  const openEditor = (game: GameEntry) => {
    setEditing(game);
    setProfileName(game.profile?.profile_name || `${game.name} profile`);
    setResolution(game.profile?.settings?.resolution || "1080p");
    setFpsLimit(String(game.profile?.settings?.fps_limit ?? 0));
    setNotes(game.profile?.settings?.notes || "");
    setSavedMsg(null);
  };

  const saveProfile = async () => {
    if (!editing) return;
    const result = await call("gaming.profile.save", {
      game_id: editing.id,
      profile_name: profileName,
      settings: { resolution, fps_limit: Number(fpsLimit) || 0, notes },
    });
    if (result.ok) {
      setSavedMsg(t("gaming.saved"));
      await load();
    }
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("gaming.title")} subtitle={t("gaming.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const fmt = (value: number | null | undefined, digits = 0) => (value === null || value === undefined ? t("unavailable") : formatNumber(value, digits) ?? t("unavailable"));

  return (
    <>
      <PageHeader
        title={t("gaming.title")}
        subtitle={t("gaming.subtitle")}
        actions={<button type="button" className="btn btn-sm" onClick={() => void load()} disabled={!isOnline || busy !== null}>{t("refresh")}</button>}
      />
      <ErrorBanner message={error} />
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}
      {!list && isOnline && <GlassCard><Spinner label={t("loading")} /></GlassCard>}

      {list && (
        <>
          <div className="metric-grid">
            <div className="glass metric-card">
              <div className="metric-top"><span className="metric-label">{t("gaming.runningGame")}</span><span className="metric-icon">◆</span></div>
              <div className="metric-value" style={{ fontSize: 18 }}>
                {list.active ? list.games.find((g) => g.id === list.active)?.name || list.active : t("gaming.noActiveGame")}
              </div>
            </div>
            <div className="glass metric-card">
              <div className="metric-top"><span className="metric-label">{t("gaming.fps")}</span><span className="metric-icon">▶</span></div>
              <div className={`metric-value ${list.fps === null ? "metric-unavailable" : ""}`}>{list.fps === null ? t("unavailable") : formatNumber(list.fps, 1)}</div>
              <div className="metric-sub">{t("gaming.fpsUnavailable")}</div>
            </div>
            <div className="glass metric-card">
              <div className="metric-top"><span className="metric-label">{t("gaming.frameTime")}</span><span className="metric-icon">◷</span></div>
              <div className={`metric-value ${list.frame_time_ms === null ? "metric-unavailable" : ""}`}>{list.frame_time_ms === null ? t("unavailable") : `${formatNumber(list.frame_time_ms, 1)} ms`}</div>
              <div className="metric-sub">{t("gaming.fps")}: {list.fps_available ? "PresentMon" : t("unavailable")}</div>
            </div>
          </div>

          <GlassCard title={t("gaming.installedGames")} subtitle={`${list.games.length}`}>
            {list.games.length === 0 ? (
              <p className="metric-sub">{t("gaming.noGames")}</p>
            ) : (
              <div className="list">
                {list.games.map((game) => (
                  <div className="list-item" key={`${game.id}-${game.path}`}>
                    <div className="list-main">
                      <strong>{game.name} {game.running && <Badge tone="success">● {t("gaming.runningGame")}</Badge>}</strong>
                      <small>{game.source} · {game.path || "—"}</small>
                      <small>
                        <Badge tone={game.profile_supported ? "primary" : "muted"}>{game.profile_supported ? t("gaming.supported") : t("gaming.unsupported")}</Badge>{" "}
                        {game.profile && <Badge tone="success">{game.profile.profile_name}</Badge>}
                      </small>
                    </div>
                    <button type="button" className="btn btn-sm" onClick={() => openEditor(game)} disabled={!isOnline}>
                      {t("gaming.profile")}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>

          <GlassCard title={t("gaming.history")} subtitle={`${t("gaming.samples")}: ${history?.sample_count ?? 0}`}>
            {!history || history.sessions.length === 0 ? (
              <p className="metric-sub">{t("gaming.noHistory")}</p>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{t("gaming.runningGame")}</th>
                      <th>{t("devices.lastSeen")}</th>
                      <th>{t("gaming.duration")}</th>
                      <th>{t("gaming.avgFps")}</th>
                      <th>{t("gaming.avgCpu")}</th>
                      <th>{t("gaming.avgGpu")}</th>
                      <th>{t("gaming.maxCpuTemp")}</th>
                      <th>{t("gaming.maxGpuTemp")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.sessions.map((session, index) => (
                      <tr key={`${session.game_id}-${session.started_at}-${index}`}>
                        <td>{session.game_name}</td>
                        <td>{formatTime(session.started_at)}</td>
                        <td>{Math.round(session.duration_s)} s</td>
                        <td>{session.avg_fps === null ? t("unavailable") : `${formatNumber(session.avg_fps, 1)}`}</td>
                        <td>{fmt(session.avg_cpu_usage)} %</td>
                        <td>{fmt(session.avg_gpu_usage)} %</td>
                        <td>{fmt(session.max_cpu_temp)} °C</td>
                        <td>{fmt(session.max_gpu_temp)} °C</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>
        </>
      )}

      <Modal
        open={editing !== null}
        title={editing ? `${t("gaming.profile")} · ${editing.name}` : t("gaming.profile")}
        onClose={() => setEditing(null)}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setEditing(null)}>{t("close")}</button>
            <button type="button" className="btn btn-primary" onClick={() => void saveProfile()} disabled={busy !== null}>{busy ? t("saving") : t("gaming.saveProfile")}</button>
          </>
        }
      >
        {savedMsg && <div className="alert alert-success">{savedMsg}</div>}
        <ErrorBanner message={error} />
        <Field label={t("gaming.profileName")}>
          <input className="input" value={profileName} onChange={(event) => setProfileName(event.target.value)} maxLength={80} />
        </Field>
        <div className="grid grid-2">
          <Field label={t("gaming.resolution")}>
            <select className="input select" value={resolution} onChange={(event) => setResolution(event.target.value)}>
              <option value="720p">720p</option>
              <option value="1080p">1080p</option>
              <option value="1440p">1440p</option>
            </select>
          </Field>
          <Field label={t("gaming.fpsLimit")}>
            <input className="input" type="number" min={0} max={1000} value={fpsLimit} onChange={(event) => setFpsLimit(event.target.value)} />
          </Field>
        </div>
        <Field label={t("gaming.notes")}>
          <textarea className="input" value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={500} />
        </Field>
      </Modal>
    </>
  );
}
