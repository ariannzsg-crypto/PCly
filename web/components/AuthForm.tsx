"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Particles from "@/components/Background";
import { useAuth, useI18n } from "@/components/Providers";
import { errorDetail } from "@/lib/api";

type Tab = "login" | "register" | "bot";

export default function AuthForm({ initialTab = "login" }: { initialTab?: Tab }) {
  const { t, lang, setLang } = useI18n();
  const { auth, ready, login, register, botLogin } = useAuth();
  const router = useRouter();
  const [tab, setTab] = useState<Tab>(initialTab);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [botCode, setBotCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (ready && auth) router.replace("/dashboard");
  }, [ready, auth, router]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (tab === "login") await login(email.trim(), password);
      else if (tab === "register") await register(email.trim(), password, displayName.trim());
      else await botLogin(botCode.trim());
      router.replace("/dashboard");
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  };

  const title = tab === "register" ? t("auth.registerTitle") : tab === "bot" ? t("auth.botTab") : t("auth.loginTitle");
  const subtitle = tab === "register" ? t("auth.registerSubtitle") : tab === "bot" ? t("auth.botHint") : t("auth.loginSubtitle");

  return (
    <>
      <Particles />
      <div className="auth-shell">
        <div className="glass-strong auth-card">
          <div className="auth-brand">
            <div className="brand-mark" aria-hidden="true"><span>P</span></div>
            <div>
              <div className="brand-name">PCly</div>
              <div className="brand-tag">{t("tagline")}</div>
            </div>
          </div>
          <div className="auth-head">
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>

          <div className="tabs" role="tablist" style={{ marginTop: 14 }}>
            <button type="button" role="tab" aria-selected={tab === "login"} className={`tab ${tab === "login" ? "active" : ""}`} onClick={() => { setTab("login"); setError(null); }}>
              {t("auth.passwordTab")}
            </button>
            <button type="button" role="tab" aria-selected={tab === "register"} className={`tab ${tab === "register" ? "active" : ""}`} onClick={() => { setTab("register"); setError(null); }}>
              {t("auth.registerTab")}
            </button>
            <button type="button" role="tab" aria-selected={tab === "bot"} className={`tab ${tab === "bot" ? "active" : ""}`} onClick={() => { setTab("bot"); setError(null); }}>
              {t("auth.botTab")}
            </button>
          </div>

          <form className="auth-form" onSubmit={submit}>
            {tab === "bot" ? (
              <label className="field">
                <span className="field-label">{t("auth.botCode")}</span>
                <input className="input" value={botCode} onChange={(event) => setBotCode(event.target.value)} placeholder="ABCD-EFGH" autoComplete="one-time-code" required />
              </label>
            ) : (
              <>
                {tab === "register" && (
                  <label className="field">
                    <span className="field-label">{t("auth.displayName")}</span>
                    <input className="input" value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={120} autoComplete="name" />
                  </label>
                )}
                <label className="field">
                  <span className="field-label">{t("auth.email")}</span>
                  <input className="input" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" required />
                </label>
                <label className="field">
                  <span className="field-label">{t("auth.password")}</span>
                  <input className="input" type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={tab === "register" ? 8 : undefined} autoComplete={tab === "register" ? "new-password" : "current-password"} required />
                </label>
              </>
            )}

            {error && <div className="alert alert-danger" role="alert">{error}</div>}

            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? t("loading") : tab === "login" ? t("auth.login") : tab === "register" ? t("auth.register") : t("auth.loginWithBot")}
            </button>
          </form>

          <div className="auth-switch">
            {tab === "login" ? (
              <>{t("auth.noAccount")} <Link href="/register">{t("auth.register")}</Link></>
            ) : (
              <>{t("auth.haveAccount")} <Link href="/login">{t("auth.login")}</Link></>
            )}
            <div style={{ marginTop: 8 }}>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setLang(lang === "en" ? "fa" : "en")}>
                {lang === "en" ? "فارسی" : "English"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
