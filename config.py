"""Settings, switches and limits. Every tunable number lives here, not in the code that uses it."""

import os
from pathlib import Path
from typing import Literal, get_args

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent

# Tests set this so they never read the laptop's real settings file.
SKIP_ENV_FILE_VAR = "BOARDROOM_SKIP_ENV_FILE"

# Only the laptop has this file; on Vercel the values come from project environment variables.
if not os.getenv(SKIP_ENV_FILE_VAR):
    load_dotenv(PROJECT_ROOT / ".env.local")

# The fictional firm the proposal team works for: written once here (and once in labels.js)
# so the name appears only where it is meant to.
FIRM_NAME = "Lumen Works"
APP_NAME = "Boardroom Twin"
APP_VERSION = "0.2.0"

RunMode = Literal["auto", "full", "lite", "sample"]
DEFAULT_RUN_MODE: RunMode = "auto"

# Extras are switched on in later phases (plan section 3); all off until built.
# `risk_analyst` is core, not an extra: it stays off only until Phase 5 builds it, so handoff
# lines never name an agent that did not run.
FEATURES: dict[str, bool] = {
    "risk_analyst": True,
    "qa_reviewer": False,
    "run_details": False,
    "upload": True,
    "meeting_prep": False,
    "prototype": False,
}

# Vercel sets this to the deployed commit; it is absent on the laptop.
COMMIT_ENV_VAR = "VERCEL_GIT_COMMIT_SHA"
UNKNOWN_COMMIT = "local"

# --- Model gateway. Only names live here; values come from .env.local or Vercel. ---
LLM_BASE_URL_VAR = "LITELLM_BASE_URL"
LLM_API_KEY_VAR = "LITELLM_API_KEY"
LLM_MODEL_VAR = "LITELLM_MODEL"
LLM_MODEL_FAST_VAR = "LITELLM_MODEL_FAST"
LLM_TIMEOUT_S = 60.0
UNSET_MODEL = "unset"

# scripts/check_llm.py: small answers keep the check to a few cents. Some models count hidden
# reasoning toward this cap, so it is set above the visible answer size.
CHECK_MAX_TOKENS = 1024

# --- Model routing (plan section 3): one table. Lite mode sends every agent to the fast tier. ---
Tier = Literal["sonnet", "haiku"]
FAST_TIER: Tier = "haiku"
# Badge labels: shown only when the answering model's name contains the family word.
TIER_LABELS: dict[str, str] = {"sonnet": "Sonnet", "haiku": "Haiku"}
TIER_MODEL_VARS: dict[Tier, str] = {"sonnet": LLM_MODEL_VAR, "haiku": LLM_MODEL_FAST_VAR}
MODEL_ROUTING: dict[str, Tier] = {
    "business_analyst": "haiku",
    "solution_architect": "sonnet",
    "delivery_manager": "sonnet",
    "risk_analyst": "haiku",
    "proposal_manager": "sonnet",
    "bid_manager": "sonnet",
    "qa_reviewer": "haiku",
    "presales_lead": "haiku",
    "ux_designer": "sonnet",
    "cfo": "sonnet",
    "vp_director": "sonnet",
    "enterprise_architect": "sonnet",
    "procurement": "haiku",
    "security": "haiku",
}

# --- Answer caps (plan section 9.2). Placeholders until measured in Phases 6 and 10. ---
MAX_OUT_DEFAULT = 2500
# Both tiers bill hidden reasoning as output, so these two long answers were cut off at the
# default cap and retried; a first call with room for the whole answer avoids the retry.
MAX_OUT: dict[str, int] = {"proposal_manager": 6000, "bid_manager": 6000}
# Extra request settings per agent, passed to the gateway as they are. A board test (three
# votes per setting on one saved draft) showed lower reasoning effort with temperature 0.2 kept
# the scoring seats' spread the same and halved their billed output. It saved nothing on the
# fast tier (sign-off checks, Business Analyst), so those keep the defaults.
LOW_REASONING: dict[str, object] = {"reasoning_effort": "low", "temperature": 0.2}
CALL_OPTIONS: dict[str, dict[str, object]] = {
    "cfo": LOW_REASONING,
    "vp_director": LOW_REASONING,
    "enterprise_architect": LOW_REASONING,
}
TRUNCATION_CAP_FACTOR = 2  # a cut-off answer is retried once with this many times the cap

