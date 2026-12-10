import mockHealth from "../mock/health.json";
import mockStats from "../mock/stats.week.json";
import mockDigest from "../mock/digest.week.json";
import mockDigestAr from "../mock/digest.week.ar.json";
import mockDigestTemplate from "../mock/digest.week.template.json";
import mockLedger from "../mock/parent.ledger.json";
import mockAlerts from "../mock/alerts.json";
import mockEvidence from "../mock/alert.evidence.json";
import mockSettings from "../mock/settings.get.json";

const TOKEN_KEY = "aegis_parent_token";
const DISPLAY_NAME_KEY = "aegis_parent_name";
const DEMO_DEVICE_ID = "00000000-0000-4000-8000-0000000000d1";

const ALERT_SUMMARIES_AR = {
  "scam.repeat_visit": "ابنك/بنتك رجع لصفحة شكلها نصب بعد ما اتقفلت.",
  "scam.card_details_on_scam_page": "صفحة شكلها نصب طلبت بيانات كارت واتقفلت.",
  "scam.digest_pattern": "اتقفلت صفحات نصب في كذا يوم الفترة دي.",
};

let memoryToken = "";
let memoryName = "";

function buildInitialMockLedger() {
  const led = structuredClone(mockLedger);
  // Include a teen note on the digest entry to demonstrate Scenario 8 side-by-side parity
  const digestEntry = led.entries.find((e) => e.kind === "digest");
  if (digestEntry && (!digestEntry.teen_notes || digestEntry.teen_notes.length === 0)) {
    digestEntry.teen_notes = [
      {
        ts: "2026-12-07T22:42:10.000000Z",
        text: "that was biology homework / ده كان واجب أحياء",
      },
    ];
  }
  return led;
}

// Stateful copy for Demo Mock mode (in-memory only)
function createMockState() {
  return {
    settings: structuredClone(mockSettings),
    ledger: buildInitialMockLedger(),
    digestEn: structuredClone(mockDigest),
    digestAr: structuredClone(mockDigestAr),
    stats: structuredClone(mockStats),
    alerts: structuredClone(mockAlerts),
    evidence: structuredClone(mockEvidence),
    health: structuredClone(mockHealth),
    profileName: "Demo Family",
    profileEmail: "demo@example.com",
    devices: [
      {
        device_id: DEMO_DEVICE_ID,
        active: true,
        is_demo: true,
        age_band: mockSettings.age_band,
        language: mockSettings.language,
      },
    ],
  };
}

let mockState = createMockState();

export function resetMockState() {
  mockState = createMockState();
}

export function getStoredSession() {
  try {
    const token = memoryToken || sessionStorage.getItem(TOKEN_KEY) || "";
    const displayName = memoryName || sessionStorage.getItem(DISPLAY_NAME_KEY) || "";
    return { token, displayName };
  } catch {
    return { token: memoryToken, displayName: memoryName };
  }
}

export function setStoredSession(token, displayName = "") {
  memoryToken = token || "";
  memoryName = displayName || "";
  try {
    if (token) {
      sessionStorage.setItem(TOKEN_KEY, token);
      sessionStorage.setItem(DISPLAY_NAME_KEY, displayName || "");
    } else {
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(DISPLAY_NAME_KEY);
    }
  } catch {
    // ignore in non-browser environments
  }
}

const API_BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(status, detail, body = null) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
    this.body = body;
  }
}

async function request(method, path, { body, auth = true } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (auth) {
    const { token } = getStoredSession();
    if (!token) throw new ApiError(401, "missing token");
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let json = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }
  if (!res.ok) {
    throw new ApiError(res.status, json?.detail || `HTTP ${res.status}`, json);
  }
  return json;
}

