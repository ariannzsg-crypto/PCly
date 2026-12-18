"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, Modal, PageHeader, Spinner, errorLabel } from "@/components/ui";
import { formatBytes, formatTime } from "@/lib/format";

type FileEntry = {
  path: string;
  name: string;
  kind: string;
  size_bytes: number;
  modified: number;
  mime: string;
  relative: string;
};

type ListResult = {
  files: FileEntry[];
  count: number;
  total_size_bytes: number;
  output_dir: string;
  disk_free_bytes: number | null;
  disk_total_bytes: number | null;
};

type PreviewResult = FileEntry & {
  inline: boolean;
  inline_base64?: string;
  thumbnail_base64: string | null;
  duration_s: number | null;
  active: boolean;
};

export default function FilesPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [kind, setKind] = useState<"all" | "recordings" | "screenshots">("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"date" | "name" | "size">("date");
  const [list, setList] = useState<ListResult | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState<FileEntry | null>(null);
  const [moveTarget, setMoveTarget] = useState<FileEntry | null>(null);
  const [moveDir, setMoveDir] = useState("");
  const searchRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<ListResult>("files.list", { kind, query, sort, order: "desc", limit: 300 });
    if (result.ok && result.data) setList(result.data);
  }, [call, kind, query, sort, selectedId, isOnline]);

  useEffect(() => {
    setList(null);
    setMessage(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  const openPreview = async (file: FileEntry) => {
    setMessage(null);
    const result = await call<PreviewResult>("files.preview", { path: file.path });
    if (result.ok && result.data) {
      setPreview(result.data);
      setPreviewOpen(true);
    }
  };

  const doDelete = async () => {
    if (!confirmDelete) return;
    const target = confirmDelete;
    setConfirmDelete(null);
    setMessage(null);
    const result = await call("files.delete", { path: target.path, confirm: true });
    if (result.ok) {
      setMessage(`${t("delete")}: ${target.name}`);
      await load();
    }
  };

  const doMove = async () => {
    if (!moveTarget) return;
    const target = moveTarget;
    const destination = moveDir.trim();
    if (!destination) return;
    setMoveTarget(null);
    setMoveDir("");
    setMessage(null);
    const result = await call<{ moved_to: string }>("files.move", { path: target.path, destination_dir: destination, confirm: true });
    if (result.ok) {
      setMessage(`${t("files.moveBtn")}: ${target.name}`);
      await load();
    }
  };

  const sendTelegram = async (file: FileEntry) => {
    setMessage(null);
    const result = await call("files.send_telegram", { path: file.path });
    if (result.ok) setMessage(t("files.queued"));
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("files.title")} subtitle={t("files.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title={t("files.title")}
        subtitle={t("files.subtitle")}
        actions={
          <>
            <button type="button" className="btn btn-sm" onClick={() => void load()} disabled={!isOnline || busy !== null}>{t("refresh")}</button>
          </>
        }
      />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {message && <div className="alert alert-success">{message}</div>}
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}

      <GlassCard title={t("files.storage")}>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <div className="metric-label">{t("files.totalSize")}</div>
            <div className="metric-value" style={{ fontSize: 19 }}>{list ? formatBytes(list.total_size_bytes) : t("unavailable")}</div>
            <div className="metric-sub">{list ? `${list.count} · ${list.output_dir}` : "—"}</div>
          </div>
          <div>
            <div className="metric-label">{t("files.diskFree")}</div>
            <div className="metric-value" style={{ fontSize: 19 }}>{list && list.disk_free_bytes !== null ? formatBytes(list.disk_free_bytes) : t("unavailable")}</div>
            <div className="metric-sub">{list && list.disk_total_bytes !== null ? formatBytes(list.disk_total_bytes) : "—"}</div>
          </div>
        </div>
      </GlassCard>

      <GlassCard>
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
          <div className="tabs">
            {(["all", "recordings", "screenshots"] as const).map((item) => (
              <button key={item} type="button" className={`tab ${kind === item ? "active" : ""}`} onClick={() => setKind(item)}>
                {item === "all" ? t("files.all") : item === "recordings" ? t("files.recordingsKind") : t("files.screenshotsKind")}
              </button>
            ))}
          </div>
          <div className="row">
            <input
              className="input"
              style={{ width: 210 }}
              placeholder={t("files.searchPlaceholder")}
              value={query}
              onChange={(event) => {
                const value = event.target.value;
                if (searchRef.current) clearTimeout(searchRef.current);
                searchRef.current = setTimeout(() => setQuery(value), 300);
              }}
              aria-label={t("search")}
            />
            <select className="input select" style={{ width: 150 }} value={sort} onChange={(event) => setSort(event.target.value as "date" | "name" | "size")}>
              <option value="date">{t("files.sortDate")}</option>
              <option value="name">{t("files.sortName")}</option>
              <option value="size">{t("files.sortSize")}</option>
            </select>
          </div>
        </div>

        {!list && isOnline && <Spinner label={t("loading")} />}
        {list && list.files.length === 0 && <p className="metric-sub">{t("files.empty")}</p>}
        {list && list.files.length > 0 && (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr><th>{t("hardware.name")}</th><th>{t("files.type")}</th><th>{t("recording.size")}</th><th>{t("files.sortDate")}</th><th>{t("actions")}</th></tr>
              </thead>
              <tbody>
                {list.files.map((file) => (
                  <tr key={file.path}>
                    <td>
                      <strong>{file.name}</strong>
                      {file.kind === "screenshot" && <> <Badge tone="primary">📷</Badge></>}
                    </td>
                    <td>{file.mime}</td>
                    <td>{formatBytes(file.size_bytes)}</td>
                    <td>{formatTime(file.modified)}</td>
                    <td>
                      <div className="row" style={{ gap: 5 }}>
                        <button type="button" className="btn btn-sm" onClick={() => void openPreview(file)} disabled={busy !== null}>{t("files.preview")}</button>
                        <button type="button" className="btn btn-sm" onClick={() => void sendTelegram(file)} disabled={busy !== null}>{t("files.sendTelegram")}</button>
                        <button type="button" className="btn btn-sm" onClick={() => { setMoveTarget(file); setMoveDir("clips"); }} disabled={busy !== null}>{t("files.moveBtn")}</button>
                        <button type="button" className="btn btn-sm btn-danger" onClick={() => setConfirmDelete(file)} disabled={busy !== null}>{t("delete")}</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>

      <Modal open={previewOpen} title={preview ? `${t("files.previewTitle")} · ${preview.name}` : t("files.previewTitle")} onClose={() => setPreviewOpen(false)}>
        {preview && (
          <>
            {preview.inline && preview.inline_base64 ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img className="preview-img" src={`data:${preview.mime};base64,${preview.inline_base64}`} alt={preview.name} />
            ) : preview.thumbnail_base64 ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img className="preview-img" src={`data:image/jpeg;base64,${preview.thumbnail_base64}`} alt={preview.name} />
            ) : (
              <div className="alert">{t("files.noPreview")}</div>
            )}
            <dl className="kv">
              <dt>{t("files.type")}</dt><dd>{preview.mime}</dd>
              <dt>{t("recording.size")}</dt><dd>{formatBytes(preview.size_bytes)}</dd>
              <dt>{t("files.sortDate")}</dt><dd>{formatTime(preview.modified)}</dd>
              {preview.duration_s !== null && (<><dt>{t("files.duration")}</dt><dd>{preview.duration_s} s</dd></>)}
              {preview.active && (<><dt>{t("devices.status")}</dt><dd><Badge tone="danger">{t("files.active")}</Badge></dd></>)}
              <dt>{t("nav.files")}</dt><dd><code>{preview.path}</code></dd>
            </dl>
          </>
        )}
      </Modal>

      <Modal
        open={confirmDelete !== null}
        title={t("delete")}
        onClose={() => setConfirmDelete(null)}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setConfirmDelete(null)}>{t("cancel")}</button>
            <button type="button" className="btn btn-danger" onClick={() => void doDelete()}>{t("confirm")}</button>
          </>
        }
      >
        <p>{confirmDelete ? t("files.deleteConfirm", { name: confirmDelete.name }) : ""}</p>
      </Modal>

      <Modal
        open={moveTarget !== null}
        title={t("files.moveBtn")}
        onClose={() => setMoveTarget(null)}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setMoveTarget(null)}>{t("cancel")}</button>
            <button type="button" className="btn btn-primary" onClick={() => void doMove()} disabled={!moveDir.trim()}>{t("confirm")}</button>
          </>
        }
      >
        <Field label={t("files.moveTo")} hint={moveTarget?.name}>
          <input className="input" value={moveDir} onChange={(event) => setMoveDir(event.target.value)} placeholder={t("files.movePrompt")} />
        </Field>
      </Modal>
    </>
  );
}
