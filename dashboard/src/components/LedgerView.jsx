import React, { useCallback, useEffect, useState } from "react";
import { formatTs } from "../i18n/useI18n";
import { alertSummary, categoryName, digestText, entryTitle, settingsChanged } from "../i18n/serverText";

function statusDotClass(status) {
  if (status === "red") return "dot-red";
  if (status === "yellow") return "dot-yellow";
  return "dot-green";
}

function LedgerPayload({ entry, t, lang }) {
  const p = entry.payload || {};

  if (entry.kind === "digest") {
    const dt = digestText(p, lang);
    return (
      <div className="ledger-payload">
        {p.period ? (
          <div className="code-tag" style={{ marginBottom: 8 }}>
            {t(`periodOpt_${p.period.kind}`)}: {p.period.from} → {p.period.to}
          </div>
        ) : null}

        {Array.isArray(p.areas) && p.areas.length ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 10 }}>
            {p.areas.map((a, i) => {
              const areaTitle = t(`area_${a.area}`);
              return (
                <div key={i} style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                  <span className={`dot ${statusDotClass(a.status)}`} />
                  <div>
                    <strong>{areaTitle === `area_${a.area}` ? a.area : areaTitle}:</strong>{" "}
                    <span dir="auto">{dt.changes[i]}</span>
                  </div>
                </div>
              );
            })}
          </div>
        ) : null}

        {dt.sentences.length ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 8 }}>
            {dt.sentences.map((s, i) => (
              <div key={i} dir="auto">{s}</div>
            ))}
          </div>
        ) : null}

        {dt.tipText ? (
          <div className="tip-card" style={{ padding: "10px 12px", marginTop: 8 }}>
            <div style={{ fontWeight: 700, fontSize: "0.86rem", marginBottom: 2 }}>
              {t("digestTipTitle")}
            </div>
            <div dir="auto">{dt.tipText}</div>
          </div>
        ) : null}
      </div>
    );
  }

  if (entry.kind === "alert") {
    return (
      <div className="ledger-payload">
        {alertSummary(p, lang) ? <div dir="auto" style={{ fontWeight: 600 }}>{alertSummary(p, lang)}</div> : null}
        {p.category ? <div className="muted" dir="auto">{categoryName(p.category, t)}</div> : null}
      </div>
    );
  }

  if (entry.kind === "breakglass_release") {
    return (
      <div className="ledger-payload">
        <div dir="auto">
          {p.category ? `${categoryName(p.category, t)} · ` : ""}
          {Array.isArray(p.shared) ? t("sharedItems") : ""}
        </div>
      </div>
    );
  }

  if (entry.kind === "settings_change") {
    return (
      <div className="ledger-payload">
        <div dir="auto">{settingsChanged(p, t)}</div>
      </div>
    );
  }

  return (
    <div className="ledger-payload">
      <div className="code-tag">{JSON.stringify(p)}</div>
    </div>
  );
}

export default function LedgerView({ client, deviceId, t, lang }) {
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    try {
      const res = await client.getLedger(deviceId);
      setEntries(res.entries || []);
    } catch {
      setError(t("errGeneric"));
    } finally {
      setLoading(false);
    }
  }, [client, deviceId, t]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{t("ledgerHeading")}</h1>
          <p className="muted">{t("ledgerSubheading")}</p>
        </div>
        <button type="button" className="btn btn-sm" onClick={load}>
          {t("refreshBtn")}
        </button>
      </div>

      {error ? <div className="error-box" role="alert">{error}</div> : null}
      {loading ? <div className="card muted">{t("submitting")}</div> : null}

      {!loading && entries.length === 0 ? (
        <div className="card muted">{t("ledgerEmpty")}</div>
      ) : null}

      {!loading &&
        entries.map((entry) => {
          const isPending = entry.status === "pending_send";
          const kindLabel = t(`ledgerKind_${entry.kind}`);
          return (
            <div key={entry.entry_id} className="card">
              <div className="page-header" style={{ marginBottom: 8 }}>
                <div>
                  <span className="status-badge badge-neutral" style={{ marginInlineEnd: 8 }}>
                    {kindLabel === `ledgerKind_${entry.kind}` ? entry.kind : kindLabel}
                  </span>
                  <strong dir="auto">{entryTitle(entry, t)}</strong>
                </div>
                <span className={`status-badge ${isPending ? "badge-yellow" : "badge-green"}`}>
                  {isPending ? t("ledgerPending") : t("ledgerSent")}
                </span>
              </div>

              <div className="code-tag">
                {formatTs(entry.ts)}
                {isPending && entry.send_at ? ` · ${t("ledgerWillSendAt", { ts: formatTs(entry.send_at) })}` : ""}
              </div>

              <LedgerPayload entry={entry} t={t} lang={lang} />

              {Array.isArray(entry.teen_notes) && entry.teen_notes.length > 0 ? (
                <div style={{ marginTop: 10 }}>
                  <div className="muted" style={{ fontSize: "0.84rem", fontWeight: 600 }}>
                    {t("ledgerTeenNotes")}
                  </div>
                  {entry.teen_notes.map((n, i) => (
                    <div key={i} className="teen-note">
                      <div><bdi>{n.text}</bdi></div>
                      <div className="code-tag">{formatTs(n.ts)}</div>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          );
        })}
    </div>
  );
}