# --- Retries (plan section 10). ---
JSON_RETRIES = 3  # invalid JSON is retried this many times, then a safe default marked skipped
RATE_LIMIT_RETRIES = 2  # a per-minute 429 is retried at most this many times
RATE_LIMIT_BASE_WAIT_S = 2.0  # doubles on each retry, when the service names no delay
RATE_LIMIT_MAX_WAIT_S = 20.0  # the longest wait for the service's own retry delay
# A 429 that says "per day", or asks to wait longer than this, is the daily quota: never retried.
QUOTA_DELAY_S = 60.0
RATE_LIMIT_STREAK = 3  # rate limits in a row, from any steps of a run, before the shared pause
RATE_LIMIT_PAUSE_S = 5.0  # every new call of the run waits this long after such a streak
# Pacing for one run (llm/pacing.py). The free key allows 15 calls a minute; a paid key more.
CALLS_PER_MINUTE_VAR = "MODEL_CALLS_PER_MINUTE"
MAX_CALLS_PER_RUN_VAR = "MODEL_MAX_CALLS_PER_RUN"
DEFAULT_CALLS_PER_MINUTE = 12
DEFAULT_MAX_CALLS_PER_RUN = 60
# One request never runs longer than this (Vercel allows 300 s). Each call's timeout is cut to
# the time left, and a call with less than MIN_CALL_S left is not started.
REQUEST_DEADLINE_S = 240.0
MIN_CALL_S = 5.0
MODEL_ERROR_RETRIES = 1  # on the routed model, before one last try on the fast model
MODEL_ERROR_BASE_WAIT_S = 1.0
# Every retry wait gets 0 to this many seconds more, so runs that hit a limit together do not
# all retry at the same moment. A wait that would leave too little time is not started.
RETRY_JITTER_S = 1.0
MAX_TOOL_ROUNDS = 5
MAX_REPLY_PROBLEMS = 5  # shape problems named in the retry message

# --- Prices in USD per million tokens (plan section 9.1, published 27 Nov 2026). Placeholders:
# the gateway's own spend figure is the truth. ---
PRICE_PER_MTOK: dict[Tier, tuple[float, float]] = {"sonnet": (2.0, 10.0), "haiku": (0.10, 0.50)}
TOKENS_PER_MTOK = 1_000_000
COST_DECIMALS = 6
MONEY_DECIMALS = 2

# --- Tools (plan section 5). ---
OUTSIDE_CALL_TIMEOUT_S = 5.0

# --- Public tools (Phase 5): free public APIs, no key. PUBLIC_TOOLS=off turns them off (tests,
# sample mode); the run then behaves as before they existed. ---
PUBLIC_TOOLS_VAR = "PUBLIC_TOOLS"
PUBLIC_TOOL_TIMEOUT_S = 4.0
PUBLIC_TOOL_RETRIES = 1  # one more try after a failed call, then the fallback
# The most one public tool may take in all (its tries together); then its fallback answers. The
# timeout above applies to each step of one try, so this caps the whole.
PUBLIC_TOOL_BUDGET_S = 10.0
HOLIDAYS_API_URL = "https://date.nager.at/api/v3/PublicHolidays/{year}/{country}"
# Countries the holiday API covers (checked against its country list); the others use the
# holidays library, which covers all of COUNTRIES.
HOLIDAY_API_COUNTRIES = (
    "AU", "AT", "BE", "CA", "DK", "FR", "DE", "IE", "IT", "NL", "PL", "ES", "SE", "CH", "GB", "US",
)  # fmt: skip
# Calendar days looked up after the start, per working day of work (weekends and holidays).
HOLIDAY_WINDOW_FACTOR = 1.6
HOLIDAY_WINDOW_SLACK_DAYS = 30
# The public tools a run uses when PUBLIC_TOOLS is on.
PUBLIC_TOOL_NAMES = ("public_holidays", "currency_rate")
FX_API_URL = "https://api.frankfurter.dev/v1/{date}"  # the old .app address now redirects here
FX_SOURCE = "European Central Bank reference rate"
FX_RATE_DECIMALS = 4
# The local currency of each form country (ISO country code to ISO currency code).
COUNTRY_CURRENCIES: dict[str, str] = {
    "AU": "AUD", "AT": "EUR", "BE": "EUR", "CA": "CAD", "DK": "DKK", "FR": "EUR", "DE": "EUR",
    "IE": "EUR", "IT": "EUR", "NL": "EUR", "PK": "PKR", "PL": "PLN", "ES": "EUR", "SE": "SEK",
    "CH": "CHF", "AE": "AED", "GB": "GBP", "US": "USD",
}  # fmt: skip

