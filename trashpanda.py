#!/usr/bin/env python3
"""
TrashPanda v0.1 — search data poisoner (cheapskate persona edition)

Drives your REAL daily-driver Brave via tab spawning (`brave "URL"`), so the
garbage searches land on your genuine browser fingerprint and advertising ID.
No Selenium, no CDP, no automation flags — the tabs look like you, clicking
like you, from your machine.

Fair-use limits baked in: pauses between actions, capped tabs/session, capped
sessions/day. It's noisy by design but polite about it.

Usage:
    ./trashpanda.py                # run a cheapskate session (opens tabs!)
    ./trashpanda.py --dry-run      # print the plan, open nothing
    ./trashpanda.py --sessions 5    # override session count
    ./trashpanda.py --personality cheapskate
    ./trashpanda.py --forever     # run every day, hibernate overnight
    ./trashpanda.py --browser firefox   # pick a specific browser
    ./trashpanda.py --stats       # show lifetime dashboard, run nothing
"""

import argparse
import json
import re
from collections import deque
import os
import random
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------

STATE_DIR = Path.home() / ".local" / "state" / "trashpanda"
STATE_FILE = STATE_DIR / "history.json"

# How many tabs TrashPanda may leave open before pausing for manual cleanup.
TAB_BUDGET = 12

MAX_TABS_PER_SESSION = 14
DEFAULT_SESSIONS_PER_DAY = 3

# Pause between tab spawns, in seconds (randomized per action).
PAUSE_RANGE_SEC = (35, 220)

# Awake hours: sessions only run, pause, or nap inside this window. Matches a
# retiree's rhythm so nothing fires while a real human would be asleep.
AWAKE_START_HOUR = 7
AWAKE_END_HOUR = 22

# ============================================================================
# Generative cheapskate vocabulary
#
# Sentence PATTERNS expand against word-list SLOTS. Slots use {curly}
# placeholders resolved from LEXICON below, so the same pattern yields a
# near-infinite variety of concrete queries rather than recycling 30 strings.
# ============================================================================

# --- slot word lists --------------------------------------------------------

STORES = ['walmart', 'costco', 'dollar general', 'aldi', "sam's club", 'home depot', 'lowes', 'target', 'kroger', 'publix', 'walgreens', 'cvs', 'family dollar', 'big lots', 'ross', 'dollar tree', 'menards', 'tractor supply', 'ikea']

ITEMS = ['socks', 'towels', 'laundry detergent', 'dish soap', 'toilet paper', 'paper towels', 'trash bags', 'light bulbs', 'batteries aa', 'flashlight', 'extension cord', 'garden hose', 'duct tape', 'super glue', 'wd-40', 'motor oil', 'air filter', 'wiper blades', 'car battery', 'toothpaste', 'deodorant', 'shampoo', 'razor refills', 'printer paper', 'pens', 'notebooks', 'coffee', 'instant oatmeal', 'rice 25 lb bag', 'flour', 'sugar', 'canned beans', 'spam', 'kraft mac and cheese', 'hot dogs', 'bread', 'eggs', 'milk', 'flip flops', 'work gloves', 'screwdriver set', 'tape measure']

# Generic store modifier phrases
STORE_QUALIFIERS = [
    "near me", "close by", "in my area", "around here",
    "that's open late", "with a rewards card", "on my route home",
    "this weekend", "tomorrow morning", "on a sunday",
]

# How to hunt the deal
DEAL_METHODS = [
    "coupon", "promo code", "markdown", "clearance rack", "weekly ad",
    "loyalty price", "app deal", "doorbuster", "rain check",
    "manager special", "flash sale", "bundle deal", " rebate",
    "cash-back offer", "in-store pickup discount", "price match",
]

# Percent-off ranges
DISCOUNT_LEVELS = [
    "10", "15", "20", "25", "30", "40", "50", "60", "70", "75", "80", "90",
]

# Where bargain-hunters gossip
COMMUNITIES = [
    "reddit", "slickdeals", "facebook marketplace", "nextdoor", "krazy "
    "coupon lady", "the krazy coupon lady blog", "retailmenot forums",
    "dealnews", "bradsdeals", "groupon reviews", "fatwallet",
    "slickdeals frontpage",
]

# Qualities to inspect before buying
QUALITY_CONCERNS = [
    "worth it", "worth the money", "safe to buy", "good quality",
    "lasting", "legit", "a scam", "made cheap", "made overseas",
    "comfortable", "easy to clean", "waterproof", "energy efficient",
    "quiet", "durable", "holding up well", "still working after years",
]

# Things that go wrong and must be checked
FAILURE_MODES = [
    "breaks after a month", "leaks", "won't stay lit", "burns out fast",
    "doesn't fit standard sizes", "stops working in winter",
    "runs loud", "smells plastic-y", "peels apart", "loses suction",
    "dies quickly", "rips at the seam", "fogs up", "rusts",
]

