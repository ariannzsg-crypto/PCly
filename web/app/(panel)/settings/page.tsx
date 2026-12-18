"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth, useI18n } from "@/components/Providers";
import { Badge, ErrorBanner, Field, GlassCard, PageHeader, Spinner, Toggle, errorLabel } from "@/components/ui";
import { api, errorDetail } from "@/lib/api";
import type { Lang } from "@/lib/i18n";

type TestEmailResult = { ok: boolean; error: string | null };

export default function SettingsPage() {
  const { t, lang, setLang } = useI18n();
  const { user, patchAccount } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [locale, setLocale] = useState<Lang>("en");
  const [notifyTelegram, setNotifyTelegram] = useState(true);
  const [notifyEmail, setNotifyEmail] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);
  const [emailResult, setEmailResult] = useState<TestEmailResult | null>(null);

  useEffect(() => {
    if (!user) return;
    setDisplayName(user.display_name);
    setLocale(user.locale === "fa" ? "fa" : "en");
    setNotifyTelegram(user.notify_telegram);
    setNotifyEmail(user.notify_email);
  }, [user]);

  const save = async () => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await patchAccount({ display_name: displayName.trim(), locale, notify_telegram: notifyTelegram, notify_email: notifyEmail });
      setLang(locale);
      setMessage(t("account.saved"));
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  };

  const sendTestEmail = async () => {
    setTesting(true);
    setError(null);
    setEmailResult(null);
    try {
      const result = await api.post<TestEmailResult>("/api/account/test-email");
      setEmailResult(result);
    } catch (err) {
      setEmailResult({ ok: false, error: errorDetail(err) });
    } finally {
      setTesting(false);
    }
  };

  if (!user) {
    return (
      <GlassCard>
        <Spinner label={t("loading")} />
      </GlassCard>
    );
  }

  return (
    <>
      <PageHeader title={t("account.title")} subtitle={t("account.subtitle")} />
      <ErrorBanner message={error} />
      {message && <div className="alert alert-success">{message}</div>}

      <div className="split">
        <div className="stack">
          <GlassCard title={t("account.profile")}>
            <div className="stack">
              <Field label={t("account.displayName")}>
                <input className="input" value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={120} />
              </Field>
              <Field label={t("account.email")}>
                <input className="input" value={user.email || "—"} disabled />
              </Field>
              <Field label={t("account.language")}>
                <select className="input select" value={locale} onChange={(event) => setLocale(event.target.value as Lang)}>
                  <option value="en">English</option>
                  <option value="fa">فارسی</option>
                </select>
              </Field>
              <div className="row">
                <button type="button" className="btn btn-primary" onClick={() => void save()} disabled={busy}>{busy ? t("saving") : t("account.saveProfile")}</button>
                <Link href="/security" className="btn">{t("account.passwordTitle")} → {t("security.passwordTitle")}</Link>
              </div>
            </div>
          </GlassCard>

          <GlassCard title={t("account.notificationsTitle")} subtitle={t("account.emailHint")}>
            <div className="stack">
              <Toggle checked={notifyEmail} onChange={setNotifyEmail} label={t("account.notifyEmail")} />
              <Toggle checked={notifyTelegram} onChange={setNotifyTelegram} label={t("account.notifyTelegram")} />
              <div className="row">
                <Badge tone={user.telegram_linked ? "success" : "muted"}>
                  {user.telegram_linked ? `${t("success")}${user.telegram_username ? ` · @${user.telegram_username}` : ""}` : "Telegram —"}
                </Badge>
                {!user.telegram_linked && <Link href="/security" className="btn btn-sm">{t("security.generateLinkCode")}</Link>}
              </div>
              <div className="row">
                <button type="button" className="btn" onClick={() => void sendTestEmail()} disabled={testing || !user.email}>
                  {testing ? <Spinner /> : `✉️ ${t("account.testEmail")}`}
                </button>
                {emailResult && (
                  emailResult.ok ? (
                    <Badge tone="success">✓ {t("account.emailSent")}</Badge>
                  ) : (
                    <Badge tone="danger">
                      ✕ {emailResult.error === "email_disabled" ? t("account.emailDisabled") : `${t("account.emailFailed")}: ${errorLabel(emailResult.error)}`}
                    </Badge>
                  )
                )}
              </div>
              {!emailResult && user.email && (
                <p className="metric-sub">{t("account.emailHint")}</p>
              )}
            </div>
          </GlassCard>
        </div>

        <GlassCard title={t("nav.settings")} subtitle={lang === "fa" ? "تم و زبان" : "Theme and language"}>
          <dl className="kv">
            <dt>{t("auth.displayName")}</dt><dd>{user.display_name}</dd>
            <dt>{t("auth.email")}</dt><dd>{user.email || "—"}</dd>
            <dt>Telegram</dt><dd>{user.telegram_linked ? `@${user.telegram_username || "linked"}` : "—"}</dd>
            <dt>{t("account.notifyEmail")}</dt><dd>{user.notify_email ? t("yes") : t("no")}</dd>
            <dt>{t("account.notifyTelegram")}</dt><dd>{user.notify_telegram ? t("yes") : t("no")}</dd>
          </dl>
          <div className="row" style={{ marginTop: 14 }}>
            <Link href="/themes" className="btn btn-primary">{t("nav.themes")}</Link>
            <Link href="/devices" className="btn">{t("nav.devices")}</Link>
          </div>
        </GlassCard>
      </div>
    </>
  );
}