# --- Risk & Compliance Analyst (Phase 5). Code owns the facts it may use. ---
RISK_MAX = 4  # risks kept per run, each one statement
COMPLIANCE_MAX = 2  # compliance notes kept per run, each a TO CONFIRM assumption
# The only regulation names the analyst may use, by country (ISO code). A country not listed
# gets no name: the analyst says "local data protection rules".
EU_COUNTRIES = ("AT", "BE", "DK", "FR", "DE", "IE", "IT", "NL", "PL", "ES", "SE")
REGULATIONS: dict[str, tuple[str, ...]] = {
    **{code: ("GDPR",) for code in EU_COUNTRIES},
    "GB": ("UK GDPR",),
}
LOCAL_RULES_PHRASE = "local data protection rules"
# The sample briefs' clients and countries: a form still holding one of these while the brief
# does not name it is a leftover, so the brief decides (domain/brief_facts.py).
SAMPLE_CLIENTS = ("Northwind Insurance", "Harbor Freight Logistics", "Summit Ridge Credit Union")
SAMPLE_COUNTRIES = ("Germany", "United States")
# Other ways a brief names a listed country. Short capital forms (US, UK, UAE) count only when
# written in capitals.
COUNTRY_ALIASES: dict[str, str] = {
    "USA": "United States",
    "US": "United States",
    "U.S.": "United States",
    "U.S.A.": "United States",
    "United States of America": "United States",
    "UK": "United Kingdom",
    "U.K.": "United Kingdom",
    "Great Britain": "United Kingdom",
    "Britain": "United Kingdom",
    "England": "United Kingdom",
    "UAE": "United Arab Emirates",
    "U.A.E.": "United Arab Emirates",
    "Deutschland": "Germany",
    "Holland": "Netherlands",
    "Österreich": "Austria",
    "España": "Spain",
    "Italia": "Italy",
    "Schweiz": "Switzerland",
    "Suisse": "Switzerland",
    "Sverige": "Sweden",
    "Danmark": "Denmark",
    "Polska": "Poland",
    "Belgique": "Belgium",
    "België": "Belgium",
}
WORKING_DAYS_PER_WEEK = 5
WEEKS_DECIMALS = 1

# --- Input limits (plan section 6.1, guard G2). ---
BRIEF_MAX_CHARS = 15_000
CLIENT_NAME_MAX_CHARS = 80
MAX_BLANK_LINES = 2

# --- Brief upload (plan section 6.2): the file becomes plain text in the brief box, nothing
# is kept. The file name travels in a header; the body is the file's bytes. ---
UPLOAD_MAX_BYTES = 3 * 1024 * 1024
UPLOAD_NAME_HEADER = "X-File-Name"
UPLOAD_NAME_MAX_CHARS = 255
UPLOAD_PDF_MAX_PAGES = 30
UPLOAD_MIN_TEXT_CHARS = 40
# A Word file's main text part may not unpack to more than this (a guard against zip bombs).
UPLOAD_DOCX_MAX_XML_BYTES = 20 * 1024 * 1024
UPLOAD_KINDS: dict[str, str] = {".pdf": "pdf", ".docx": "docx", ".txt": "text", ".md": "text"}
# Fixed country list for the form; the ISO code feeds the public-holidays tool in Phase 5.
COUNTRIES: dict[str, str] = {
    "Australia": "AU",
    "Austria": "AT",
    "Belgium": "BE",
    "Canada": "CA",
    "Denmark": "DK",
    "France": "FR",
    "Germany": "DE",
    "Ireland": "IE",
    "Italy": "IT",
    "Netherlands": "NL",
    "Pakistan": "PK",
    "Poland": "PL",
    "Spain": "ES",
    "Sweden": "SE",
    "Switzerland": "CH",
    "United Arab Emirates": "AE",
    "United Kingdom": "GB",
    "United States": "US",
}