// Latest AEGIS beta and its downloads (public, also in demo mode); these defaults if the server can't be reached.
const REL = "https://github.com/Hany-hazem/AEGIS-Browse/releases/latest";
export const VERSION_FALLBACK = {
  latest: "",
  beta: true,
  download_page: REL,
  downloads: { windows: `${REL}/download/AEGIS-beta-windows-x64-setup.exe`, linux: `${REL}/download/AEGIS-beta-linux-amd64.deb` },
};

export async function fetchVersion() {
  try {
    return await request("GET", "/v1/version", { auth: false });
  } catch {
    return VERSION_FALLBACK;
  }
}

export function createClient({ demo = false, lang = "en" } = {}) {
  if (demo) {
    return {
      isDemo: true,
      async getHealth() {
        return structuredClone(mockState.health);
      },
      async listDevices() {
        return { devices: structuredClone(mockState.devices) };
      },
      async listChildren() {
        const d = mockState.devices[0];
        return { children: [{ child_id: "demo-child", name: mockState.childName || "Demo child", device_id: d.device_id,
          age_band: d.age_band, language: d.language,
          devices: [{ device_id: d.device_id, active: true, label: mockState.deviceLabel || null, platform: "win",
            paired_at: null, last_seen: new Date().toISOString() }] }] };
      },
      async renameChild(_childId, name) {
        mockState.childName = name;
        return { ok: true };
      },
      async updateDevice(_deviceId, patch) {
        if (patch.label !== undefined) mockState.deviceLabel = patch.label;
        return { ok: true };
      },
      async pairConfirm(code, consentVersion) {
        const devId = DEMO_DEVICE_ID;
        mockState.ledger.entries.unshift({
          entry_id: crypto.randomUUID ? crypto.randomUUID() : `demo-pair-${Date.now()}`,
          ts: new Date().toISOString(),
          kind: "settings_change",
          status: "sent",
          send_at: new Date().toISOString(),
          payload: { event: "device_paired", code_prefix: String(code).slice(0, 2), consent_version: consentVersion },
          reason: "Device paired with a parent account",
          teen_notes: [],
        });
        return { device_id: devId };
      },
      async getStats(_deviceId, period = "week") {
        const s = structuredClone(mockState.stats);
        s.period.kind = period;
        return s;
      },
      async getDigest(_deviceId, period = "week") {
        const useAr = lang === "ar-EG" || mockState.settings.language === "ar-EG";
        const d = structuredClone(useAr ? mockState.digestAr : mockState.digestEn);
        d.period.kind = period;
        d.age_band = mockState.settings.age_band;
        return d;
      },
      async regenerateDigest(_deviceId, period = "week") {
        const useAr = lang === "ar-EG" || mockState.settings.language === "ar-EG";
        if (!useAr) {
          mockState.digestEn = structuredClone(
            mockState.digestEn.generated_by === "template" ? mockDigest : mockDigestTemplate
          );
        }
        const d = structuredClone(useAr ? mockState.digestAr : mockState.digestEn);
        d.period.kind = period;
        d.age_band = mockState.settings.age_band;
        return d;
      },
      async getLedger(_deviceId) {
        const useAr = lang === "ar-EG" || mockState.settings.language === "ar-EG";
        const led = structuredClone(mockState.ledger);
        if (useAr) {
          for (const e of led.entries) {
            if (e.kind === "digest") {
              e.payload = structuredClone(mockState.digestAr);
            } else if (e.kind === "alert" && e.payload?.summary_key && ALERT_SUMMARIES_AR[e.payload.summary_key]) {
              e.payload.summary = ALERT_SUMMARIES_AR[e.payload.summary_key];
            }
          }
        }
        return led;
      },
      async getAlerts(_deviceId) {
        const useAr = lang === "ar-EG" || mockState.settings.language === "ar-EG";
        const al = structuredClone(mockState.alerts);
        if (useAr) {
          for (const a of al.alerts) {
            if (a.summary_key && ALERT_SUMMARIES_AR[a.summary_key]) {
              a.summary = ALERT_SUMMARIES_AR[a.summary_key];
            }
          }
        }
        return al;
      },
      async getAlertEvidence(_alertId) {
        return structuredClone(mockState.evidence);
      },
      async getSettings(_deviceId) {
        return structuredClone(mockState.settings);
      },
      async putSettings(_deviceId, nextSettings) {
        const prev = mockState.settings;
        const changed = Object.keys(nextSettings)
          .filter((k) => JSON.stringify(prev[k]) !== JSON.stringify(nextSettings[k]))
          .sort();
        mockState.settings = structuredClone(nextSettings);
        mockState.devices = mockState.devices.map((d) => ({
          ...d,
          age_band: nextSettings.age_band,
          language: nextSettings.language,
        }));
        mockState.ledger.entries.unshift({
          entry_id: crypto.randomUUID ? crypto.randomUUID() : `demo-set-${Date.now()}`,
          ts: new Date().toISOString(),
          kind: "settings_change",
          status: "sent",
          send_at: new Date().toISOString(),
          payload: { changed },
          reason: `Settings changed: ${changed.join(", ")}`,
          teen_notes: [],
        });
        return { ok: true, changed };
      },
      async verifyLoginTotp() {
        return { token: "demo", display_name: "Demo Family", totp_enabled: false };
      },
      async forgotPassword() {
        return { ok: true, email_configured: false };
      },
      async resetPassword() {
        return { ok: true };
      },
      async resetPasswordWithTotp() {
        return { ok: true };
      },
      async changePassword() {
        return { ok: true };
      },
      async getTotpStatus() {
        return { enabled: false, recovery_codes_remaining: 0, has_account: false };
      },
      async setupTotp() {
        return { secret: "DEMO", otpauth_uri: "" };
      },
      async enableTotp() {
        return { enabled: true, recovery_codes: [] };
      },
      async disableTotp() {
        return { enabled: false };
      },
      async getProfile() {
        return {
          has_account: false,
          email: mockState.profileEmail,
          display_name: mockState.profileName,
          totp_enabled: false,
          recovery_codes_remaining: 0,
          created_at: "2026-12-01T00:00:00Z",
          password_changed_at: null,
        };
      },
      async updateProfile(patch) {
        if (patch?.display_name !== undefined) mockState.profileName = patch.display_name;
        if (patch?.email !== undefined) mockState.profileEmail = patch.email;
        return {
          has_account: false,
          email: mockState.profileEmail,
          display_name: mockState.profileName,
          totp_enabled: false,
          recovery_codes_remaining: 0,
          created_at: "2026-12-01T00:00:00Z",
          password_changed_at: null,
        };
      },
    };
  }

  return {
    isDemo: false,
    async register(email, password, displayName) {
      const res = await request("POST", "/v1/auth/register", {
        body: { email, password, display_name: displayName || "Family" },
        auth: false,
      });
      setStoredSession(res.token, res.display_name || displayName);
      return res;
    },
    async login(email, password, totpCode) {
      const body = { email, password };
      if (totpCode) body.totp_code = totpCode;
      const res = await request("POST", "/v1/auth/login", {
        body,
        auth: false,
      });
      if (res.token) setStoredSession(res.token, res.display_name || "");
      return res;
    },
    async verifyLoginTotp(challengeToken, code) {
      const res = await request("POST", "/v1/auth/login/totp", {
        body: { challenge_token: challengeToken, code },
        auth: false,
      });
      if (res.token) setStoredSession(res.token, res.display_name || "");
      return res;
    },
    forgotPassword(email) {
      return request("POST", "/v1/auth/password/forgot", { body: { email }, auth: false });
    },
    resetPassword(token, newPassword) {
      return request("POST", "/v1/auth/password/reset", {
        body: { token, new_password: newPassword },
        auth: false,
      });
    },
    resetPasswordWithTotp(email, code, newPassword) {
      return request("POST", "/v1/auth/password/reset-totp", {
        body: { email, code, new_password: newPassword },
        auth: false,
      });
    },
    changePassword(currentPassword, newPassword, totpCode) {
      const body = { current_password: currentPassword, new_password: newPassword };
      if (totpCode) body.totp_code = totpCode;
      return request("POST", "/v1/auth/password/change", { body });
    },
    getTotpStatus() {
      return request("GET", "/v1/auth/totp/status");
    },
    setupTotp() {
      return request("POST", "/v1/auth/totp/setup");
    },
    enableTotp(code) {
      return request("POST", "/v1/auth/totp/enable", { body: { code } });
    },
    disableTotp(password, code) {
      return request("POST", "/v1/auth/totp/disable", { body: { password, code } });
    },
    getProfile() {
      return request("GET", "/v1/auth/me");
    },
    async updateProfile(patch) {
      const res = await request("PATCH", "/v1/auth/me", { body: patch });
      if (res?.display_name) setStoredSession(getStoredSession().token, res.display_name);
      return res;
    },
    async signInWithToken(rawToken, displayName = "Dev Family") {
      const cleaned = String(rawToken || "").trim().replace(/^Bearer\s+/i, "");
      if (!cleaned) throw new ApiError(401, "missing token");
      setStoredSession(cleaned, displayName);
      try {
        const res = await request("GET", "/v1/devices");
        return res;
      } catch (err) {
        setStoredSession("", "");
        throw err;
      }
    },
    getHealth() {
      return request("GET", "/v1/health", { auth: false });
    },
    listDevices() {
      return request("GET", "/v1/devices");
    },
    listChildren() {
      return request("GET", "/v1/children");
    },
    renameChild(childId, name) {
      return request("PATCH", `/v1/children/${encodeURIComponent(childId)}`, { body: { name } });
    },
    updateDevice(deviceId, patch) {
      return request("PATCH", `/v1/devices/${encodeURIComponent(deviceId)}`, { body: patch });
    },
    // child: {child_id} for a child the parent already has, or {child_name, age_band} for a new one
    pairConfirm(code, consentVersion, child = {}) {
      return request("POST", "/v1/pair/confirm", {
        body: { code: String(code).trim().toUpperCase(), consent_version: consentVersion, ...child },
      });
    },
    getStats(deviceId, period = "week", date = "") {
      const q = new URLSearchParams({ device_id: deviceId, period });
      if (date) q.set("date", date);
      return request("GET", `/v1/stats?${q.toString()}`);
    },
    getDigest(deviceId, period = "week", date = "") {
      const q = new URLSearchParams({ device_id: deviceId, period });
      if (date) q.set("date", date);
      return request("GET", `/v1/digest?${q.toString()}`);
    },
    regenerateDigest(deviceId, period = "week", date = "") {
      const q = new URLSearchParams({ device_id: deviceId, period });
      if (date) q.set("date", date);
      return request("POST", `/v1/digest/regenerate?${q.toString()}`);
    },
    getLedger(deviceId) {
      const q = new URLSearchParams({ device_id: deviceId });
      return request("GET", `/v1/parent/ledger?${q.toString()}`);
    },
    getAlerts(deviceId) {
      const q = new URLSearchParams({ device_id: deviceId, lang });  // summaries in the dashboard's language
      if (dateNotNeeded()) {
        // standard contract query
      }
      return request("GET", `/v1/alerts?${q.toString()}`);
    },
    getAlertEvidence(alertId) {
      return request("GET", `/v1/alerts/${encodeURIComponent(alertId)}/evidence`);
    },
    getSettings(deviceId) {
      return request("GET", `/v1/settings/${encodeURIComponent(deviceId)}`);
    },
    putSettings(deviceId, settings) {
      return request("PUT", `/v1/settings/${encodeURIComponent(deviceId)}`, { body: settings });
    },
  };
}

function dateNotNeeded() {
  return false;
}
