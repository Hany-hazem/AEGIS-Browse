import React, { useCallback, useEffect, useState } from "react";
import { formatTs } from "../i18n/useI18n";

export default function AlertsView({ client, deviceId, t }) {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [evidenceById, setEvidenceById] = useState({});
  const [loadingId, setLoadingId] = useState("");

  const load = useCallback(async () => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    try {
      const res = await client.getAlerts(deviceId);
      setAlerts(res.alerts || []);
    } catch {
      setError(t("errGeneric"));
    } finally {
      setLoading(false);
    }
  }, [client, deviceId, t]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleReveal(alertId) {
    setLoadingId(alertId);
    setError("");
    try {
      const ev = await client.getAlertEvidence(alertId);
      setEvidenceById((prev) => ({ ...prev, [alertId]: ev }));
    } catch {
      setError(t("errGeneric"));
    } finally {
      setLoadingId("");
    }
  }

  function handleHide(alertId) {
    setEvidenceById((prev) => {
      const next = { ...prev };
      delete next[alertId];
      return next;
    });
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{t("alertsHeading")}</h1>
          <p className="muted">{t("alertsSubheading")}</p>
        </div>
        <button type="button" className="btn btn-sm" onClick={load}>
          {t("refreshBtn")}
        </button>
      </div>

      {error ? <div className="error-box" role="alert">{error}</div> : null}
      {loading ? <div className="card muted">{t("submitting")}</div> : null}

      {!loading && alerts.length === 0 ? (
        <div className="card muted">{t("alertsEmpty")}</div>
      ) : null}

      {!loading &&
        alerts.map((al) => {
          const evStatus = al.evidence?.status || "none";
          const evData = evidenceById[al.alert_id];
          const canReveal = evStatus === "released";
          const catLabel = t(`cat_${al.category}`);
          return (
            <div key={al.alert_id} className="card">
              <div className="page-header" style={{ marginBottom: 8 }}>
                <div>
                  <span className="status-badge badge-red" style={{ marginInlineEnd: 8 }}>
                    <span className="dot dot-red" />
                    {catLabel === `cat_${al.category}` ? al.category : catLabel}
                  </span>
                  <span className="code-tag">{formatTs(al.ts)}</span>
                </div>
                <span className="status-badge badge-neutral">
                  {t(`evidence_${evStatus}`)}
                </span>
              </div>

              <p dir="auto" style={{ fontSize: "1.05rem", fontWeight: 600, margin: "8px 0" }}>{al.summary}</p>

              <div className="muted" style={{ fontSize: "0.9rem" }}>
                <strong>{t("alertTriggerLabel")}:</strong>{" "}
                {[
                  al.trigger?.judges_agreed && t("alertJudgesAgreed"),
                  al.trigger?.system2_confirmed && t("alertSystem2Confirmed"),
                  al.trigger?.rule && t(`rule_${al.trigger.rule}`) !== `rule_${al.trigger.rule}` && t(`rule_${al.trigger.rule}`),
                ].filter(Boolean).join(" · ")}
              </div>


              {al.advice && al.advice.length ? (
                <div className="alert-advice">
                  <div style={{ fontWeight: 700, marginBottom: 4 }}>{t("alertAdviceTitle")}</div>
                  <ul style={{ margin: 0, paddingInlineStart: 20 }}>
                    {al.advice.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                  {al.advice_source ? (
                    <div className="muted" style={{ fontSize: "0.82rem", marginTop: 4 }}>
                      {t("digestSourceLabel")} {al.advice_source}
                    </div>
                  ) : null}
                </div>
              ) : null}

              <div style={{ marginTop: 12, display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                {canReveal && !evData ? (
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    disabled={loadingId === al.alert_id}
                    onClick={() => handleReveal(al.alert_id)}
                  >
                    {loadingId === al.alert_id ? t("loadingEvidence") : t("revealEvidenceBtn")}
                  </button>
                ) : null}
                {evData ? (
                  <button type="button" className="btn btn-sm" onClick={() => handleHide(al.alert_id)}>
                    {t("evidenceHideBtn")}
                  </button>
                ) : null}
                <span className="muted" style={{ fontSize: "0.84rem" }}>
                  {t("evidenceAuditNotice")}
                </span>
              </div>

              {evData ? (
                <div className="untrusted-box">
                  <div style={{ fontWeight: 700, color: "var(--red-fg)", marginBottom: 6 }}>
                    {t("evidenceUntrustedLabel")}
                  </div>
                  {evData.search_query_untrusted ? (
                    <div style={{ marginBottom: 6 }}>
                      <strong>{t("evidenceQueryLabel")}</strong>{" "}
                      <span className="code-tag" dir="auto">{evData.search_query_untrusted}</span>
                    </div>
                  ) : null}
                  {evData.url ? (
                    <div style={{ marginBottom: 6 }}>
                      <strong>{t("evidenceUrlLabel")}</strong>{" "}
                      <span className="code-tag">{evData.url}</span>
                    </div>
                  ) : null}
                  {evData.snippet_untrusted_page_text ? (
                    <pre className="untrusted-snippet" dir="auto">{evData.snippet_untrusted_page_text}</pre>
                  ) : (
                    <div className="muted">{t(`evidence_${evData.status}`)}</div>
                  )}
                </div>
              ) : null}
            </div>
          );
        })}
    </div>
  );
}
