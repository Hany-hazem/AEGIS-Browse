import React, { useState } from "react";
import { ApiError } from "../api/client";

export const CONSENT_VERSION = "2026-12-v1";

export default function OnboardingFlow({ client, lang, setLang, t, onPaired, onCancel, kids = [] }) {
  // which child this browser is for: an existing one (another computer, a reinstall) or a new one
  const [childId, setChildId] = useState(kids.length ? kids[0].child_id : "new");
  const [childName, setChildName] = useState("");
  const [ageBand, setAgeBand] = useState("13-15");
  const [step, setStep] = useState(1);
  const [consented, setConsented] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handlePair(e) {
    e.preventDefault();
    setError("");
    if (!consented) {
      setError(t("errConsentRequired"));
      setStep(2);
      return;
    }
    setBusy(true);
    try {
      const child = childId === "new" ? { child_name: childName.trim() || undefined, age_band: ageBand } : { child_id: childId };
      const res = await client.pairConfirm(code, CONSENT_VERSION, child);
      // Save initial chosen language to device settings as soon as paired
      try {
        const current = await client.getSettings(res.device_id);
        if (current && current.language !== lang) {
          await client.putSettings(res.device_id, { ...current, language: lang });
        }
      } catch {
        // non-fatal if settings sync fails right after pairing
      }
      onPaired(res.device_id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setError(t("errRateLimit"));
      else setError(t("errPairCode"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="onboarding-wrap">
      <div className="card">
        <div className="muted" style={{ marginBottom: 10, fontSize: "0.85rem" }}>
          {step} / 3
        </div>

        {step === 1 ? (
          <div>
            <h2>{t("stepLangTitle")}</h2>
            <p className="muted" style={{ marginBottom: 16 }}>{t("stepLangDesc")}</p>
            <div style={{ display: "flex", gap: 10, marginBottom: 20, flexWrap: "wrap" }}>
              <button
                type="button"
                className={`pill-btn ${lang === "en" ? "active" : ""}`}
                onClick={() => setLang("en")}
              >
                English
              </button>
              <button
                type="button"
                className={`pill-btn ${lang === "ar-EG" ? "active" : ""}`}
                onClick={() => setLang("ar-EG")}
              >
                عربي مصري (RTL)
              </button>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              {onCancel ? (
                <button type="button" className="btn" onClick={onCancel}>{t("backBtn")}</button>
              ) : <span />}
              <button type="button" className="btn btn-primary" onClick={() => setStep(2)}>
                {t("continueBtn")}
              </button>
            </div>
          </div>
        ) : null}

        {step === 2 ? (
          <div>
            <h2>{t("stepConsentTitle")}</h2>
            <p>{t("stepConsentIntro")}</p>
            <ul className="consent-list">
              <li>{t("consentBullet1")}</li>
              <li>{t("consentBullet2")}</li>
              <li>{t("consentBullet3")}</li>
            </ul>
            <label className="checkbox-row" style={{ marginBottom: 18 }}>
              <input
                type="checkbox"
                checked={consented}
                onChange={(e) => setConsented(e.target.checked)}
              />
              <span>{t("consentCheckbox")}</span>
            </label>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              <button type="button" className="btn" onClick={() => setStep(1)}>
                {t("backBtn")}
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={!consented}
                onClick={() => setStep(3)}
              >
                {t("continueBtn")}
              </button>
            </div>
          </div>
        ) : null}

        {step === 3 ? (
          <form onSubmit={handlePair}>
            <h2>{t("stepPairTitle")}</h2>
            <p className="muted" style={{ marginBottom: 14 }}>{t("stepPairDesc")}</p>
            {error ? <div className="error-box" role="alert">{error}</div> : null}
            <div className="form-group">
              <label className="form-label" htmlFor="pairCode">{t("pairCodeLabel")}</label>
              <input
                id="pairCode"
                className="input"
                type="text"
                required
                minLength={8}
                maxLength={8}
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder={t("pairCodePlaceholder")}
                style={{ letterSpacing: "3px", fontFamily: "ui-monospace, monospace", fontSize: "1.1rem" }}
              />
            </div>
            <fieldset className="form-group child-pick">
              <legend className="form-label">{t("pairChildLabel")}</legend>
              {kids.map((k) => (
                <label key={k.child_id} className="child-option">
                  <input type="radio" name="child" checked={childId === k.child_id} onChange={() => setChildId(k.child_id)} />
                  <span>
                    {k.name} <span className="muted">({k.age_band}) · {t("pairChildAnother")}</span>
                  </span>
                </label>
              ))}
              <label className="child-option">
                <input type="radio" name="child" checked={childId === "new"} onChange={() => setChildId("new")} />
                <span>{t("pairChildNew")}</span>
              </label>
              {childId === "new" ? (
                <div className="child-new">
                  <input
                    className="input"
                    type="text"
                    maxLength={40}
                    value={childName}
                    onChange={(e) => setChildName(e.target.value)}
                    placeholder={t("pairChildNamePlaceholder")}
                    aria-label={t("pairChildNamePlaceholder")}
                  />
                  <select className="select" value={ageBand} onChange={(e) => setAgeBand(e.target.value)} aria-label={t("ageBandLabel")}>
                    <option value="8-12">8–12</option>
                    <option value="13-15">13–15</option>
                    <option value="16-17">16–17</option>
                  </select>
                </div>
              ) : null}
            </fieldset>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <button type="button" className="btn" onClick={() => setStep(2)}>
                {t("backBtn")}
              </button>
              <button type="submit" className="btn btn-primary" disabled={busy || code.trim().length !== 8}>
                {busy ? t("pairingBusy") : t("pairConfirmBtn")}
              </button>
            </div>
          </form>
        ) : null}
      </div>
    </div>
  );
}
