import DownloadCard from "./DownloadCard";
import React, { useState } from "react";
import { ApiError } from "../api/client";

export default function AuthScreen({ client, lang, setLang, t, onAuthenticated, onEnterDemo }) {
  const [mode, setMode] = useState("login");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showTokenBox, setShowTokenBox] = useState(false);
  const [rawToken, setRawToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res =
        mode === "register"
          ? await client.register(email.trim(), password, displayName.trim() || "Family")
          : await client.login(email.trim(), password);
      onAuthenticated({
        displayName: res.display_name || displayName.trim() || "Family",
        isNewAccount: mode === "register",
      });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) setError(t("errRateLimit"));
        else if (typeof err.detail === "string") setError(err.detail);
        else setError(t("errGeneric"));
      } else {
        setError(t("errGeneric"));
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleTokenSignIn(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await client.signInWithToken(rawToken, "Dev Family");
      const hasDevices = (res?.devices || []).length > 0;
      onAuthenticated({
        displayName: "Dev Family",
        isNewAccount: !hasDevices,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError(t("errInvalidToken"));
      } else {
        setError(t("errGeneric"));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <div className="card">
        <div className="page-header" style={{ marginBottom: 14 }}>
          <div className="brand">
            <img src="/aegis.svg" alt="" className="brand-logo" width="36" height="36" />
            <div>
              <div className="brand-title">{t("appName")}<span className="beta-pill">{t("betaBadge")}</span></div>
              <div className="brand-sub">{t("tagline")}</div>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setLang(lang === "en" ? "ar-EG" : "en")}
          >
            {lang === "en" ? t("switchToAr") : t("switchToEn")}
          </button>
        </div>

        <div className="pill-group" style={{ marginBottom: 16 }}>
          <button
            type="button"
            className={`pill-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            {t("tabSignIn")}
          </button>
          <button
            type="button"
            className={`pill-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => {
              setMode("register");
              setError("");
            }}
          >
            {t("tabRegister")}
          </button>
        </div>

        <h2>{mode === "register" ? t("authTitleRegister") : t("authTitleSignIn")}</h2>
        <p className="muted" style={{ marginBottom: 16 }}>{t("authSubtitle")}</p>

        {error ? <div className="error-box" role="alert">{error}</div> : null}

        <form onSubmit={handleSubmit}>
          {mode === "register" ? (
            <div className="form-group">
              <label className="form-label" htmlFor="displayName">{t("displayNameLabel")}</label>
              <input
                id="displayName"
                className="input"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder={t("displayNamePlaceholder")}
                maxLength={100}
              />
            </div>
          ) : null}

          <div className="form-group">
            <label className="form-label" htmlFor="email">{t("emailLabel")}</label>
            <input
              id="email"
              className="input"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t("emailPlaceholder")}
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="password">{t("passwordLabel")}</label>
            <input
              id="password"
              className="input"
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              autoComplete={mode === "register" ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {mode === "register" ? (
              <div className="muted" style={{ fontSize: "0.82rem", marginTop: 4 }}>{t("passwordHint")}</div>
            ) : null}
          </div>

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={busy}>
            {busy ? t("submitting") : mode === "register" ? t("submitRegister") : t("submitSignIn")}
          </button>
        </form>

        <p className="muted" style={{ fontSize: "0.82rem", marginTop: 10 }}>{t("authPrivacyNote")}</p>

        <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "16px 0" }} />

        <button type="button" className="btn" style={{ width: "100%", marginBottom: 10 }} onClick={onEnterDemo}>
          {t("tryDemoBtn")}
        </button>

        <button
          type="button"
          className="btn btn-sm"
          style={{ width: "100%" }}
          onClick={() => {
            setShowTokenBox((v) => !v);
            setError("");
          }}
        >
          {t("tokenToggleBtn")}
        </button>

        {showTokenBox ? (
          <form onSubmit={handleTokenSignIn} style={{ marginTop: 12 }}>
            <div className="form-group">
              <label className="form-label" htmlFor="jwtToken">{t("tokenLabel")}</label>
              <input
                id="jwtToken"
                className="input"
                type="password"
                required
                value={rawToken}
                onChange={(e) => setRawToken(e.target.value)}
                placeholder={t("tokenPlaceholder")}
              />
            </div>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !rawToken.trim()}>
              {busy ? t("submitting") : t("tokenSubmitBtn")}
            </button>
          </form>
        ) : null}
      </div>
      <DownloadCard t={t} />
    </div>
  );
}
