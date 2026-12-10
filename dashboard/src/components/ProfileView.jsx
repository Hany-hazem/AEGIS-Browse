import React, { useCallback, useEffect, useState } from "react";
import { ApiError } from "../api/client";
import AccountSecurityCard from "./AccountSecurityCard";

function formatDate(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString();
  } catch {
    return iso;
  }
}

export default function ProfileView({ client, t, displayName, onDisplayNameChanged, onBackToPairing }) {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [nameInput, setNameInput] = useState(displayName || "");
  const [emailInput, setEmailInput] = useState("");
  const [emailPw, setEmailPw] = useState("");
  const [savingName, setSavingName] = useState(false);
  const [savingEmail, setSavingEmail] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  function loadErrorMessage(e) {
    if (e instanceof ApiError && e.status === 401) return t("errUnauthorized");
    if (e instanceof ApiError && e.status === 429) return t("errRateLimit");
    return t("profileLoadError");
  }

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      const res = await client.getProfile();
      setProfile(res);
      setLoadError("");
      if (res?.display_name !== undefined) setNameInput(res.display_name);
      if (res?.email !== undefined && res.email !== null) setEmailInput(res.email);
    } catch (e) {
      setProfile(null);
      setLoadError(loadErrorMessage(e));
    } finally {
      setLoading(false);
    }
  }, [client, t]);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  function showApiError(e) {
    if (e instanceof ApiError) {
      if (e.status === 429) setErr(t("errRateLimit"));
      else if (e.status === 401) setErr(t("errUnauthorized"));
      else if (typeof e.detail === "string" && e.detail) setErr(e.detail);
      else setErr(t("errGeneric"));
    } else {
      setErr(t("errGeneric"));
    }
  }

  async function handleSaveName(e) {
    e.preventDefault();
    const clean = nameInput.trim();
    if (!clean) return;
    setErr("");
    setMsg("");
    setSavingName(true);
    try {
      const res = await client.updateProfile({ display_name: clean });
      setProfile(res);
      setNameInput(res?.display_name ?? clean);
      if (onDisplayNameChanged) onDisplayNameChanged(res?.display_name ?? clean);
      setMsg(t("profileNameSavedMsg"));
    } catch (e2) {
      showApiError(e2);
    } finally {
      setSavingName(false);
    }
  }

  async function handleSaveEmail(e) {
    e.preventDefault();
    const cleanEmail = emailInput.trim().toLowerCase();
    if (!cleanEmail) return;
    setErr("");
    setMsg("");
    setSavingEmail(true);
    try {
      const res = await client.updateProfile({ email: cleanEmail, current_password: emailPw });
      setProfile(res);
      setEmailInput(res?.email ?? cleanEmail);
      setEmailPw("");
      setMsg(t("profileEmailSavedMsg"));
    } catch (e2) {
      showApiError(e2);
    } finally {
      setSavingEmail(false);
    }
  }

  const emailDirty = Boolean(
    profile?.has_account &&
    emailInput.trim().toLowerCase() !== (profile.email || "").toLowerCase()
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{t("profileHeading")}</h1>
          <p className="muted">{t("profileSubheading")}</p>
        </div>
        {onBackToPairing ? (
          <button type="button" className="btn btn-sm" onClick={onBackToPairing}>
            {t("profileBackToPairing")}
          </button>
        ) : null}
      </div>

      {err ? <div className="error-box" role="alert">{err}</div> : null}
      {msg ? <div className="success-box" role="status">{msg}</div> : null}

      <div className="card">
        <h2 style={{ marginBottom: 10 }}>{t("profileDetailsTitle")}</h2>

        {loading && !profile ? (
          <p className="muted">{t("submitting")}</p>
        ) : profile ? (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 16 }}>
            {profile.email ? (
              <span className="status-badge badge-neutral">{profile.email}</span>
            ) : null}
            {profile.created_at ? (
              <span className="status-badge badge-neutral">
                {t("profileMemberSince")}: {formatDate(profile.created_at)}
              </span>
            ) : null}
            <span className="status-badge badge-neutral">
              {t("profilePasswordChanged")}: {profile.password_changed_at ? formatDate(profile.password_changed_at) : t("profileNeverChanged")}
            </span>
            {profile.has_account ? (
              <span className={`badge ${profile.totp_enabled ? "badge-green" : "badge-neutral"}`}>
                {profile.totp_enabled
                  ? t("totpStatusEnabled", { n: profile.recovery_codes_remaining ?? 0 })
                  : t("totpStatusDisabled")}
              </span>
            ) : null}
          </div>
        ) : null}

        {!loading && loadError && !profile ? (
          <div style={{ marginBottom: 16 }}>
            <div className="error-box" role="alert">{loadError}</div>
            <button type="button" className="btn btn-sm" onClick={loadProfile}>
              {t("refreshBtn")}
            </button>
          </div>
        ) : null}

        <form onSubmit={handleSaveName}>
          <div className="form-group">
            <label className="form-label" htmlFor="profile-display-name">{t("displayNameLabel")}</label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <input
                id="profile-display-name"
                className="input"
                type="text"
                required
                maxLength={100}
                value={nameInput}
                onChange={(e) => setNameInput(e.target.value)}
                placeholder={t("displayNamePlaceholder")}
                style={{ flex: "1 1 240px", maxWidth: 380 }}
              />
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={savingName || !nameInput.trim()}
              >
                {savingName ? t("submitting") : t("profileSaveNameBtn")}
              </button>
            </div>
          </div>
        </form>

        {!client.isDemo && profile?.has_account ? (
          <>
            <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "16px 0" }} />
            <form onSubmit={handleSaveEmail}>
              <div className="form-group">
                <label className="form-label" htmlFor="profile-email">{t("profileEmailTitle")}</label>
                <input
                  id="profile-email"
                  className="input"
                  type="email"
                  required
                  maxLength={254}
                  autoComplete="email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  placeholder={t("emailPlaceholder")}
                  style={{ maxWidth: 380 }}
                />
              </div>

              {emailDirty ? (
                <>
                  <div className="form-group">
                    <label className="form-label" htmlFor="profile-email-pw">{t("pwCurrentLabel")}</label>
                    <input
                      id="profile-email-pw"
                      className="input"
                      type="password"
                      required
                      autoComplete="current-password"
                      value={emailPw}
                      onChange={(e) => setEmailPw(e.target.value)}
                      style={{ maxWidth: 380 }}
                    />
                    <div className="muted" style={{ fontSize: "0.82rem", marginTop: 4 }}>
                      {t("profileEmailPwHint")}
                    </div>
                  </div>
                  <button
                    type="submit"
                    className="btn btn-sm"
                    disabled={savingEmail || !emailPw}
                  >
                    {savingEmail ? t("submitting") : t("profileSaveEmailBtn")}
                  </button>
                </>
              ) : null}
            </form>
          </>
        ) : null}
      </div>

      <AccountSecurityCard client={client} t={t} onChanged={loadProfile} />
    </div>
  );
}
