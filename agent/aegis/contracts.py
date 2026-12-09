"""API contract v2.1 (docs/contracts.md). These models ARE the contract: change them only via PR
reviewed by the consuming team. Request models forbid unknown fields and never echo input in errors."""
from __future__ import annotations

from datetime import date as Date
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

SCHEMA_MAJOR = "2"
SCHEMA_VERSION = "2.1"

Label = Literal["safe", "controversial", "unsafe", "unknown"]
Severity = Literal["none", "low", "medium", "high", "severe"]
Verdict = Literal["allow", "block"]
DecidedBy = Literal["cache", "judges", "system2", "fallback", "rule"]
AgeBand = Literal["8-12", "13-15", "16-17"]
Lang = Literal["ar-EG", "en"]

# Single category enum shared by classify, reports, stats and alerts (contracts/categories.json).
Category = Literal[
    "none", "education", "health", "news_politics", "piracy", "scam", "phishing", "malware",
    "self_harm", "sexual", "sexual_exploitation", "cyberbullying", "violence", "hate",
    "alcohol", "drugs", "dating", "gambling", "immodest", "diet_extreme", "prompt_injection", "other",
]
SEVERE_CATEGORIES = ("scam", "self_harm", "sexual_exploitation", "cyberbullying")

ReasonCode = Literal[
    "educational_context", "harmful_instructions", "scam_pattern", "pattern_rabbit_hole",
    "values_layer_block", "prompt_injection", "help_seeking_or_recovery", "news_reporting",
    "copyright_piracy", "sexual_content", "harassment", "self_harm_promotion", "benign",
    "judge_system2_disagree", "system2_unavailable", "checker_unavailable", "other",
]