# --- Real-data guard (plan section 6.1, G6). ---
CARD_MIN_DIGITS = 13
CARD_MAX_DIGITS = 19
PHONE_MIN_DIGITS = 9
PHONE_MAX_DIGITS = 15
SAFE_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "lumenworks.example")
SAFE_EMAIL_SUFFIXES = (".test", ".invalid", ".example")

# --- List caps on model answers (plan section 7.2: every list is length-capped). ---
LIST_CAP_SHORT = 6
LIST_CAP_MEDIUM = 12
LIST_CAP_LONG = 40

CURRENCY_SYMBOLS: dict[str, str] = {"USD": "$", "EUR": "€", "GBP": "£"}
DEFAULT_CURRENCY = "USD"

# --- Proposal drafting (plan sections 7.2 and 8). ---
PROPOSAL_SECTION_COUNT = 9
CLAIM_MAX_WORDS = 20
# (minimum, maximum) asked in each prompt. A reply below the minimum fails its check and is
# retried; a reply above the maximum is cut to it, like every other capped list.
SA_PARTS = (2, 5)
SA_PHASES = (1, 3)
DM_MIN_PHASES = 1
PM_TARGET_CLAIMS = (10, 24)  # live Gemini drafts held 9 to 14 claims (Phase 2 gate)
# A brief with many requirements gets room for them: up to 8 parts in the design, and the
# Proposal Writer's minimum statement count follows the requirement count (10 to 30), with the
# maximum kept that much above it. First-call output caps do not change.
MANY_REQUIREMENTS = 12
SA_PARTS_MANY = 8
PM_MIN_CLAIMS_RANGE = (10, 30)
PM_CLAIMS_HEADROOM = 6

# --- Client board (plan section 4). ---
RATING_MIN = 0.0
RATING_MAX = 10.0
SCORE_DECIMALS = 2
SEAT_MAX_OBJECTIONS = 4  # Appendix A: a scoring seat raises 0 to 4 objections
MIN_SEATS_ANSWERED = 2  # fewer seats answering stops the run with a Retry card (rule 4.4.6)