# Second-hand channels
USED_CHANNELS = [
    "used on facebook marketplace", "used on craigslist", "at a thrift store",
    "at goodwill", "at an estate sale", "at a garage sale", "rented",
    "at a pawn shop", "refurbished", "open-box", "from a liquidation store",
    "at a church rummage sale", "on offerup",
]

# Units that appear in bulk-buy queries
BULK_UNITS = [
    "25 lb bag", "case of 24", "bulk pack", "family size", "2-pack",
    "gallon jug", "5 lb bag", "12-count box", "half gallon", "twin pack",
]

# Timing keywords (weeks, seasons, sale events)
TIMING_KEYWORDS = [
    "this weekend", "this week", "next week", "before thanksgiving",
    "after christmas", "memorial day", "labor day", "4th of july",
    "black friday", "cyber monday", "back to school", "tax free weekend",
    "end of summer", "start of winter", "presidents day",
]

# Product categories that pair with items for department-style queries
ITEM_CATEGORIES = [
    "groceries", "household goods", "hardware", "electronics", "toiletries",
    "pet supplies", "garden stuff", "auto parts", "office supplies",
    "cleaning supplies", "clothing", "kitchen stuff", "camping gear",
    "sports equipment", "baby stuff", "school supplies",
]

# Where the shopper is willing to go to save a buck
VENUES = [
    "dollar store", "dollar general", "aldi", "big lots", " walmart",
    "target", "costco", "sam's club", "military commissary",
    "farmers market", "meat market", "bakery outlet", "scratch and dent "
    "store", "salvation army", "pawn shop", "liquidation warehouse",
    "restaurant supply store",
]

# --- sentence patterns ------------------------------------------------------
#
# Each pattern mixes 1-3 slots. Patterns are grouped by "flavor" so a session
# draws a natural mix of deal-hunting styles rather than 8 coupon-code
# variants in a row. Combinatorially this yields millions of distinct queries;
# a recency guard prevents exact repeats within the recent past.

PATTERNS = [
    # -- store + deal-method explorations --
    "{store} {deal_method} that actually works",
    "does {store} have a {deal_method} this week",
    "{store} {deal_method} {discount_level} percent off",
    "how to stack {deal_method} at {store}",
    "is the {store} {deal_method} legit or a trap",
    "{store} {deal_method} {timing_keyword}",
    "best day to find {deal_method} at {store}",

    # -- item deal-hunting --
    "cheapest {item} near me right now",
    "{item} {deal_method} {timing_keyword} near me",
    "where to get {item} half price {timing_keyword}",
    "{item} {discount_level} percent off at {store}",
    "is {item} ever on sale at {store}",
    "when does {store} mark down {item}",
    "{item} clearance {store_qualifier}",

    # -- bulk buying --
    "{item} {bulk_unit} best price",
    "is the {store} {item} {bulk_unit} cheaper than singles",
    "split a {item} {bulk_unit} with neighbor reddit",

    # -- second-hand and reuse --
    "buy {item} {used_channel}",
    "{item} refurbished vs new worth it",
    "goodwill {item} {quality_concern}",
    "{item} resale value {used_channel}",

    # -- investigation of quality / scams --
    "is {item} {quality_concern}",
    "{item} {failure_mode} reddit",
    "{item} brand comparison {quality_concern}",
    "{store} brand {item} {quality_concern}",
    "{item} warranty claim experience {community}",

    # -- community / forum flavors --
    "best {item} deals {community}",
    "{item} markdown schedule {community}",
    "anyone found {item} cheap at {venue}",
    "{item} haul {community} {timing_keyword}",
    "extreme couponing {item} beginners guide {community}",
    "{community} thread {item} {deal_method}",

    # -- logistics / patterns of the bargain hunter --
    "what time does {store} open {store_qualifier}",
    "does {store} do price match on {item}",
    "{store} rain check policy {item}",
    "{store} weekly ad {item} {timing_keyword}",
    "{store} app {deal_method} vs paper",
    "{store} membership worth it for {item}",
    "{store} senior discount day {store_qualifier}",
    "gas stations near {store} with cheapest fuel",
    "free {item} giveaways {store_qualifier}",
    "{item} rebate {store} no receipt",
    "return {item} to {store} without receipt policy",
    "rent to own {item} total cost {quality_concern}",
    "{item} liquidation pallet {venue}",
    "{item} surplus auction {timing_keyword}",
    "price error {item} {store} {community}",
    "{item} coupon {store} printable {timing_keyword}",
    "{item} printable coupon {discount_level} percent {store}",
    "{store} gift card discount {discount_level} percent",
    "{item} bulk buying club {store_qualifier}",
    "{item} wholesale club membership worth it",
    "{item} price history {community}",
    "{item} going out of stock {store} {timing_keyword}",
    "{item} discontinued {store} {community}",
    "{item} seasonal clearance {timing_keyword} {store_qualifier}",
    "yard sale {item} {store_qualifier} {timing_keyword}",
    "estate sale {item} {store_qualifier}",
    "thrift store {item} {quality_concern} {store_qualifier}",
    "swap meet {item} {quality_concern}",
    "auction {item} {venue} {timing_keyword}",
    "unclaimed freight {item} {store_qualifier}",
    "scratch and dent {item} {store} {quality_concern}",
    "{item} overstock {store_qualifier}",
    "craigslist {item} {quality_concern}",
    "offerup {item} {quality_concern}",
    "facebook marketplace {item} {quality_concern}",
    "nextdoor giveaway {item} {store_qualifier}",
    "freecycle {item} {community}",
    "{item} repair vs replace cost {community}",
    "diy fix {item} {failure_mode} youtube",
    "is {item} cheaper to make than buy",
    "diy {item} substitute {community}",
    "{item} homemade version cost comparison",
    "alditools {item} price tracker",
    "{item} unit price calculator {community}",
    "{item} price per ounce {store}",
    "{item} cheapest brand at {store}",
    "{item} store brand vs name brand {quality_concern}",
    "off brand {item} {quality_concern}",
    "generic {item} vs name brand {community}",
    "{item} taste test store brand {community}",
    "{item} blind taste test name brand",
    "which {item} brand lasts longest {community}",
    "{item} recommended by {community}",
    "{item} reviewed by {community} {quality_concern}",
    "{item} {community} honest review",
    "avoid {item} brand {community}",
    "worst {item} brand {community} {failure_mode}",
]

