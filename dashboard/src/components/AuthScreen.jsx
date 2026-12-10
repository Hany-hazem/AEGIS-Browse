import DownloadCard from "./DownloadCard";
import React, { useEffect, useState } from "react";
import { ApiError } from "../api/client";

export default function AuthScreen({ client, lang, setLang, t, onAuthenticated, onEnterDemo }) {
  const [mode, setMode] = useState("login"); // login | register | totp | forgot | reset
  const [forgotMethod, setForgotMethod] = useState("totp"); // totp | email
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challengeToken, setChallengeToken] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showTokenBox, setShowTokenBox] = useState(false);
  const [rawToken, setRawToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const tok = params.get("reset_token");
    if (tok) {
      setResetToken(tok);
      setMode("reset");
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);

  function mapErr(err) {
    if (err instanceof ApiError) {
      if (err.status === 429) return t("errRateLimit");
      if (typeof err.detail === "string") return err.detail;
    }
    return t("errGeneric");
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      if (mode === "register") {
        const res = await client.register(email.trim(), password, displayName.trim() || "Family");
        onAuthenticated({
          displayName: res.display_name || displayName.trim() || "Family",
          isNewAccount: true,
        });
        return;
      }
      const res = await client.login(email.trim(), password);
      if (res.totp_required && res.challenge_token) {
        setChallengeToken(res.challenge_token);
        setTotpCode("");
        setMode("totp");
        return;
      }
      onAuthenticated({
        displayName: res.display_name || "Family",
        isNewAccount: false,
      });
    } catch (err) {
      setError(mapErr(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleTotpSubmit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await client.verifyLoginTotp(challengeToken, totpCode.trim());
      onAuthenticated({
        displayName: res.display_name || "Family",
        isNewAccount: false,
      });
    } catch (err) {
      setError(mapErr(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleForgotSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    if (forgotMethod === "totp") {
      if (newPassword !== confirmPassword) {
        setError(t("errPasswordMismatch"));
        return;
      }
      setBusy(true);
      try {
        await client.resetPasswordWithTotp(email.trim(), totpCode.trim(), newPassword);
        setPassword("");
        setTotpCode("");
        setNewPassword("");
        setConfirmPassword("");
        setNotice(t("resetSuccessMsg"));
        setMode("login");
      } catch (err) {
        setError(mapErr(err));
      } finally {
        setBusy(false);
      }
      return;
    }

    setBusy(true);
    try {
      const res = await client.forgotPassword(email.trim());
      setNotice(res.email_configured ? t("forgotSentMsg") : `${t("forgotSentMsg")} ${t("forgotNoEmailNote")}`);
    } catch (err) {
      setError(mapErr(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleResetSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    if (newPassword !== confirmPassword) {
      setError(t("errPasswordMismatch"));
      return;
    }
    setBusy(true);
    try {
      await client.resetPassword(resetToken.trim(), newPassword);
      setResetToken("");
      setNewPassword("");
      setConfirmPassword("");
      setPassword("");
      setNotice(t("resetSuccessMsg"));
      setMode("login");
    } catch (err) {
      setError(mapErr(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleTokenSignIn(e) {
    e.preventDefault();
    setError("");
    setNotice("");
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

        {(mode === "login" || mode === "register") ? (
          <div className="pill-group" style={{ marginBottom: 16 }}>
            <button
              type="button"
              className={`pill-btn ${mode === "login" ? "active" : ""}`}
              onClick={() => {
                setMode("login");
                setError("");
                setNotice("");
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
                setNotice("");
              }}
            >
              {t("tabRegister")}
            </button>
          </div>
        ) : null}

        {mode === "totp" ? (
          <>
            <h2>{t("totpTitle")}</h2>
            <p className="muted" style={{ marginBottom: 16 }}>{t("totpSubtitle")}</p>
            {error ? <div className="error-box" role="alert">{error}</div> : null}
            <form onSubmit={handleTotpSubmit}>
              <div className="form-group">
                <label className="form-label" htmlFor="totp-code">{t("totpCodeLabel")}</label>
                <input
                  id="totp-code"
                  className="input"
                  type="text"
                  autoComplete="one-time-code"
                  required
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder={t("totpCodePlaceholder")}
                />
              </div>
              <button type="submit" className="btn btn-primary" style={{ width: "100%", marginBottom: 8 }} disabled={busy}>
                {busy ? t("submitting") : t("totpVerifyBtn")}
              </button>
              <button
                type="button"
                className="btn btn-sm"
                style={{ width: "100%" }}
                onClick={() => { setMode("login"); setChallengeToken(""); setTotpCode(""); setError(""); }}
              >
                {t("backToSignIn")}
              </button>
            </form>
          </>
        ) : mode === "forgot" ? (
          <>
            <h2>{t("forgotTitle")}</h2>
            <p className="muted" style={{ marginBottom: 14 }}>{t("forgotSubtitle")}</p>
            <div className="pill-group" style={{ marginBottom: 14 }}>
              <button
                type="button"
                className={`pill-btn ${forgotMethod === "email" ? "active" : ""}`}
                onClick={() => { setForgotMethod("email"); setError(""); setNotice(""); }}
              >
                {t("forgotMethodEmail")}
              </button>
              <button
                type="button"
                className={`pill-btn ${forgotMethod === "totp" ? "active" : ""}`}
                onClick={() => { setForgotMethod("totp"); setError(""); setNotice(""); }}
              >
                {t("forgotMethodTotp")}
              </button>
            </div>
            {error ? <div className="error-box" role="alert">{error}</div> : null}
            {notice ? <div className="success-box" role="status">{notice}</div> : null}
            <form onSubmit={handleForgotSubmit}>
              <div className="form-group">
                <label className="form-label" htmlFor="forgot-email">{t("emailLabel")}</label>
                <input
                  id="forgot-email"
                  className="input"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={t("emailPlaceholder")}
                />
              </div>
              {forgotMethod === "totp" ? (
                <>
                  <div className="form-group">
                    <label className="form-label" htmlFor="forgot-totp">{t("totpCodeLabel")}</label>
                    <input
                      id="forgot-totp"
                      className="input"
                      type="text"
                      required
                      autoComplete="one-time-code"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      placeholder={t("totpCodePlaceholder")}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="forgot-newpw">{t("newPasswordLabel")}</label>
                    <input
                      id="forgot-newpw"
                      className="input"
                      type="password"
                      required
                      minLength={8}
                      autoComplete="new-password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                    />
                    <div className="muted" style={{ fontSize: "0.82rem", marginTop: 4 }}>{t("passwordHint")}</div>
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="forgot-confirmpw">{t("confirmPasswordLabel")}</label>
                    <input
                      id="forgot-confirmpw"
                      className="input"
                      type="password"
                      required
                      minLength={8}
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                    />
                  </div>
                </>
              ) : null}
              <button type="submit" className="btn btn-primary" style={{ width: "100%", marginBottom: 8 }} disabled={busy}>
                {busy ? t("submitting") : forgotMethod === "totp" ? t("resetSubmitBtn") : t("forgotSendBtn")}
              </button>
            </form>
            {forgotMethod === "email" ? (
              <button
                type="button"
                className="btn btn-sm"
                style={{ width: "100%", marginBottom: 8 }}
                onClick={() => { setMode("reset"); setError(""); setNotice(""); }}
              >
                {t("haveResetTokenBtn")}
              </button>
            ) : null}
            <button
              type="button"
              className="btn btn-sm"
              style={{ width: "100%" }}
              onClick={() => { setMode("login"); setError(""); setNotice(""); }}
            >
              {t("backToSignIn")}
            </button>
          </>
        ) : mode === "reset" ? (
          <>
            <h2>{t("resetTitle")}</h2>
            <p className="muted" style={{ marginBottom: 16 }}>{t("resetSubtitle")}</p>
            {error ? <div className="error-box" role="alert">{error}</div> : null}
            {notice ? <div className="success-box" role="status">{notice}</div> : null}
            <form onSubmit={handleResetSubmit}>
              <div className="form-group">
                <label className="form-label" htmlFor="reset-token">{t("resetTokenLabel")}</label>
                <input
                  id="reset-token"
                  className="input"
                  type="text"
                  required
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="reset-newpw">{t("newPasswordLabel")}</label>
                <input
                  id="reset-newpw"
                  className="input"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
                <div className="muted" style={{ fontSize: "0.82rem", marginTop: 4 }}>{t("passwordHint")}</div>
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="reset-confirmpw">{t("confirmPasswordLabel")}</label>
                <input
                  id="reset-confirmpw"
                  className="input"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>
              <button type="submit" className="btn btn-primary" style={{ width: "100%", marginBottom: 8 }} disabled={busy}>
                {busy ? t("submitting") : t("resetSubmitBtn")}
              </button>
              <button
                type="button"
                className="btn btn-sm"
                style={{ width: "100%" }}
                onClick={() => { setMode("login"); setError(""); setNotice(""); }}
              >
                {t("backToSignIn")}
              </button>
            </form>
          </>
        ) : (
          <>
            <h2>{mode === "register" ? t("authTitleRegister") : t("authTitleSignIn")}</h2>
            <p className="muted" style={{ marginBottom: 16 }}>{t("authSubtitle")}</p>

            {error ? <div className="error-box" role="alert">{error}</div> : null}
            {notice ? <div className="success-box" role="status">{notice}</div> : null}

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

            {mode === "login" ? (
              <div style={{ marginTop: 10, textAlign: "end" }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => { setMode("forgot"); setError(""); setNotice(""); }}
                >
                  {t("forgotLink")}
                </button>
              </div>
            ) : null}

            <p className="muted" style={{ fontSize: "0.82rem", marginTop: 10 }}>{t("authPrivacyNote")}</p>
          </>
        )}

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
