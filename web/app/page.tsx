"use client";

import Link from "next/link";
import Particles from "@/components/Background";
import { useAuth, useI18n } from "@/components/Providers";

export default function LandingPage() {
  const { t, lang, setLang } = useI18n();
  const { auth, ready } = useAuth();

  return (
    <>
      <Particles />
      <div className="landing">
        <header className="landing-top">
          <div className="brand" style={{ border: "none", padding: 0 }}>
            <div className="brand-mark" aria-hidden="true"><span>P</span></div>
            <div>
              <div className="brand-name">PCly</div>
              <div className="brand-tag">{t("tagline")}</div>
            </div>
          </div>
          <div className="row">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setLang(lang === "en" ? "fa" : "en")}>
              {lang === "en" ? "فارسی" : "English"}
            </button>
            <Link href={ready && auth ? "/dashboard" : "/login"} className="btn btn-primary">
              {t("landing.getStarted")}
            </Link>
          </div>
        </header>

        <section className="glass landing-hero page-enter">
          <span className="landing-kicker">{t("landing.kicker")}</span>
          <h1>{t("landing.title")}</h1>
          <p>{t("landing.text")}</p>
          <div className="row">
            <Link href={ready && auth ? "/dashboard" : "/login"} className="btn btn-primary">
              {ready && auth ? t("nav.dashboard") : t("auth.login")}
            </Link>
            <Link href="/login?tab=register" className="btn">{t("auth.register")}</Link>
          </div>
        </section>

        <section className="feature-grid stagger">
          {[1, 2, 3].map((index) => (
            <article className="glass card hover-lift" key={index}>
              <h3>{t(`landing.f${index}Title`)}</h3>
              <p>{t(`landing.f${index}Text`)}</p>
            </article>
          ))}
        </section>
      </div>
    </>
  );
}