# --- lexicon resolver -------------------------------------------------------

LEXICON = {
    "store": STORES,
    "item": ITEMS,
    "store_qualifier": STORE_QUALIFIERS,
    "deal_method": DEAL_METHODS,
    "discount_level": DISCOUNT_LEVELS,
    "community": COMMUNITIES,
    "quality_concern": QUALITY_CONCERNS,
    "failure_mode": FAILURE_MODES,
    "used_channel": USED_CHANNELS,
    "bulk_unit": BULK_UNITS,
    "timing_keyword": TIMING_KEYWORDS,
    "item_category": ITEM_CATEGORIES,
    "venue": VENUES,
}

# Flavors used to bias pattern selection so sessions mix styles.
PATTERN_FLAVORS = {
    "deal_hunt": slice(0, 7),        # store + deal-method explorations
    "item_deal": slice(7, 14),       # item deal-hunting
    "bulk": slice(14, 17),           # bulk buying
    "used": slice(17, 21),           # second-hand and reuse
    "quality": slice(21, 26),        # quality / scam investigation
    "community": slice(26, 32),      # community / forum flavors
    "logistics": slice(32, 44),      # bargain-hunter logistics
    "liquidation": slice(44, 64),    # liquidation, clearance, estate sales
    "resale_apps": slice(64, 70),    # craigslist/offerup/marketplace
    "diy": slice(70, 74),            # repair / DIY substitutes
    "price_math": slice(74, 79),     # unit price math
    "brand_skeptic": slice(79, 89),  # brand skepticism / reviews
}

assert sum(s.stop - s.start for s in PATTERN_FLAVORS.values()) == len(PATTERNS), \
    "flavor slices must tile PATTERNS exactly"

# Bonus vocab for browse intents (kept dynamic, not fixed strings)
BROWSE_INTENTS_TEMPLATES = [
    "browse {site_kind} listings for {item}",
    "scan {site_kind} for {deal_method} threads",
    "open 2-3 {site_kind} results mentioning {item}",
    "check {site_kind} {item} clearance section",
    "read a {community} thread about {item} deals",
    "visit {store} weekly-ad page to compare",
    "peek at {site_kind} for {timing_keyword} deals",
]

SITE_KINDS = [
    "coupon aggregator", "deal forum", "thrift store", "marketplace app",
    "grocery app", "flash-sale site", "clearance section", "rebate app",
    "weekly ad", "auction site", "liquidation warehouse", "swap page",
]


# Recency guard: never emit a query seen in the last RECENT_WINDOW queries.
RECENT_WINDOW = 500
MAX_EXPANSION_ATTEMPTS = 40

# Personality registry kept for CLI compatibility; cheapskate uses the
# shared LEXICON with no overrides.
PERSONALITIES = {"cheapskate": {}}


def pick_weighted_flavor():
    """Draw a flavor at random with weights favoring mainstream hunts."""
    weights = {
        "deal_hunt": 15,
        "item_deal": 20,
        "bulk": 8,
        "used": 10,
        "quality": 8,
        "community": 7,
        "logistics": 10,
        "liquidation": 6,
        "resale_apps": 8,
        "diy": 4,
        "price_math": 4,
        "brand_skeptic": 6,
    }
    flavors, w = zip(*weights.items())
    return random.choices(flavors, weights=w)[0]


