import React, { useCallback, useEffect, useState } from "react";
import { formatTs } from "../i18n/useI18n";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  ArcElement,
  Tooltip,
  Legend,
} from "chart.js";
import { Bar, Doughnut } from "react-chartjs-2";

ChartJS.register(CategoryScale, LinearScale, BarElement, ArcElement, Tooltip, Legend);

const PERIODS = ["day", "week", "month", "year"];

export default function StatsView({ client, deviceId, t }) {
  const [period, setPeriod] = useState("week");
  const [date, setDate] = useState("");
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    try {
      const res = await client.getStats(deviceId, period, date);
      setStats(res);
    } catch {
      setError(t("errGeneric"));
    } finally {
      setLoading(false);
    }
  }, [client, deviceId, period, date, t]);

  useEffect(() => {
    load();
  }, [load]);

  const byDay = stats?.screen_time_min?.by_day || [];
  const from = stats?.period?.from ? new Date(`${stats.period.from}T12:00:00`) : null;
  const dayLabels = byDay.map((_, i) => from
    ? formatTs(new Date(from.getTime() + i * 864e5).toISOString(), byDay.length <= 7 ? { weekday: "short", day: "numeric" } : { day: "numeric", month: "short" })
    : `${i + 1}`);
  const study = stats?.minutes_by_kind?.study || 0;
  const leisure = stats?.minutes_by_kind?.leisure || 0;
  const other = stats?.minutes_by_kind?.other || 0;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{t("statsHeading")}</h1>
          <p className="muted">{t("statsSubheading")}</p>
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
          <button type="button" className="btn btn-sm" onClick={load}>
            {t("refreshBtn")}
          </button>
        </div>
      </div>

      {error ? <div className="error-box" role="alert">{error}</div> : null}
      {loading ? <div className="card muted">{t("submitting")}</div> : null}

      {!loading && stats ? (
        <>
          <div className="muted" style={{ marginBottom: 12 }}>
            <span className="code-tag">{stats.period.from} → {stats.period.to}</span> ·{" "}
            {t("statsDaysReported", { n: stats.days_reported })}
          </div>

          <div className="grid-4">
            <div className="card" style={{ marginBottom: 0 }}>
              <div className="muted">{t("kpiScreenTime")}</div>
              <div className="kpi-value">{stats.screen_time_min.total} {t("minutesUnit")}</div>
              <div className="muted">{t("kpiUsual", { n: stats.baseline.screen_time_min })}</div>
            </div>
            <div className="card" style={{ marginBottom: 0 }}>
              <div className="muted">{t("kpiLateNights")}</div>
              <div className="kpi-value">{stats.screen_time_min.after_midnight_nights}</div>
              <div className="muted">{t("kpiUsualNights", { n: stats.baseline.after_midnight_nights })}</div>
            </div>
            <div className="card" style={{ marginBottom: 0 }}>
              <div className="muted">{t("kpiPagesChecked")}</div>
              <div className="kpi-value">{stats.evaluator.pages_checked}</div>
              <div className="muted">{t("kpiBlocked", { n: stats.evaluator.blocked })}</div>
            </div>
            <div className="card" style={{ marginBottom: 0 }}>
              <div className="muted">{t("kpiTrackers")}</div>
              <div className="kpi-value">{stats.protection.trackers_blocked}</div>
              <div className="muted">{t("kpiImagesBlurred", { n: stats.protection.images_blurred })}</div>
            </div>
          </div>

          <div className="grid-2" style={{ marginTop: 16 }}>
            <div className="card">
              <h3>{t("chartDailyScreen")}</h3>
              <div className="chart-box">
                <Bar
                  data={{
                    labels: dayLabels,
                    datasets: [
                      {
                        label: t("minutesUnit"),
                        data: byDay,
                        backgroundColor: "#0f4c5c",
                        borderRadius: 6,
                      },
                    ],
                  }}
                  options={{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                  }}
                />
              </div>
            </div>

            <div className="card">
              <h3>{t("chartStudyLeisure")}</h3>
              <div className="chart-box">
                <Doughnut
                  data={{
                    labels: [t("studyLabel"), t("leisureLabel"), t("otherLabel")],
                    datasets: [
                      {
                        data: [study, leisure, other],
                        backgroundColor: ["#1f9d55", "#e09f1f", "#8a99ad"],
                      },
                    ],
                  }}
                  options={{
                    responsive: true,
                    maintainAspectRatio: false,
                  }}
                />
              </div>
            </div>
          </div>

          <div className="card">
            <h3>{t("chartProtection")}</h3>
            <table className="simple-table">
              <thead>
                <tr>
                  <th>{t("tableMetric")}</th>
                  <th>{t("tableValue")}</th>
                </tr>
              </thead>
              <tbody>
                <tr><td>{t("studyLabel")}</td><td>{study} {t("minutesUnit")}</td></tr>
                <tr><td>{t("leisureLabel")}</td><td>{leisure} {t("minutesUnit")}</td></tr>
                <tr><td>{t("otherLabel")}</td><td>{other} {t("minutesUnit")}</td></tr>
                <tr><td>{t("phishingLabel")}</td><td>{stats.protection.phishing_blocked}</td></tr>
                <tr><td>{t("malwareLabel")}</td><td>{stats.protection.malware_blocked}</td></tr>
                <tr><td>{t("injectionsLabel")}</td><td>{stats.evaluator.injection_attempts}</td></tr>
                <tr><td>{t("cacheHitLabel")}</td><td>{Math.round((stats.evaluator.cache_hit_share || 0) * 100)}%</td></tr>
                <tr><td>{t("newsPoliticsLabel")}</td><td>{stats.counts_only?.news_politics ?? 0}</td></tr>
                <tr><td>{t("piracyLabel")}</td><td>{stats.counts_only?.piracy ?? 0}</td></tr>
                <tr><td>{t("escalationsLabel")}</td><td>{stats.escalations}</td></tr>
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}
