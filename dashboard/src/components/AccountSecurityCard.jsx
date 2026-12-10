import React, { useCallback, useEffect, useState } from "react";
import QRCode from "qrcode";
import { ApiError } from "../api/client";

export default function AccountSecurityCard({ client, t, onChanged }) {
  const [status, setStatus] = useState(null);
  const [statusLoaded, setStatusLoaded] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [setupData, setSetupData] = useState(null);
  const [qrUrl, setQrUrl] = useState("");
  const [enableCode, setEnableCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState(null);
  const [showDisable, setShowDisable] = useState(false);
  const [disablePw, setDisablePw] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [copiedKey, setCopiedKey] = useState(false);
  const [copiedCodes, setCopiedCodes] = useState(false);

  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [pwTotp, setPwTotp] = useState("");

  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  function apiErrorMessage(e) {
    if (e instanceof ApiError) {
      if (e.status === 429) return t("errRateLimit");
      if (e.status === 401) return t("errUnauthorized");
      if (typeof e.detail === "string" && e.detail) return e.detail;
    }
    return t("errGeneric");
  }

  function loadErrorMessage(e) {
    if (e instanceof ApiError && e.status === 401) return t("errUnauthorized");
    if (e instanceof ApiError && e.status === 429) return t("errRateLimit");
    return t("securityLoadError");
  }

  const loadStatus = useCallback(async () => {
    if (client.isDemo) {
      setStatusLoaded(true);
      return;
    }
    setLoadError("");
    setStatusLoaded(false);
    try {
      const s = await client.getTotpStatus();
      setStatus(s);
      setLoadError("");
    } catch (e) {
      setStatus(null);
      setLoadError(loadErrorMessage(e));
    } finally {
      setStatusLoaded(true);
    }
  }, [client, t]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  function showApiError(e) {
    setErr(apiErrorMessage(e));
  }

  async function handleStartSetup() {
    setErr("");
    setMsg("");
    setBusy(true);
    try {
      const res = await client.setupTotp();
      setSetupData(res);
      setEnableCode("");
      if (res.otpauth_uri) {
        const url = await QRCode.toDataURL(res.otpauth_uri, { width: 184, margin: 1 });
        setQrUrl(url);
      } else {
        setQrUrl("");
      }
    } catch (e) {
      showApiError(e);
    } finally {
      setBusy(false);
    }
  }

  async function handleEnable(e) {
    e.preventDefault();
    setErr("");
    setMsg("");
    setBusy(true);
    try {
      const res = await client.enableTotp(enableCode.trim());
      setRecoveryCodes(res.recovery_codes || []);
      setSetupData(null);
      setQrUrl("");
      setEnableCode("");
      await loadStatus();
      if (onChanged) onChanged();
    } catch (e2) {
      showApiError(e2);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisable(e) {
    e.preventDefault();
    setErr("");
    setMsg("");
    setBusy(true);
    try {
      await client.disableTotp(disablePw, disableCode.trim());
      setShowDisable(false);
      setDisablePw("");
      setDisableCode("");
      setRecoveryCodes(null);
      setMsg(t("totpDisabledMsg"));
      await loadStatus();
      if (onChanged) onChanged();
    } catch (e2) {
      showApiError(e2);
    } finally {
      setBusy(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    setErr("");
    setMsg("");
    if (newPw !== confirmPw) {
      setErr(t("errPasswordMismatch"));
      return;
    }
    setBusy(true);
    try {
      await client.changePassword(curPw, newPw, status?.enabled ? pwTotp.trim() : "");
      setCurPw("");
      setNewPw("");
      setConfirmPw("");
      setPwTotp("");
      setMsg(t("pwChangedMsg"));
      await loadStatus();
      if (onChanged) onChanged();
    } catch (e2) {
      showApiError(e2);
    } finally {
      setBusy(false);
    }
  }

  async function copyText(text, which) {
    try {
      await navigator.clipboard.writeText(text);
      if (which === "key") {
        setCopiedKey(true);
        setTimeout(() => setCopiedKey(false), 1800);
      } else {
        setCopiedCodes(true);
        setTimeout(() => setCopiedCodes(false), 1800);
      }
    } catch {
      /* clipboard optional */
    }
  }

  if (client.isDemo) {
    return (
      <div className="card" style={{ marginTop: 20 }}>
        <h2 style={{ marginBottom: 4 }}>{t("secHeading")}</h2>
        <p className="muted" style={{ marginBottom: 0 }}>{t("profileDemoNote")}</p>
      </div>
    );
  }

  if (!statusLoaded) {
    return (
      <div className="card muted" style={{ marginTop: 20 }}>
        {t("submitting")}
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="card" style={{ marginTop: 20 }}>
        <h2 style={{ marginBottom: 4 }}>{t("secHeading")}</h2>
        <div className="error-box" role="alert">{loadError}</div>
        <button type="button" className="btn btn-sm" onClick={loadStatus}>
          {t("refreshBtn")}
        </button>
      </div>
    );
  }

  if (!status || !status.has_account) {
    return (
      <div className="card" style={{ marginTop: 20 }}>
        <h2 style={{ marginBottom: 4 }}>{t("secHeading")}</h2>
        <p className="muted" style={{ marginBottom: 0 }}>{t("profileTokenNote")}</p>
      </div>
    );
  }

  return (
    <div className="card" style={{ marginTop: 20 }}>
      <h2 style={{ marginBottom: 4 }}>{t("secHeading")}</h2>
      <p className="muted" style={{ marginBottom: 14 }}>{t("secSubheading")}</p>

      {err ? <div className="error-box" role="alert">{err}</div> : null}
      {msg ? <div className="success-box" role="status">{msg}</div> : null}

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
        <div>
          <div className="form-label" style={{ marginBottom: 4 }}>{t("totpSectionTitle")}</div>
          <span className={`badge ${status.enabled ? "badge-green" : "badge-neutral"}`}>
            {status.enabled
              ? t("totpStatusEnabled", { n: status.recovery_codes_remaining ?? 0 })
              : t("totpStatusDisabled")}
          </span>
        </div>

        {!status.enabled && !setupData && !recoveryCodes ? (
          <button type="button" className="btn btn-primary btn-sm" onClick={handleStartSetup} disabled={busy}>
            {t("totpSetupBtn")}
          </button>
        ) : null}

        {status.enabled && !showDisable ? (
          <button type="button" className="btn btn-danger btn-sm" onClick={() => { setShowDisable(true); setErr(""); setMsg(""); }}>
            {t("totpDisableBtn")}
          </button>
        ) : null}
      </div>

      {setupData ? (
        <div className="card-muted" style={{ marginBottom: 16 }}>
          <p className="muted" style={{ marginTop: 0 }}>{t("totpScanHint")}</p>
          {qrUrl ? (
            <div style={{ margin: "10px 0" }}>
              <img
                src={qrUrl}
                alt="TOTP QR code"
                width="184"
                height="184"
                style={{ background: "#ffffff", padding: 8, borderRadius: 10, border: "1px solid var(--border)" }}
              />
            </div>
          ) : null}
          <div className="form-group">
            <div className="form-label">{t("totpManualKey")}</div>
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <code style={{ padding: "6px 10px", background: "var(--surface)", borderRadius: 6, border: "1px solid var(--border)", fontSize: "0.92rem", letterSpacing: "0.06em" }}>
                {setupData.secret}
              </code>
              <button type="button" className="btn btn-sm" onClick={() => copyText(setupData.secret, "key")}>
                {copiedKey ? t("totpCopied") : t("totpCopyKey")}
              </button>
            </div>
          </div>

          <form onSubmit={handleEnable}>
            <div className="form-group">
              <label className="form-label" htmlFor="totp-confirm-code">{t("totpConfirmLabel")}</label>
              <input
                id="totp-confirm-code"
                className="input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                value={enableCode}
                onChange={(e) => setEnableCode(e.target.value)}
                placeholder="123456"
                style={{ maxWidth: 220 }}
              />
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !enableCode.trim()}>
                {busy ? t("submitting") : t("totpEnableBtn")}
              </button>
              <button type="button" className="btn btn-sm" onClick={() => { setSetupData(null); setQrUrl(""); }}>
                {t("totpCancelBtn")}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {recoveryCodes && recoveryCodes.length > 0 ? (
        <div className="card-muted" style={{ marginBottom: 16 }}>
          <div className="form-label">{t("totpRecoveryTitle")}</div>
          <p className="muted" style={{ margin: "4px 0 10px", fontSize: "0.88rem" }}>{t("totpRecoveryDesc")}</p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(120px, 1fr))", gap: 8, marginBottom: 12 }}>
            {recoveryCodes.map((c) => (
              <code key={c} style={{ padding: "6px 8px", textAlign: "center", background: "var(--surface)", borderRadius: 6, border: "1px solid var(--border)" }}>
                {c}
              </code>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" className="btn btn-sm" onClick={() => copyText(recoveryCodes.join("\n"), "codes")}>
              {copiedCodes ? t("totpCopied") : t("totpCopyCodes")}
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setRecoveryCodes(null)}>
              {t("totpSavedCodesBtn")}
            </button>
          </div>
        </div>
      ) : null}

      {showDisable ? (
        <form onSubmit={handleDisable} className="card-muted" style={{ marginBottom: 16 }}>
          <div className="form-group">
            <label className="form-label" htmlFor="disable-pw">{t("pwCurrentLabel")}</label>
            <input
              id="disable-pw"
              className="input"
              type="password"
              required
              autoComplete="current-password"
              value={disablePw}
              onChange={(e) => setDisablePw(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="disable-code">{t("totpCodeLabel")}</label>
            <input
              id="disable-code"
              className="input"
              type="text"
              required
              autoComplete="one-time-code"
              value={disableCode}
              onChange={(e) => setDisableCode(e.target.value)}
              placeholder={t("totpCodePlaceholder")}
            />
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="submit" className="btn btn-danger btn-sm" disabled={busy}>
              {busy ? t("submitting") : t("totpDisableConfirmBtn")}
            </button>
            <button type="button" className="btn btn-sm" onClick={() => setShowDisable(false)}>
              {t("totpCancelBtn")}
            </button>
          </div>
        </form>
      ) : null}

      <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "16px 0" }} />

      <form onSubmit={handleChangePassword}>
        <h3 style={{ fontSize: "1rem", marginBottom: 10 }}>{t("pwChangeTitle")}</h3>
        <div className="form-group">
          <label className="form-label" htmlFor="cur-pw">{t("pwCurrentLabel")}</label>
          <input
            id="cur-pw"
            className="input"
            type="password"
            required
            autoComplete="current-password"
            value={curPw}
            onChange={(e) => setCurPw(e.target.value)}
          />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="chg-new-pw">{t("newPasswordLabel")}</label>
          <input
            id="chg-new-pw"
            className="input"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            value={newPw}
            onChange={(e) => setNewPw(e.target.value)}
          />
          <div className="muted" style={{ fontSize: "0.82rem", marginTop: 4 }}>{t("passwordHint")}</div>
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="chg-confirm-pw">{t("confirmPasswordLabel")}</label>
          <input
            id="chg-confirm-pw"
            className="input"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            value={confirmPw}
            onChange={(e) => setConfirmPw(e.target.value)}
          />
        </div>
        {status.enabled ? (
          <div className="form-group">
            <label className="form-label" htmlFor="chg-totp">{t("totpCodeLabel")}</label>
            <input
              id="chg-totp"
              className="input"
              type="text"
              required
              autoComplete="one-time-code"
              value={pwTotp}
              onChange={(e) => setPwTotp(e.target.value)}
              placeholder={t("totpCodePlaceholder")}
            />
          </div>
        ) : null}
        <button type="submit" className="btn btn-sm" disabled={busy}>
          {busy ? t("submitting") : t("pwChangeBtn")}
        </button>
      </form>
    </div>
  );
}
