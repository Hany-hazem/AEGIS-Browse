import React, { useCallback, useEffect, useMemo, useState } from "react";
import { createClient, getStoredSession, resetMockState, setStoredSession } from "./api/client";
import { useI18n } from "./i18n/useI18n";
import { useTheme } from "./useTheme";
import HealthBadge from "./components/HealthBadge";
import AuthScreen from "./components/AuthScreen";
import OnboardingFlow from "./components/OnboardingFlow";
import DigestView from "./components/DigestView";
import StatsView from "./components/StatsView";
import LedgerView from "./components/LedgerView";
import AlertsView from "./components/AlertsView";
import SettingsView from "./components/SettingsView";
import ProfileView from "./components/ProfileView";
import DownloadCard from "./components/DownloadCard";
import ChildrenCard from "./components/ChildrenCard";

const TABS = [
  { id: "home", key: "navHome" },
  { id: "stats", key: "navStats" },
  { id: "ledger", key: "navLedger" },
  { id: "alerts", key: "navAlerts" },
  { id: "settings", key: "navSettings" },
  { id: "profile", key: "navProfile" },
];

export default function App() {
  const { lang, setLang, t } = useI18n("en");
  const { theme, toggleTheme } = useTheme();
  const initialSession = useMemo(() => getStoredSession(), []);
  const [signedIn, setSignedIn] = useState(Boolean(initialSession.token));
  const [displayName, setDisplayName] = useState(initialSession.displayName || "");
  const [demoMode, setDemoMode] = useState(false);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState("");
  const [devicesLoaded, setDevicesLoaded] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [showDownload, setShowDownload] = useState(false);
  const [tab, setTab] = useState("home");

  const client = useMemo(() => createClient({ demo: demoMode, lang }), [demoMode, lang]);

  const loadDevices = useCallback(
    async (preferDeviceId = "", syncDeviceLang = false) => {
      try {
        const res = await client.listChildren();
        const list = res?.children || [];  // one entry per child; device_id = any of the child's devices
        setDevices(list);
        if (preferDeviceId) {
          setDeviceId(preferDeviceId);
          const chosen = list.find((d) => d.device_id === preferDeviceId);
          if (syncDeviceLang && chosen?.language) setLang(chosen.language);
        } else if (list.length > 0) {
          setDeviceId((cur) => {
            const nextId = list.some((d) => d.device_id === cur) ? cur : list[0].device_id;
            const chosen = list.find((d) => d.device_id === nextId);
            if (syncDeviceLang && chosen?.language) setLang(chosen.language);
            return nextId;
          });
        } else {
          setDeviceId("");
          setShowOnboarding(true);
        }
      } catch (err) {
        if (err?.status === 401) {
          setStoredSession("", "");
          setSignedIn(false);
        }
      } finally {
        setDevicesLoaded(true);
      }
    },
    [client, setLang]
  );

  useEffect(() => {
    if (signedIn || demoMode) {
      loadDevices("", !demoMode);
    } else {
      setDevicesLoaded(false);
    }
    // Load device list when session state changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signedIn, demoMode]);

  function handleAuthenticated({ displayName: name, isNewAccount }) {
    setDemoMode(false);
    setDisplayName(name);
    setSignedIn(true);
    setShowOnboarding(Boolean(isNewAccount));
  }

  function handleEnterDemo() {
    resetMockState();
    setDemoMode(true);
    setDisplayName("Demo Family");
    setSignedIn(false);
    setShowOnboarding(false);
    setTab("home");
  }

  function handleSignOut() {
    setStoredSession("", "");
    setDemoMode(false);
    setSignedIn(false);
    setDevices([]);
    setDeviceId("");
    setShowOnboarding(false);
    setTab("home");
  }

  async function handlePaired(newDeviceId) {
    setShowOnboarding(false);
    await loadDevices(newDeviceId, false);
    setTab("home");
  }

  function handleDisplayNameChanged(nextName) {
    setDisplayName(nextName);
    if (!demoMode) {
      setStoredSession(getStoredSession().token, nextName);
    }
  }

  if (!signedIn && !demoMode) {
    return (
      <AuthScreen
        client={client}
        lang={lang}
        setLang={setLang}
        t={t}
        onAuthenticated={handleAuthenticated}
        onEnterDemo={handleEnterDemo}
      />
    );
  }

  return (
    <div className="app-shell">
      {demoMode ? (
        <div className="demo-banner">
          <span>{t("demoModeBanner")}</span>
          <button type="button" className="btn btn-sm" onClick={handleSignOut}>
            {t("exitDemo")}
          </button>
        </div>
      ) : null}

      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <img src="/aegis.svg" alt="" className="brand-logo" width="36" height="36" />
            <div>
              <div className="brand-title">
                {t("appName")}
                {displayName ? ` · ${displayName}` : ""}
                <span className="beta-pill">{t("betaBadge")}</span>
              </div>
              <div className="brand-sub">{t("tagline")}</div>
            </div>
          </div>

          <div className="topbar-actions">
            <HealthBadge client={client} t={t} />

            {devices.length > 1 ? (
              <select
                aria-label={t("deviceLabel")}
                className="select"
                style={{ width: "auto" }}
                value={deviceId}
                onChange={(e) => setDeviceId(e.target.value)}
              >
                {devices.map((d) => (
                  <option key={d.child_id} value={d.device_id}>
                    {d.name} ({d.age_band})
                  </option>
                ))}
              </select>
            ) : devices.length === 1 ? (
              <span className="status-badge badge-neutral">{devices[0].name} ({devices[0].age_band})</span>
            ) : null}

            <button type="button" className="btn btn-sm" onClick={() => setShowDownload((x) => !x)} aria-expanded={showDownload}>
              {t("downloadBtn")}
            </button>

            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setShowOnboarding(true)}
            >
              {t("pairAnother")}
            </button>

            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setLang(lang === "en" ? "ar-EG" : "en")}
            >
              {lang === "en" ? t("switchToAr") : t("switchToEn")}
            </button>

            <button type="button" className="btn btn-sm" onClick={toggleTheme} aria-pressed={theme === "dark"}>
              {theme === "dark" ? t("themeLight") : t("themeDark")}
            </button>

            <button
              type="button"
              className={`btn btn-sm ${tab === "profile" ? "btn-primary" : ""}`}
              onClick={() => { setShowOnboarding(false); setTab("profile"); }}
            >
              {t("navProfile")}
            </button>

            <button type="button" className="btn btn-sm" onClick={handleSignOut}>
              {t("signOut")}
            </button>
          </div>
        </div>
      </header>

      {showDownload || (tab !== "profile" && devicesLoaded && !deviceId) ? (
        <div className="main-content" style={{ paddingBottom: 0 }}>
          <DownloadCard t={t} />
        </div>
      ) : null}

      {tab !== "profile" && (showOnboarding || (devicesLoaded && !deviceId)) ? (
        <main className="main-content">
          <OnboardingFlow
            client={client}
            lang={lang}
            setLang={setLang}
            t={t}
            onPaired={handlePaired}
            kids={devices}
            onCancel={deviceId ? () => setShowOnboarding(false) : null}
          />
        </main>
      ) : (
        <>
          {deviceId ? (
            <nav className="nav-tabs" aria-label="Dashboard sections">
              <div className="nav-tabs-inner">
                {TABS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-tab ${tab === item.id ? "active" : ""}`}
                    onClick={() => setTab(item.id)}
                  >
                    {t(item.key)}
                  </button>
                ))}
              </div>
            </nav>
          ) : null}

          <main className="main-content">
            {tab === "profile" ? (
              <ProfileView
                client={client}
                t={t}
                displayName={displayName}
                onDisplayNameChanged={handleDisplayNameChanged}
                onBackToPairing={!deviceId ? () => { setTab("home"); setShowOnboarding(true); } : null}
              />
            ) : !devicesLoaded || !deviceId ? (
              <div className="card muted">{t("submitting")}</div>
            ) : tab === "home" ? (
              <DigestView
                client={client}
                deviceId={deviceId}
                t={t}
                lang={lang}
                onOpenAlerts={() => setTab("alerts")}
              />
            ) : tab === "stats" ? (
              <StatsView client={client} deviceId={deviceId} t={t} />
            ) : tab === "ledger" ? (
              <LedgerView client={client} deviceId={deviceId} t={t} lang={lang} />
            ) : tab === "alerts" ? (
              <AlertsView client={client} deviceId={deviceId} t={t} />
            ) : (
              <>
                <ChildrenCard client={client} kids={devices} t={t} onChanged={() => loadDevices(deviceId, false)} />
                <SettingsView
                  client={client}
                  deviceId={deviceId}
                  t={t}
                  onLanguageChanged={(nextLang) => setLang(nextLang)}
                />
              </>
            )}
          </main>
        </>
      )}
    </div>
  );
}