# --- Revision loop (plan section 4.6). ---
# The Revision Editor answers at most this many times per round (its first answer and one
# retry, whatever the retry is for). It was the most expensive agent of a run.
EDITOR_MAX_CALLS_PER_ROUND = 2
MAX_BID_ROUNDS = 2  # so at most 3 board votes
LITE_MAX_BID_ROUNDS = 1
# Pricing-model phrases: an objection that uses one is the firm's decision, and no statement
# or assumption may use one (the code-made contract-type statement is the only exception).
PRICING_PHRASES = (
    "fixed price",
    "fixed-price",
    "price cap",
    "capped at",
    "not-to-exceed",
    "cost ceiling",
    "time and materials",
    "time-and-materials",
)
# Schedule phrases: an objection about a locked date that uses one is a decision about the
# dates for the firm, with the options below.
SCHEDULE_PHRASES = ("go-live", "go live", "timeline", "start date", "peak", "deadline", "dates")
SCHEDULE_OPTIONS = (
    "Keep the dates",
    "Start later, after the peak",
    "Start earlier, so go-live is before the peak",
)
# Any other locked fact (team size, cost) that a seat objects to.
# A budget-period objection ("approved for this quarter only") is the client's to answer, never
# a decision: it uses one of these phrases, or a period word next to a money word.
BUDGET_PERIOD_PHRASES = (
    "budget period", "budget year", "fiscal year", "financial year", "approved funds",
    "approved budget", "this year's budget", "annual budget", "quarterly budget",
)  # fmt: skip
BUDGET_PERIOD_WORDS = ("quarter", "fiscal", "financial year", "this year", "annual")
BUDGET_MONEY_WORDS = ("budget", "funds", "funding", "disbursement", "spend")
BUDGET_PERIOD_QUESTION = "Which dates does the approved budget period cover?"
# A dates objection with no dated peak in the case file: nothing to plan around yet, so the client
# is asked, instead of offering "Start later, after the peak" as a decision.
BUSY_DATES_QUESTION = "Please confirm which dates are busiest for you."
LOCKED_OPTIONS = ("Keep as planned", f"Change the plan ({FIRM_NAME} decides)")
# The code-written title that leads the Report for each kind of decision.
DECISION_TITLES = {
    "pricing": "Choose the commercial model",
    "schedule": "Choose how to handle the dates",
    "locked": "Decide about the plan",
}
# A locked-fact decision names its subject, from the section of the locked claim.
LOCKED_SUBJECTS = {
    "team_cost": "Decide about the total cost",
    "timeline": "Decide about the timeline",
}
SIMILAR_TEXT_OVERLAP = 0.5  # share of the shorter text's content words two objections share
# Where the Bid Manager's answer to a checklist-line objection goes: our own commitments sit in
# their section, not in Assumptions. The model's section choice is ignored for these lines.
ITEM_SECTIONS = {
    "change_control": "team_cost",
    "acceptance_payment": "team_cost",
    "data_protection": "risks",
    "access_control": "risks",
    "data_rules_fit": "assumptions",
}
# Checklist lines about our own terms: the proposal can always fix them, so their items are
# kind O whatever the seat said. Only the client's own data rules can be a client item.
OWN_TERMS_ITEMS = (
    "data_protection",
    "access_control",
    "pricing_model",
    "change_control",
    "acceptance_payment",
)
# A scoring seat's client-only objection whose hint starts with one of these verbs is an
# instruction to us: kind O, unless it needs a client fact (CLIENT_FACT_PHRASES).
INSTRUCTION_VERBS = (
    "state", "set", "define", "provide", "offer", "commit", "explain", "show", "agree", "add",
    "include",
)  # fmt: skip
CLIENT_FACT_PHRASES = (
    "budget", "approval limit", "data rule", "decision date", "technical contact",
    "named contact", "a contact", "contact person", "contact name",
)  # fmt: skip
# When the Business Analyst leaves the deal size unclear, code assumes this and says so.
DEFAULT_SENIORITY = "large"
# Near-duplicate statements: after dropping these words, two statements whose word sets overlap
# at least this much (shared words / all words) are the same statement.
# Revision text that states something as already done or in place: refused, then retried once.
STATUS_PHRASES = (
    "is established",
    "are established",
    "fully integrated",
    "already",
    "in place",
    "has been implemented",
    "formally verified",
    "has been verified",
    "have been verified",
)
# Generic names a design may not use for an integration: the case file names the real systems.
GENERIC_SYSTEM_NAMES = ("existing systems", "existing system", "legacy systems", "client systems")
# A statement that promises one of our own terms carries the OUR COMMITMENT tag: something
# the firm must check before sending, not a fact the client must confirm.
COMMITMENT_PHRASES = (
    "change request",
    "change control",
    "encrypt",
    "access control",
    "role-based",
    "named people",
    "acceptance criteria",
    "acceptance and payment",
    "payment milestone",
)
DUPLICATE_STOPWORDS = ("the", "a", "an", "to", "is", "are", "be", "will")
NEAR_DUPLICATE_SIMILARITY = 0.8
# An objection that asks for one of these is answered with a commitment that names the
# deliverable and how it is handed over (DELIVERY_VERBS), never by restating the scope.
DELIVERABLE_WORDS = (
    "design", "plan", "document", "documentation", "spec", "specification", "diagram",
    "architecture", "runbook",
)  # fmt: skip
DELIVERY_VERBS = ("deliver", "provide", "hand over", "share", "submit")
# Terms an assumption may use only when the objection or the brief uses them: rules, standards
# and named regimes. Numbers and acronyms are checked the same way.
INVENTED_TERMS = (
    "regulation", "rule", "law", "act", "standard", "compliance", "certified", "certification",
    "retention", "gdpr", "hipaa", "iso", "sox", "pci", "soc", "nist",
)  # fmt: skip
# A TO CONFIRM line the Proposal Writer drafts must be grounded: at least this share of its
# content words (stems of 4+ letters) appear in the brief, the case file or this short list of
# words any question to a client may use. Otherwise it names something invented and is dropped.
DRAFT_ASSUMPTION_COVERAGE = 0.6
CLIENT_QUESTION_WORDS = (
    "client", "internal", "team", "availability", "access", "provide", "timely", "approval",
    "approve", "pilot", "staff", "sign", "confirm", "fit", "rules", "data", "applies", "flag",
    "holidays", "public", "schedule", "system", "systems", "existing",
)  # fmt: skip
# A new statement that restates an existing claim: their word stems overlap at least this much
# (shared over all), with at least RESTATED_MIN_WORDS stems in common.
RESTATED_SIMILARITY = 0.6
RESTATED_MIN_WORDS = 3
# Client items: two actions whose word sets, after dropping these words, overlap at least this
# much (shared words / all words) are one item ("Confirm the start date" and "... with the client").
CLIENT_ACTION_STOPWORDS = ("the", "a", "an", "to", "with", "client", "confirm", "please")
CLIENT_ACTION_SIMILARITY = 0.8
MAX_REQUIREMENTS = 24  # in all, after every pass; must-style requirements are kept first
FIRST_PASS_REQUIREMENTS = 10  # asked of the main and the single extra pass
# A long brief is read again in parts for requirements, on the fast tier: split at headings or
# blank lines into parts of at most CHUNK_CHARS, each asked for up to CHUNK_REQUIREMENTS.
LONG_BRIEF_CHARS = 5_000
CHUNK_CHARS = 3_500
CHUNK_REQUIREMENTS = 6
# Fewer extracted requirements than this share of the brief's requirement sentences (counted
# by code) means the list may be incomplete, and the report says so.
REQUIREMENT_SHARE = 0.6
MIN_REQUIREMENTS = 3  # fewer quoted requirements than this is a thin answer: retried once
# Characters allowed between a billing word and a contract type in the brief.
BILLING_PHRASE_WINDOW = 40
# Phrases that mark a requirement area in a brief. When the brief uses one and no requirement
# quotes that sentence, the Business Analyst is asked once more. A cue never creates a
# requirement by itself.
REQUIREMENT_CUES = (
    "stay in the eu",
    "data residency",
    "named people",
    "named users",
    "runbook",
    "documentation",
    "handover",
    "second phase",
    "later phase",
    "peak",
    "deadline",
    "cannot be extended",
    "regulation",
)  # the Business Analyst lists at most this many brief requirements
# What the Revision Editor may do for each objection kind (the id's first letter): a client
# item can only become an assumption the client confirms.
# Only a client item can become an assumption: our own items are answered in our voice.
ALLOWED_ACTIONS: dict[str, tuple[str, ...]] = {"O": ("add", "replace"), "C": ("assume",)}
# One seat's objection on the same claims, raised again in other words: the same objection when
# its words (text and hint, without these function words) share at least this share of the
# smaller word set (a token-set match).
OBJECTION_STOPWORDS = (
    "the", "a", "an", "to", "is", "are", "be", "will", "of", "in", "on", "at", "by", "our",
    "we", "with", "and", "or", "so", "that", "which", "from", "for", "this", "it", "its",
    "into", "when", "during", "no", "not", "any",
)  # fmt: skip
SAME_TARGET_SIMILARITY = 0.4
# Client-only items from different reviewers are one item when they share a claim or their
# words (text and hint) share at least this much of the smaller word set.
CLIENT_ITEM_OVERLAP = 0.4
MIN_SHARED_WORDS = 2  # two objections must share at least this many content words to merge
CONTENT_WORD_MIN = 4  # shorter words do not count when comparing objection texts
MIN_GAIN = 0.2  # a round that raises the average scoring-seat score less, and no seat, stops
RUN_COST_CAP_USD = 0.60  # soft per-run limit (plan section 9.4); the gateway budget is the hard one


