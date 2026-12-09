import React, { useCallback, useEffect, useState } from "react";
import { digestText } from "../i18n/serverText";
import { formatTs } from "../i18n/useI18n";
import { ApiError } from "../api/client";

const PERIODS = ["day", "week", "month", "year"];

function statusClass(status) {
  if (status === "red") return "red";
  if (status === "yellow") return "yellow";
  return "green";
}

function statusLabelKey(status) {
  if (status === "red") return "statusRed";
  if (status === "yellow") return "statusYellow";
  return "statusGreen";
}

export default function DigestView({ client, deviceId, t, lang, onOpenAlerts }) {
  const [period, setPeriod] = useState("week");
  const [date, setDate] = useState("");
  const [digest, setDigest] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [loading, setLoading] = useState(true);
  const [regenerating, setRegenerating] = useState(false);
  const [error, setError] = useState("");
  const [showDetails, setShowDetails] = useState(false);

  const load = useCallback(async () => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    setNotFound(false);
    try {
      const res = await client.getDigest(deviceId, period, date);
      setDigest(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setDigest(null);
        setNotFound(true);
      } else {
        setError(t("errGeneric"));
      }
    } finally {
      setLoading(false);
    }
  }, [client, deviceId, period, date, t]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleRegenerate() {
    setRegenerating(true);
    setError("");
    try {
      const res = await client.regenerateDigest(deviceId, period, date);
      setDigest(res);
      setNotFound(false);
    } catch {
      setError(t("errGeneric"));
    } finally {
      setRegenerating(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{t("digestHeading")}</h1>
          <p className="muted">{t("digestSubheading")}</p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <div className="pill-group">
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                className={`pill-btn ${period === p ? "active" : ""}`}
                onClick={() => setPeriod(p)}
              >
                {t(`period${p[0].toUpperCase()}${p.slice(1)}`)}
              </button>
            ))}
          </div>
          <input
            type="date"
            aria-label={t("dateLabel")}
            className="input input-inline"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
          <button type="button" className="btn btn-sm" onClick={handleRegenerate} disabled={regenerating}>
            {regenerating ? t("digestRegenerating") : t("digestRegenerate")}
          </button>
        </div>
      </div>

      {error ? <div className="error-box" role="alert">{error}</div> : null}

      {loading ? <div className="card muted">{t("submitting")}</div> : null}

      {!loading && notFound ? (
        <div className="card">
          <p>{t("digestNotReady")}</p>
          <button type="button" className="btn btn-primary" onClick={handleRegenerate} disabled={regenerating}>
            {regenerating ? t("digestRegenerating") : t("digestRegenerate")}
          </button>
        </div>
      ) : null}

      {!loading && digest ? (
        <>
          {digest.handoff_to_escalation ? (
            <div className="alert-banner" role="status">
              <span>{t("digestHandoffBanner")}</span>
              <button type="button" className="btn btn-danger btn-sm" onClick={onOpenAlerts}>
                {t("digestViewAlerts")}
              </button>
            </div>
          ) : null}

          <div className="card">
            <div className="page-header" style={{ marginBottom: 12 }}>
              <div>
                <h2>{t("digestSummaryTitle")}</h2>
                <div className="code-tag">
                  {formatTs(digest.period?.from, { dateStyle: "medium" })} → {formatTs(digest.period?.to, { dateStyle: "medium" })}
                </div>
              </div>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {digestText(digest, lang).sentences.map((s, idx) => (
                <p key={idx} dir="auto" style={{ margin: 0, fontSize: "1.02rem" }}>{s}</p>
              ))}
            </div>
          </div>

          <div className="card">
            <h2 style={{ marginBottom: 12 }}>{t("digestAreasTitle")}</h2>
            <div className="area-list">
              {digest.areas.map((a, idx) => {
                const cls = statusClass(a.status);
                const areaTitle = t(`area_${a.area}`);
                return (
                  <div key={`${a.area}-${idx}`} className={`area-item area-${cls}`}>
                    <div>
                      <div style={{ fontWeight: 700 }}>
                        {areaTitle === `area_${a.area}` ? a.area : areaTitle}
                      </div>
                      <div dir="auto">{digestText(digest, lang).changes[idx]}</div>
                    </div>
                    <span className={`status-badge badge-${cls}`}>
                      <span className={`dot dot-${cls}`} />
                      {t(statusLabelKey(a.status))}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {digest.tip ? (
            <div className="tip-card" style={{ marginBottom: 16 }}>
              <h3 style={{ marginBottom: 6 }}>{t("digestTipTitle")}</h3>
              <p dir="auto" style={{ margin: "0 0 8px", fontSize: "1.02rem" }}>{digestText(digest, lang).tipText}</p>
              <div className="muted" style={{ fontSize: "0.85rem" }}>
                {t("digestSourceLabel")} {digest.tip.source}
              </div>
            </div>
          ) : null}

          <div className="card-muted">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setShowDetails((v) => !v)}
            >
              {t("digestTransparencyToggle")}
            </button>
            {showDetails ? (
              <div style={{ marginTop: 12, fontSize: "0.9rem" }}>
                <div style={{ marginBottom: 6 }}>
                  <strong>{t("digestGeneratedBy")}</strong>{" "}
                  <span className="code-tag">{digest.generated_by}</span>
                </div>
                <div style={{ marginBottom: 6 }}>
                  <strong>{t("digestOmitted")}</strong>{" "}
                  {(digest.omitted_signals || []).length
                    ? digest.omitted_signals.join(", ")
                    : "—"}
                </div>
                <div style={{ marginBottom: 6 }}>
                  <strong>{t("digestDiffers")}</strong>{" "}
                  {(digest.differs_from_rules || []).length
                    ? JSON.stringify(digest.differs_from_rules)
                    : "—"}
                </div>
                {(digest.guard_failures || []).length ? (
                  <div>
                    <strong>{t("digestGuardFailures")}</strong>{" "}
                    <span className="code-tag">{digest.guard_failures.join("; ")}</span>
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </>
      ) : null}
    </div>
  );
}