def expand_slots(pattern, spec):
    """Replace {slot} tokens in `pattern` with random lexicon picks."""
    def resolve(m):
        slot = m.group(1)
        if slot == "site_kind":
            return random.choice(SITE_KINDS)
        return random.choice(spec.get(slot, LEXICON[slot]))

    out = pattern
    while True:
        new = re.sub(r"\{(\w+)\}", resolve, out)
        if new == out:
            return new
        out = new
# Coupon aggregators & deal blogs to pick from on the browse wave.
COUPON_SITES = [
    "https://www.retailmenot.com/",
    "https://couponfollow.com/",
    "https://www.coupons.com/",
    "https://slickdeals.net/",
    "https://www.dealdetective.com/",
    "https://www.groupon.com/",
    "https://www.bradsdeals.com/",
    "https://www.couponcabin.com/",
]


def engine_home(engine):
    return {
        "google": "https://www.google.com/search?q=",
        "bing": "https://www.bing.com/search?q=",
        "duckduckgo": "https://duckduckgo.com/?q=",
    }[engine]


def search_url(engine, query):
    return f"{engine_home(engine)}{query.replace(' ', '+')}"


def pick_engine():
    # Weight toward Google/Bing since those feed the biggest broker pipes;
    # occasional DDG so it's not a perfect monoculture.
    return random.choices(
        ["google", "bing", "duckduckgo"],
        weights=[5, 3, 1],
    )[0]


# ----------------------------------------------------------------------------
# Persona search generator
# ----------------------------------------------------------------------------

class PersonaSession:
    """Builds a session of generative queries + browse intents.

    Queries are assembled from PATTERNS x LEXICON with a recency guard so
    daily --forever runs never repeat an exact query within RECENT_WINDOW.
    """

    def __init__(self, name, spec, count, recent=None):
        self.name = name
        self.spec = spec if spec is not None else {}
        self.count = count
        self.recent = recent if recent is not None else deque(maxlen=RECENT_WINDOW)

    def generate_query(self):
        """Pick a pattern by weighted flavor, expand slots, avoid recent repeats."""
        query = None
        for _ in range(MAX_EXPANSION_ATTEMPTS):
            flavor = pick_weighted_flavor()
            pattern = random.choice(list(PATTERNS[PATTERN_FLAVORS[flavor]]))
            query = expand_slots(pattern, self.spec)
            query = re.sub(r"\s+", " ", query).strip()
            if query.lower() not in self.recent:
                return query
        # Fallback: vanishingly rare collision — accept rather than loop.
        return query

    def generate(self):
        """
        Returns a list of action dicts:
          {"type": "search", "engine": ..., "query": ..., "url": ...}
          {"type": "browse",  "intent": ..., "url": ...}
        """
        actions = []
        for _ in range(self.count):
            query = self.generate_query()
            self.recent.append(query.lower())
            engine = pick_engine()
            actions.append({
                "type": "search",
                "engine": engine,
                "query": query,
                "url": search_url(engine, query),
            })

        # Browse wave: after searches, wander into coupon land with
        # generative intents instead of five fixed strings.
        n_browse = max(2, self.count // 3)
        for _ in range(n_browse):
            intent = expand_slots(random.choice(BROWSE_INTENTS_TEMPLATES), self.spec)
            intent = re.sub(r"\s+", " ", intent).strip()
            actions.append({
                "type": "browse",
                "intent": intent,
                "url": random.choice(COUPON_SITES),
            })

        random.shuffle(actions)
        return actions


# ----------------------------------------------------------------------------
# State / stats
# ----------------------------------------------------------------------------

class Stats:
    """Persistent counters so the dashboard can show lifetime totals."""

    def __init__(self, path):
        self.path = path
        self.data = {
            "queries_total": 0,
            "searches_by_engine": {"google": 0, "bing": 0, "duckduckgo": 0},
            "browse_visits": 0,
            "sessions": 0,
            "tabs_opened": 0,
            "first_run": None,
            "last_run": 0,
            "recent_queries": [],
        }
        self.recent = deque(maxlen=RECENT_WINDOW)
        self.load()

    def load(self):
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text()))
            except (json.JSONDecodeError, OSError):
                pass  # corrupt state -> start fresh, not a crash
        self.recent.clear()
        for q in self.data.get("recent_queries", [])[-RECENT_WINDOW:]:
            self.recent.append(q)

    def save(self):
        self.data["recent_queries"] = list(self.recent)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2))

    def record_action(self, action):
        if action["type"] == "search":
            self.data["queries_total"] += 1
            self.data["searches_by_engine"][action["engine"]] += 1
        else:
            self.data["browse_visits"] += 1
        self.data["tabs_opened"] += 1

    def record_session(self, n_actions):
        self.data["sessions"] += 1
        now = datetime.now().isoformat(timespec="seconds")
        if not self.data["first_run"]:
            self.data["first_run"] = now
        self.data["last_run"] = now
        self.data["last_session_actions"] = n_actions