class Req(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Resp(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Versioned(Req):
    schema_version: str

    @field_validator("schema_version")
    @classmethod
    def _major(cls, v: str) -> str:
        if v.split(".")[0] != SCHEMA_MAJOR:
            raise ValueError(f"unsupported schema_version; supported major: {SCHEMA_MAJOR}")
        return v


# ---------- /v1/classify ----------

class Page(Req):
    domain: str = Field(max_length=253)
    path: str = Field(default="/", max_length=2048)
    title: str = Field(default="", max_length=500)
    meta_description: str = Field(default="", max_length=1000)
    headings: list[str] = Field(default_factory=list, max_length=50)
    main_text: str = Field(default="", max_length=12_000)
    img_alt: list[str] = Field(default_factory=list, max_length=100)
    lang: str = Field(default="und", max_length=12)
    kind: Literal["article", "chat", "other"] = "other"
    text_total_chars: int = Field(default=0, ge=0)


class ImageSignals(Req):
    images_checked: int = 0
    blurred: int = 0
    classes: dict[Literal["Neutral", "Drawing", "Sexy", "Porn", "Hentai"], int] = Field(default_factory=dict)
    video_thumbs_checked: int = 0
    video_thumbs_flagged: int = 0


class SensitiveInput(Req):
    card_like_field_filled: bool = False


class Context(Req):
    recent_categories: list[Category] = Field(default_factory=list, max_length=10)
    repeat_visit_count: int = Field(default=0, ge=0)
    sensitive_input: SensitiveInput = Field(default_factory=SensitiveInput)


class ClassifyRequest(Versioned):
    request_id: UUID
    page: Page
    image_signals: ImageSignals = Field(default_factory=ImageSignals)
    context: Context = Field(default_factory=Context)


class JudgeView(Resp):
    model: str
    label: Literal["safe", "controversial", "unsafe", "benign", "injection", "error"]
    category: str | None = None


class Redirect(Resp):
    links_key: str | None = None


class HelpScreen(Resp):
    show: bool = False
    text_key: str | None = None
    hotlines: list[str] = Field(default_factory=list)


class Escalation(Resp):
    fired: bool = False
    alert_id: UUID | None = None


class CacheInfo(Resp):
    key: str
    ttl_s: int


class ClassifyResponse(Resp):
    schema_version: str = SCHEMA_VERSION
    request_id: UUID
    verdict: Verdict
    label: Label
    categories: list[Category] = Field(default_factory=list)
    severity: Severity = "none"
    reason_code: ReasonCode | None = None
    decided_by: DecidedBy
    judges: list[JudgeView] = Field(default_factory=list)
    injection_detected: bool = False
    count_only: bool = False
    save_to_vault: bool = False
    vault_key: str | None = None
    redirect: Redirect = Field(default_factory=Redirect)
    help_screen: HelpScreen = Field(default_factory=HelpScreen)
    escalation: Escalation = Field(default_factory=Escalation)
    cache: CacheInfo
    latency_ms: int = 0


# ---------- /v1/reports/daily ----------

class DailyReport(Versioned):
    date: Date
    tz: str = "Africa/Cairo"
    final: bool = False
    blocks_by_category: dict[Category, int] = Field(default_factory=dict)
    screen_time_min_by_hour: list[int] = Field(default_factory=lambda: [0] * 24, min_length=24, max_length=24)
    minutes_by_kind: dict[Literal["study", "leisure", "other"], int] = Field(default_factory=dict)
    pages_checked: int = 0
    verdicts: dict[Literal["allow", "block"], int] = Field(default_factory=dict)
    counts_only: dict[Literal["news_politics", "piracy"], int] = Field(default_factory=dict)
    injection_attempts: int = 0
    images_blurred: int = 0
    escalations: int = 0
    permissions_denied: int = 0
    trackers_blocked: int = 0
    local_cache_hits: int = 0
    list_hits: int = 0


class ReportAck(Resp):
    accepted: bool = True
    config_etag: str


# ---------- device config / settings ----------

class Settings(Req):
    age_band: AgeBand = "13-15"
    language: Lang = "en"
    digest_periods: list[Literal["day", "week", "month", "year"]] = Field(default_factory=lambda: ["day", "week"])
    allowlist_domains: list[str] = Field(default_factory=list, max_length=200)
    values_strictness: Literal["default", "stricter"] = "default"
    extra_blocked_categories: list[Category] = Field(default_factory=list)
    manual_unlock: bool = False
    agent_data_level: Literal["standard", "minimal"] = "standard"


class DeviceConfig(Resp):
    age_band: AgeBand
    language: Lang  # the family's language, for Task 3's UI pages (config.get)
    allowlist_domains: list[str]
    extra_blocked_categories: list[Category]
    values_strictness: str
    agent_data_level: str
    policy_key: str
    config_etag: str


# ---------- /v1/ask ("Ask AEGIS" helper) ----------

class AskPage(Req):
    """The page the teen is on, already cleaned by the extension: domain + masked path, never a query or page text."""
    domain: str = Field(max_length=253)
    path: str = Field(default="/", max_length=512)


class AskRequest(Versioned):
    question: str = Field(min_length=1, max_length=500)
    page: AskPage | None = None


class AskResponse(Resp):
    """kind=answer: model text (plain text, <=120 words). refused / help: hand-written text from help_texts.yaml."""
    kind: Literal["answer", "refused", "help"]
    text: str
    hotlines: list[str] = Field(default_factory=list)


# ---------- vault / ledger ----------

class VaultRelease(Versioned):
    alert_id: UUID
    vault_key: str = Field(max_length=64)
    url: str = Field(max_length=2300)
    snippet: str = Field(max_length=300)
    query: str = Field("", max_length=200)   # search words, only when the page was a search results page


class TeenNote(Req):
    text: str = Field(min_length=1, max_length=280)


class LedgerNote(Resp):
    ts: datetime
    text: str


class LedgerEntry(Resp):
    entry_id: UUID
    ts: datetime
    kind: Literal["digest", "alert", "breakglass_release", "manual_unlock", "settings_change"]
    status: Literal["pending_send", "sent"]
    send_at: datetime
    payload: dict
    reason: str
    teen_notes: list[LedgerNote] = Field(default_factory=list)


class Ledger(Resp):
    entries: list[LedgerEntry]


# ---------- pairing / alerts (ADR-04, ADR-15) ----------

class FallbackToggle(Req):
    enabled: bool


class PairConfirm(Req):
    code: str = Field(min_length=8, max_length=8)
    consent_version: str = Field(min_length=1, max_length=20)
    child_id: UUID | None = None                                  # an existing child of this family...
    child_name: str | None = Field(None, min_length=1, max_length=40)  # ...or a new one (the parent's name for them)
    age_band: AgeBand | None = None                               # for a new child

    @field_validator("code")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


EvidenceStatus = Literal["pending_upload", "released", "none", "expired"]


class AlertEvidenceStatus(Resp):
    status: EvidenceStatus


class Alert(Resp):
    alert_id: UUID
    ts: datetime
    category: Category
    summary_key: str
    summary: str                 # fixed template text (config/alert_templates.yaml), never model-written
    trigger: dict
    evidence: AlertEvidenceStatus
    audit_entry_id: UUID | None  # the alert's ledger entry
    audit: str = "every evidence view is logged"
    advice: list[str] = []       # calm next steps from the cited tip library (config/tips.yaml), never model-written
    advice_source: str | None = None


class Alerts(Resp):
    alerts: list[Alert]


class AlertEvidence(Resp):
    status: EvidenceStatus
    url: str | None = None
    snippet_untrusted_page_text: str | None = None  # page text: show it labelled as untrusted
    search_query_untrusted: str | None = None        # the search words, when the blocked page was a search


# ---------- health ----------

class Version(Resp):
    """Latest AEGIS beta and where to get it (no auth: the browser's update check and the dashboard's download card)."""
    latest: str
    beta: bool = True
    download_page: str
    downloads: dict[str, str]                 # "windows", "linux"


class Health(Resp):
    status: Literal["ok"] = "ok"
    worker: Literal["online", "offline"]
    models: dict[str, str] = Field(default_factory=dict)
    openrouter: Literal["enabled", "disabled", "quota_exhausted"] = "disabled"
    queue_depth: int = 0
    busy: bool = False
    classify_queued: int = 0


# ---------- stats (B4.1) and digest (B4.2) ----------

Period = Literal["day", "week", "month", "year"]


class PeriodRange(Resp):
    kind: Period
    start: Date = Field(validation_alias=AliasChoices("start", "from"), serialization_alias="from")
    to: Date


class ScreenTime(Resp):
    total: int
    by_day: list[int]
    after_midnight_nights: int


class Protection(Resp):
    phishing_blocked: int
    malware_blocked: int
    trackers_blocked: int
    permissions_denied: int
    images_blurred: int


class EvaluatorStats(Resp):
    pages_checked: int
    blocked: int
    injection_attempts: int
    cache_hit_share: float


class Baseline(Resp):
    weeks: int
    after_midnight_nights: float
    study_min: float
    leisure_min: float
    screen_time_min: float


class Stats(Resp):
    period: PeriodRange
    days_reported: int
    screen_time_min: ScreenTime
    minutes_by_kind: dict[str, int]
    protection: Protection
    evaluator: EvaluatorStats
    counts_only: dict[str, int]
    blocks_by_category: dict[str, int]
    escalations: int
    baseline: Baseline


class DigestArea(Resp):
    area: str
    status: Literal["green", "yellow", "red"]   # red = handed off to Escalation
    change: str                                 # rendered in code, the only place numbers appear
    rule_id: str


class DigestTip(Resp):
    tip_id: str
    text: str                                   # library text in the parent's language, never model-written
    source: str


class DigestText(Resp):
    """One language's parent-facing text of a digest; `changes` follows the order of `areas`."""
    sentences: list[str]
    changes: list[str]
    tip_text: str


class Digest(Resp):
    digest_id: UUID
    period: PeriodRange
    language: Lang
    age_band: AgeBand
    areas: list[DigestArea]
    handoff_to_escalation: bool = False
    sentences: list[str]
    tip: DigestTip
    omitted_signals: list[str] = Field(default_factory=list)
    differs_from_rules: list[dict] = Field(default_factory=list)   # where the model overrode the rule suggestion
    generated_by: str
    guard_failures: list[str] = Field(default_factory=list)
    alert_ids: list[str] = Field(default_factory=list)
    ledger_entry_id: UUID | None = None
    translations: dict[str, DigestText] = Field(default_factory=dict)   # "en" and "ar-EG": UIs show their own language