def positive_int(var: str, default: int) -> int:
    """A whole number from the environment; anything else falls back to the default."""
    value = os.getenv(var, "").strip()
    return int(value) if value.isdigit() and int(value) > 0 else default


MODEL_CALLS_PER_MINUTE = positive_int(CALLS_PER_MINUTE_VAR, DEFAULT_CALLS_PER_MINUTE)
MODEL_MAX_CALLS_PER_RUN = positive_int(MAX_CALLS_PER_RUN_VAR, DEFAULT_MAX_CALLS_PER_RUN)


STATE_SECRET_VAR = "STATE_SECRET"
PASSCODE_VAR = "PASSCODE"  # set: a live run needs it; empty (the default): no passcode
PASSCODE_HEADER = "X-Passcode"


def passcode() -> str:
    return os.getenv(PASSCODE_VAR, "")


# The recorded sample run, replayed with no model call (Phase 6).
SAMPLE_RUN_PATH = PROJECT_ROOT / "data" / "sample-run.json"
# Recorded sample runs a visitor can choose from: data/samples/index.json lists them (at most
# MAX_SAMPLES), one file each. Without an index, SAMPLE_RUN_PATH is the one sample.
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"
SAMPLES_INDEX = SAMPLES_DIR / "index.json"
MAX_SAMPLES = 3
SAMPLE_ID_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SAMPLE_ID_MAX_CHARS = 40