def render_dashboard(stats, session_plan, idx, tab_count, dry=False,
                     stats_only=False):
    """Text dashboard redrawn after every action."""
    term_width = 72
    line = "=" * term_width

    label = "PLANNED" if dry else "LIVE"
    print("\n" + line)
    if stats_only:
        print(f" TRASHPANDA — lifetime totals  |  personality: cheapskate")
    else:
        print(f" TRASHPANDA — session {stats.data['sessions'] + 1} {'DRY-RUN' if dry else label}")
        print(f" personality : cheapskate")
        print(f" action {idx:>2} / {len(session_plan)}  |  session tabs: {tab_count}/{MAX_TABS_PER_SESSION}")
    print(line)
    d = stats.data
    print(f" lifetime queries : {d['queries_total']:>7,}")
    weighted = sum(d["searches_by_engine"].values()) or 1
    for eng in ("google", "bing", "duckduckgo"):
        pct = 100 * d["searches_by_engine"][eng] / weighted
        filled = int(pct / 10)
        print(f"   {eng:<13}: {d['searches_by_engine'][eng]:>7,}  [{'#'*filled}{'.'*(10-filled)}] {pct:4.0f}%")
    print(f" browse visits    : {d['browse_visits']:>7,}")
    print(f" sessions run     : {d['sessions']:>7,}")
    print(f" tabs opened (all): {d['tabs_opened']:>7,}")
    if d.get("first_run"):
        print(f" first run        : {d['first_run']}")
        print(f" last run         : {d['last_run']}")
    print(line)


def render_action(action, num):
    if action["type"] == "search":
        print(f"  [{num}] SEARCH ({action['engine']}): {action['query']}")
    else:
        print(f"  [{num}] BROWSE: {action['url']}")
        print(f"      (goal: {action['intent']})")


# ----------------------------------------------------------------------------
# Browser driver
# ----------------------------------------------------------------------------

# ----------------------------------------------------------------------------
# Browser discovery: honor the OS default first, then the usual suspects
# (Chrome, Brave, Safari, Edge, Firefox) and assume everything else is a
# derivative whose binary name contains one of those stems.
# ----------------------------------------------------------------------------

KNOWN_STEMS = ("brave", "chrome", "chromium", "edge", "msedge", "firefox",
               "safari", "vivaldi", "opera", "epiphany", "falkon", "iridium",
               "librewolf", "waterfox", "ungoogled", "arc")

CANDIDATE_NAMES = [
    "brave", "brave-browser", "brave-browser-stable", "com.brave.Browser",
    "brave-origin",                    # AUR Brave Origin
    "google-chrome", "google-chrome-stable", "chrome", "com.google.Chrome",
    "chromium", "chromium-browser", "org.chromium.Chromium",
    "microsoft-edge", "microsoft-edge-stable", "com.microsoft.Edge",
    "firefox", "vivaldi", "vivaldi-stable", "opera", "epiphany",
]

MAC_APPS = [
    ("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser", "Brave"),
    ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "Chrome"),
    ("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "Edge"),
    ("/Applications/Chromium.app/Contents/MacOS/Chromium", "Chromium"),
    ("/Applications/Firefox.app/Contents/MacOS/firefox", "Firefox"),
    ("/Applications/Vivaldi.app/Contents/MacOS/Vivaldi", "Vivaldi"),
    ("/Applications/Opera.app/Contents/MacOS/Opera", "Opera"),
    ("/Applications/Safari.app/Contents/MacOS/Safari", "Safari"),
]

