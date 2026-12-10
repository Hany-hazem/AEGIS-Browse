import React, { useCallback, useEffect, useState } from "react";
import categoriesDoc from "../mock/categories.json";
import AccountSecurityCard from "./AccountSecurityCard";

const AGE_BANDS = ["8-12", "13-15", "16-17"];
const DIGEST_PERIODS = ["day", "week", "month", "year"];
const BLOCKABLE_CATEGORIES = (categoriesDoc.categories || []).filter((c) => c !== "none");

export default function SettingsView({ client, deviceId, t, onLanguageChanged }) {
  const [form, setForm] = useState(null);
  const [domainInput, setDomainInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [savedMsg, setSavedMsg] = useState("");

  const load = useCallback(async () => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    try {
      const res = await client.getSettings(deviceId);
      setForm(res);
    } catch {
      setError(t("errGeneric"));
    } finally {
      setLoading(false);
    }
  }, [client, deviceId, t]);

  useEffect(() => {
    load();
  }, [load]);

  function togglePeriod(p) {
    setForm((prev) => {
      const has = prev.digest_periods.includes(p);
      const next = has ? prev.digest_periods.filter((x) => x !== p) : [...prev.digest_periods, p];
      return { ...prev, digest_periods: next.length ? next : prev.digest_periods };
    });
  }

  function toggleCategory(cat) {
    setForm((prev) => {
      const has = prev.extra_blocked_categories.includes(cat);
      return {
        ...prev,
        extra_blocked_categories: has
          ? prev.extra_blocked_categories.filter((c) => c !== cat)
          : [...prev.extra_blocked_categories, cat],
      };
    });
  }

  function addDomain() {
    const clean = domainInput.trim().toLowerCase().replace(/^https?:\/\//, "").split("/")[0];
    if (!clean || !form) return;
    if (form.allowlist_domains.includes(clean) || form.allowlist_domains.length >= 200) {
      setDomainInput("");
      return;
    }
    setForm((prev) => ({ ...prev, allowlist_domains: [...prev.allowlist_domains, clean] }));
    setDomainInput("");
  }

  function removeDomain(dom) {
    setForm((prev) => ({
      ...prev,
      allowlist_domains: prev.allowlist_domains.filter((d) => d !== dom),
    }));
  }

  async function handleSave(e) {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setError("");
    setSavedMsg("");
    try {
      const res = await client.putSettings(deviceId, form);
      if (onLanguageChanged) onLanguageChanged(form.language);
      const changed = res?.changed || [];
      setSavedMsg(
        changed.length
          ? t("settingsSavedMsg", { changed: changed.join(", ") })
          : t("settingsNoChanges")
      );
    } catch {
      setError(t("errGeneric"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{t("settingsHeading")}</h1>
          <p className="muted">{t("settingsSubheading")}</p>
        </div>
      </div>

      {error ? <div className="error-box" role="alert">{error}</div> : null}
      {savedMsg ? <div className="success-box" role="status">{savedMsg}</div> : null}
      {loading || !form ? <div className="card muted">{t("submitting")}</div> : null}

      {!loading && form ? (
        <form onSubmit={handleSave}>
          <div className="card">
            <div className="form-group">
              <div className="form-label">{t("ageBandLabel")}</div>
              <div className="pill-group">
                {AGE_BANDS.map((band) => (
                  <label key={band} className="radio-row" style={{ marginBottom: 0 }}>
                    <input
                      type="radio"
                      name="age_band"
                      value={band}
                      checked={form.age_band === band}
                      onChange={() => setForm({ ...form, age_band: band })}
                    />
                    <span>{t(`ageBand_${band.replace("-", "_")}`)}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="form-group">
              <div className="form-label">{t("settingsLangLabel")}</div>
              <div className="pill-group">
                <button
                  type="button"
                  className={`pill-btn ${form.language === "en" ? "active" : ""}`}
                  onClick={() => setForm({ ...form, language: "en" })}
                >
                  English
                </button>
                <button
                  type="button"
                  className={`pill-btn ${form.language === "ar-EG" ? "active" : ""}`}
                  onClick={() => setForm({ ...form, language: "ar-EG" })}
                >
                  عربي مصري
                </button>
              </div>
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <div className="form-label">{t("digestPeriodsLabel")}</div>
              <div className="pill-group">
                {DIGEST_PERIODS.map((p) => (
                  <label key={p} className="checkbox-row">
                    <input
                      type="checkbox"
                      checked={form.digest_periods.includes(p)}
                      onChange={() => togglePeriod(p)}
                    />
                    <span>{t(`periodOpt_${p}`)}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>

          <div className="card">
            <div className="form-group">
              <div className="form-label">{t("valuesStrictnessLabel")}</div>
              <p className="muted" style={{ margin: "0 0 8px", fontSize: "0.88rem" }}>
                {t("valuesStrictnessHint")}
              </p>
              <label className="radio-row">
                <input
                  type="radio"
                  name="values_strictness"
                  checked={form.values_strictness === "default"}
                  onChange={() => setForm({ ...form, values_strictness: "default" })}
                />
                <span>{t("strictness_default")}</span>
              </label>
              <label className="radio-row">
                <input
                  type="radio"
                  name="values_strictness"
                  checked={form.values_strictness === "stricter"}
                  onChange={() => setForm({ ...form, values_strictness: "stricter" })}
                />
                <span>{t("strictness_stricter")}</span>
              </label>
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <div className="form-label">{t("agentDataLevelLabel")}</div>
              <p className="muted" style={{ margin: "0 0 8px", fontSize: "0.88rem" }}>
                {t("agentDataLevelHint")}
              </p>
              <label className="radio-row">
                <input
                  type="radio"
                  name="agent_data_level"
                  checked={form.agent_data_level === "standard"}
                  onChange={() => setForm({ ...form, agent_data_level: "standard" })}
                />
                <span>{t("dataLevel_standard")}</span>
              </label>
              <label className="radio-row">
                <input
                  type="radio"
                  name="agent_data_level"
                  checked={form.agent_data_level === "minimal"}
                  onChange={() => setForm({ ...form, agent_data_level: "minimal" })}
                />
                <span>{t("dataLevel_minimal")}</span>
              </label>
            </div>
          </div>

          <div className="card">
            <div className="form-group">
              <div className="form-label">{t("allowlistLabel")}</div>
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  type="text"
                  className="input"
                  value={domainInput}
                  onChange={(e) => setDomainInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addDomain();
                    }
                  }}
                  placeholder={t("allowlistPlaceholder")}
                />
                <button type="button" className="btn" onClick={addDomain}>
                  {t("addDomainBtn")}
                </button>
              </div>
              <div className="chip-list">
                {form.allowlist_domains.map((dom) => (
                  <span key={dom} className="chip">
                    <span>{dom}</span>
                    <button
                      type="button"
                      aria-label={`${t("removeBtn")} ${dom}`}
                      onClick={() => removeDomain(dom)}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <div className="form-label">{t("extraBlockedLabel")}</div>
              <div className="checkbox-grid">
                {BLOCKABLE_CATEGORIES.map((cat) => (
                  <label key={cat} className="checkbox-row">
                    <input
                      type="checkbox"
                      checked={form.extra_blocked_categories.includes(cat)}
                      onChange={() => toggleCategory(cat)}
                    />
                    <span>{t(`cat_${cat}`)}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>

          <div className="card">
            <label className="checkbox-row" style={{ border: "none", padding: 0 }}>
              <input
                type="checkbox"
                checked={form.manual_unlock}
                onChange={(e) => setForm({ ...form, manual_unlock: e.target.checked })}
              />
              <span style={{ fontWeight: 700 }}>{t("manualUnlockLabel")}</span>
            </label>
            <p className="muted" style={{ margin: "6px 0 0", fontSize: "0.88rem" }}>
              {t("manualUnlockWarning")}
            </p>
          </div>

          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? t("savingSettings") : t("saveSettingsBtn")}
          </button>
        </form>
      ) : null}

      <AccountSecurityCard client={client} t={t} />
    </div>
  );
}