STATE_SECRET_MIN_CHARS = 16
VERCEL_VAR = "VERCEL"  # Vercel sets it on every deployment
# Outside Vercel only: "off" leaves run states unsigned (the test suite's default).
STATE_SIGNING_VAR = "STATE_SIGNING"
# Outside Vercel only, when STATE_SECRET is not set: a fixed key, so local runs are signed and
# checked the same way as deployed ones. Never used on Vercel.
DEV_STATE_SECRET = b"local-development-key-not-for-deployment"


def on_vercel() -> bool:
    return bool(os.getenv(VERCEL_VAR, "").strip())


def configured_state_secret() -> str:
    """STATE_SECRET as set, without surrounding whitespace or quotes (read each time)."""
    value = os.getenv(STATE_SECRET_VAR, "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


def state_secret_ok() -> bool:
    """A real secret is set and long enough. Only this counts as set for the health check."""
    return len(configured_state_secret()) >= STATE_SECRET_MIN_CHARS


def state_signing_off() -> bool:
    return not on_vercel() and os.getenv(STATE_SIGNING_VAR, "").strip().lower() == "off"


def state_secret() -> bytes:
    """The key that signs the run state. It never falls back to anything generated: on Vercel
    a missing or short secret gives no key (the stages answer 503 before this is used);
    outside Vercel an unset secret uses DEV_STATE_SECRET, and STATE_SIGNING=off signs nothing."""
    if state_signing_off():
        return b""
    value = configured_state_secret()
    if on_vercel():
        return value.encode() if len(value) >= STATE_SECRET_MIN_CHARS else b""
    return value.encode() if value else DEV_STATE_SECRET


def public_tools_on() -> bool:
    """Network tools run unless PUBLIC_TOOLS is "off" (read at call time, so tests can switch)."""
    return os.getenv(PUBLIC_TOOLS_VAR, "on").strip().lower() != "off"


def run_mode() -> RunMode:
    """Read RUN_MODE; an unknown value falls back to the default instead of failing the app."""
    value = os.getenv("RUN_MODE", DEFAULT_RUN_MODE).strip().lower()
    return value if value in get_args(RunMode) else DEFAULT_RUN_MODE


def deployed_commit() -> str:
    return os.getenv(COMMIT_ENV_VAR) or UNKNOWN_COMMIT


def model_for_tier(tier: Tier) -> str:
    return os.getenv(TIER_MODEL_VARS[tier]) or UNSET_MODEL


def max_out(agent_id: str) -> int:
    return MAX_OUT.get(agent_id, MAX_OUT_DEFAULT)


def call_options(agent_id: str) -> dict[str, object]:
    return dict(CALL_OPTIONS.get(agent_id, {}))