WIN_BROWSERS = [
    (r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe", "Brave"),
    (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "Chrome"),
    (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "Edge"),
    (r"C:\Program Files\Mozilla Firefox\firefox.exe", "Firefox"),
]

# Last-resort derivative scan: skip helper binaries that merely share a stem.
HELPER_NAMES = ("sandbox", "crashpad", "crash", "helper", "shell", "daemon",
                "dbus", "gpu", "renderer", "utility")


def _derivative_scan():
    """Find executables in bin dirs whose names contain a known stem."""
    for d in ("/usr/bin", "/usr/local/bin", "/opt/bin"):
        try:
            entries = sorted(os.listdir(d))
        except OSError:
            continue
        for entry in entries:
            low = entry.lower()
            if any(stem in low for stem in KNOWN_STEMS) and \
               not any(h in low for h in HELPER_NAMES):
                p = os.path.join(d, entry)
                if os.path.isfile(p) and os.access(p, os.X_OK):
                    return p
    return None


# Binaries that are themselves generic URL launchers rather than browsers.
# Resolving the desktop default to one of these causes handoff loops (e.g.
# Omarchy's omarchy-browser.desktop Exec= points back at its own wrapper).
WRAPPER_LAUNCHERS = ("omarchy-launch-browser", "xdg-open", "xdg-www",
                     "gio", "kde-open", "gnome-open", "wiki-login")


def _xdg_default_browser():
    """Linux: resolve the desktop environment's default browser to a binary."""
    if shutil.which("xdg-settings") is None:
        return None
    try:
        out = subprocess.run(["xdg-settings", "get", "default-web-browser"],
                             capture_output=True, text=True, timeout=5)
        desktop_id = out.stdout.strip()
        if not desktop_id:
            return None
        # Fast path: desktop id maps to a PATH binary ("brave-origin.desktop")
        stem = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
        w = shutil.which(stem) or shutil.which(stem.lower())
        if w:
            return None if w in WRAPPER_LAUNCHERS else w
        # Otherwise read Exec= out of the .desktop file
        import shlex
        for d in (Path.home() / ".local" / "share" / "applications",
                  Path("/usr/local/share/applications"),
                  Path("/usr/share/applications")):
            f = d / desktop_id
            if not f.exists():
                continue
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("Exec="):
                    for tok in shlex.split(line[5:].strip()):
                        if "%" in tok:
                            continue
                        # A wrapper pointing back at a generic launcher (or at
                        # itself) would swallow the URL — reject and fall
                        # through to the candidate scan instead.
                        base = os.path.basename(tok)
                        if base in WRAPPER_LAUNCHERS:
                            return None
                        if "/" in tok:
                            return tok if os.path.exists(tok) else None
                        w = shutil.which(tok)
                        if w:
                            return w
                    break
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None


def _win_default_browser_name():
    """Windows: read the UserChoice ProgId for the http association."""
    try:
        out = subprocess.run(
            ["reg", "query",
             r"HKCU\Software\Microsoft\Windows\Shell\Associations"
             r"\UrlAssociations\http\UserChoice", "/v", "ProgId"],
            capture_output=True, text=True, timeout=5)
        m = re.search(r"ProgId\s+REG_SZ\s+(\S+)", out.stdout)
        if not m:
            return None
        pid = m.group(1).lower()
        for stem, pretty in (("chrome", "Chrome"), ("brave", "Brave"),
                             ("edge", "Edge"), ("firefox", "Firefox"),
                             ("opera", "Opera"), ("vivaldi", "Vivaldi")):
            if stem in pid:
                return pretty
        return m.group(1).replace("HTML", "")
    except (OSError, subprocess.TimeoutExpired):
        return None


def find_browser(preferred=None):
    """Resolve a browser to drive.

    Returns (kind, payload, label) or None. Kinds:
      bin          -> spawn [payload, url]
      mac_open     -> spawn ["open", url]      (macOS default browser)
      mac_open_app -> spawn ["open", "-a", payload, url]
      win_start    -> os.startfile(url)        (Windows default browser)
      xdg_open     -> spawn ["xdg-open", url]  (Linux fallback)
    """
    if preferred and preferred != "default":
        if os.path.sep in preferred:
            if os.path.exists(preferred):
                return ("bin", preferred, f"{Path(preferred).stem} [requested]")
            print(f"!! browser path {preferred!r} does not exist")
            return None
        w = shutil.which(preferred)
        if w:
            return ("bin", w, f"{Path(w).stem} [requested]")
        if sys.platform == "darwin":
            # open -a accepts app names like "Safari" or "Brave Browser"
            return ("mac_open_app", preferred, f"{preferred} [requested via open -a]")
        print(f"!! browser {preferred!r} not found on PATH")
        return None

    # 1. Whatever the OS itself considers the default browser.
    if sys.platform == "darwin":
        return ("mac_open", None, "macOS default browser [os default]")
    if os.name == "nt":
        name = _win_default_browser_name() or "Windows default browser"
        return ("win_start", None, f"{name} [os default]")

    # 2. Linux: desktop-environment default via xdg-settings.
    b = _xdg_default_browser()
    if b:
        return ("bin", b, f"{Path(b).stem} [xdg default]")

    # 3. Candidate scan: the usual suspects on PATH.
    for name in CANDIDATE_NAMES:
        w = shutil.which(name)
        if w:
            return ("bin", w, f"{Path(w).stem} [candidate]")

    # 4. Known absolute paths (macOS app bundles, Windows Program Files).
    for path, label in MAC_APPS:
        if os.path.exists(path):
            return ("bin", path, f"{label} [app bundle]")
    for path, label in WIN_BROWSERS:
        if os.path.exists(path):
            return ("bin", path, f"{label} [program files]")

    # 5. Assume everything else is a derivative: stem-match bin directories.
    b = _derivative_scan()
    if b:
        return ("bin", b, f"{Path(b).stem} [derivative]")

    # 6. Generic OS launcher as a final fallback.
    if shutil.which("xdg-open"):
        return ("xdg_open", None, "system default [xdg-open]")
    return None


def open_tab(browser, url):
    """Spawn a new tab in the user's running browser. Non-fatal if it fails."""
    kind, payload = browser[0], browser[1]
    try:
        if kind == "bin":
            subprocess.Popen([payload, url], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        elif kind == "mac_open":
            subprocess.Popen(["open", url], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        elif kind == "mac_open_app":
            subprocess.Popen(["open", "-a", payload, url],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        elif kind == "win_start":
            os.startfile(url)  # noqa: attribute exists on Windows only
        elif kind == "xdg_open":
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def spawn_with_pause(browser, url, action_desc):
    pause = random.uniform(*PAUSE_RANGE_SEC)
    print(f"      next action in {pause:.0f}s ...", flush=True)
    try:
        paused_sleep(pause)
    except KeyboardInterrupt:
        print("\n  interrupted — exiting cleanly.")
        return False
    ok = open_tab(browser, url)
    if ok:
        print(f"      -> tab opened: {action_desc}", flush=True)
    else:
        print(f"      !! failed to open tab (is the browser running?)", flush=True)
    return ok or True  # keep going even on one failure


# ----------------------------------------------------------------------------
# Awake-hours guard: never sleep, browse, or spawn tabs between
# AWAKE_END_HOUR and AWAKE_START_HOUR. Long sleeps become hibernation.
# ----------------------------------------------------------------------------

def awake_hour(dt):
    """True if local time `dt` falls inside TrashPanda's awake hours."""
    return AWAKE_START_HOUR <= dt.hour < AWAKE_END_HOUR


def _dt_now():
    return datetime.now()


def _minutes_until(dt, hour, minute=0):
    """Minutes from now until the next occurrence of dt.date()'s hour:minute."""
    target = dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= dt:
        target += timedelta(days=1)
    return int((target - dt).total_seconds() // 60) + 1


def hibernate_until_awake(verbose=True):
    """Block until AWAKE_START_HOUR if it's currently outside awake hours."""
    now = _dt_now()
    if awake_hour(now):
        return
    mins = _minutes_until(now, AWAKE_START_HOUR)
    if verbose:
        print(f"  [zzz] outside awake hours "
              f"({AWAKE_START_HOUR:02d}:00-{AWAKE_END_HOUR:02d}:00) — "
              f"hibernating {mins} min until {AWAKE_START_HOUR:02d}:00",
              flush=True)
    try:
        time.sleep(mins * 60)
    except KeyboardInterrupt:
        print("  [zzz] interrupted — exiting before awake hours.")
        sys.exit(0)


def paused_sleep(seconds, verbose=False):
    """Sleep up to `seconds` but never spill into outside-awake-hours time.
    Truncates at the AWAKE_END_HOUR boundary if a pause would cross it."""
    now = _dt_now()
    if not awake_hour(now):
        hibernate_until_awake(verbose=True)
        now = _dt_now()
    if awake_hour(now) and now.hour == AWAKE_END_HOUR - 1:
        mins_left = _minutes_until(now, AWAKE_END_HOUR)
        if seconds > mins_left * 60:
            if verbose:
                print(f"  [zzz] pause truncated at {AWAKE_END_HOUR:02d}:00 "
                      f"curfew")
        seconds = min(seconds, mins_left * 60)
    time.sleep(seconds)


def nap_truncated(minutes, verbose=True):
    """Session nap. Always ends by the AWAKE_END_HOUR curfew."""
    now = _dt_now()
    if awake_hour(now) and now.hour == AWAKE_END_HOUR - 1:
        mins_left = _minutes_until(now, AWAKE_END_HOUR)
        if minutes > mins_left:
            if verbose:
                print(f"  [zzz] nap shortened to {mins_left} min — curfew at "
                      f"{AWAKE_END_HOUR:02d}:00")
        minutes = min(minutes, mins_left)
    if verbose:
        print(f"  napping {minutes} min...")
    try:
        time.sleep(minutes * 60)
    except KeyboardInterrupt:
        print("  napping interrupted — done for today.")
        sys.exit(0)


# ----------------------------------------------------------------------------
# Main loop
# ----------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="TrashPanda — cheapskate search poisoner")
    ap.add_argument("--personality", default="cheapskate",
                    choices=list(PERSONALITIES))
    ap.add_argument("--actions", type=int, default=None,
                    help="actions per session (default: random 5-8)")
    ap.add_argument("--sessions", type=int, default=None,
                    help="sessions to queue today")
    ap.add_argument("--dry-run", action="store_true",
                    help="show the plan; open no tabs; save no state")
    ap.add_argument("--engine", default=None,
                    choices=["google", "bing", "duckduckgo"],
                    help="lock all searches to one engine")
    ap.add_argument("--stats", action="store_true",
                    help="print the lifetime dashboard and exit")
    ap.add_argument("--browser", default=None,
                    help="browser binary/name to drive (default: the OS default browser)")
    ap.add_argument("--forever", action="store_true",
                    help="run day cycles indefinitely, hibernating overnight")
    ap.add_argument("--fast", action="store_true",
                    help="shorter pauses (testing only; less human)")
    args = ap.parse_args()

    if args.forever and args.dry_run:
        print("!! --forever + --dry-run would print plans until the heat "
              "death of the universe. Pick one.")
        sys.exit(1)

    if args.stats:
        print("=" * 72)
        print(" TRASHPANDA v0.5 — lifetime dashboard")
        print("=" * 72)
        print(f" state file : {STATE_FILE}")
        render_dashboard(Stats(STATE_FILE), [], 0, 0, dry=False, stats_only=True)
        sys.exit(0)

    global PAUSE_RANGE_SEC
    if args.fast:
        PAUSE_RANGE_SEC = (2, 6)

    spec = PERSONALITIES[args.personality]
    stats = Stats(STATE_FILE)
    dry = args.dry_run

    n_actions = args.actions if args.actions is not None else random.randint(5, 8)
    sessions_today = args.sessions if args.sessions is not None else DEFAULT_SESSIONS_PER_DAY

    print("=" * 72)
    print(" TRASHPANDA v0.5 — turning your ad profile into yard-sale confetti")
    print("=" * 72)
    print(f" state file : {STATE_FILE}")

    preferred = args.browser or os.environ.get("TRASHPANDA_BROWSER")
    browser = find_browser(preferred)
    if browser:
        suffix = "  (dry run — nothing will open)" if dry else ""
        print(f" browser    : {browser[2]}{suffix}")
    elif not dry:
        print("!! Could not find a browser. Install one, pass --browser NAME,")
        print("   or set TRASHPANDA_BROWSER, then retry.")
        sys.exit(1)

    # Days then sessions: bursts separated by long naps. Naps are where the
    # profile looks like a person with errands, not a daemon. In --forever
    # mode the day cycle repeats indefinitely, hibernating overnight.
    day = 0
    while True:
        day += 1
        if day > 1:
            print(f"\n=== day {day} ===", flush=True)

        for sess in range(1, sessions_today + 1):
            if not dry:
                hibernate_until_awake(verbose=True)

            print(f"\n>>> session {sess}/{sessions_today} "
                  f"({n_actions} searches + browse wave)")

            plan = PersonaSession(args.personality, spec, n_actions,
                                  stats.recent).generate()
            if args.engine:
                for a in plan:
                    if a["type"] == "search":
                        a["engine"] = args.engine
                        a["url"] = search_url(args.engine, a["query"])

            tab_count = 0
            aborted = False
            for i, action in enumerate(plan, 1):
                render_action(action, i)
                if dry:
                    continue
                ok = spawn_with_pause(browser, action["url"],
                                      action.get("query") or action.get("url"))
                tab_count += 1
                stats.record_action(action)
                stats.save()
                render_dashboard(stats, plan, i, tab_count, dry=False)
                if tab_count >= MAX_TABS_PER_SESSION:
                    print("  tab budget hit — stopping this session early so you")
                    print("  can close tabs manually. (Ctrl+W is your friend.)")
                    aborted = True
                    break

            if dry:
                continue

            if not aborted:
                stats.record_session(len(plan))
                stats.save()

            if sess < sessions_today:
                nap_min = random.uniform(45, 160)   # 45-160 minutes
                now = _dt_now()
                if awake_hour(now) and now.hour == AWAKE_END_HOUR - 1:
                    nap_min = min(nap_min, _minutes_until(now, AWAKE_END_HOUR))
                elif not awake_hour(now):
                    print("  past curfew — skipping remaining sessions today.")
                    break
                nap_truncated(nap_min)
                if not awake_hour(_dt_now()):
                    print("  hit curfew — skipping remaining sessions today.")
                    break

        # Overnight: hibernate until morning. In --forever mode the raccoon
        # sleeps in its den until AWAKE_START_HOUR, then starts a new day.
        if args.forever and not args.dry_run:
            wait_min = _minutes_until(_dt_now(), AWAKE_START_HOUR)
            print(f"[night] day {day} complete — hibernating {wait_min} min "
                  f"until {AWAKE_START_HOUR:02d}:00", flush=True)
            try:
                time.sleep(wait_min * 60)
            except KeyboardInterrupt:
                print("\n  interrupted — shutting down. Goodnight.")
                break
        else:
            break

    if dry:
        print("\nDRY RUN — no tabs were opened, no state saved.")
        print("Run without --dry-run to open tabs in your running Brave.")
    else:
        print("\nDone. Your data brokers now think you hoard coupons.")
        print(f"State saved to {STATE_FILE}")


if __name__ == "__main__":
    main()
