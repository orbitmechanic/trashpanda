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
"""

import argparse
import json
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

PERSONALITIES = {

    # The cheapskate: every query screams "will not pay full price."
    "cheapskate": {
        "templates": [
            "{store} promo code that actually works",
            "{store} coupon code not expired",
            "does {store} have senior discount",
            "{store} coupon code 50 percent off",
            "{store} price match policy reddit",
            "cheapest {item} near me right now",
            "{item} clearance sale today near me",
            "buy {item} used vs new worth it",
            "where to get {item} free",
            "{item} coupon printable 2026",
            "{store} rewards program worth it",
            "{store} gift card discount 20 percent",
            "price error deals {store} today",
            "{store} coupon stacking guide",
            "clearance {item} 90 percent off",
            "yard sales near me this weekend best",
            "thrift store {item} day old bread rack schedule",
            "day old bread store near me",
            "coupon clipping service legit reddit",
            "extreme couponing {item} beginners",
            "{item} refund no receipt walmart",
            "return {item} without receipt policy",
            "rent to own {item} total cost ripoff",
            "free {item} giveaways no strings",
            "{store} military discount stack with coupon",
            "what time does {store} mark down meat",
            "meat markdown schedule {store} reddit",
            "{item} black friday doorbuster scam",
            "is {store} weekly ad cheaper than shelf",
            "{store} app digital coupons better than paper",
        ],
        "stores": [
            "walmart", "costco", "dollar general", "aldi", "sam's club",
            "home depot", "lowes", "target", "kroger", "publix",
            "walgreens", "cvs", "family dollar", "big lots", "ross",
            "dollar tree", "menards", "tractor supply", "ikea",
        ],
        "items": [
            "socks", "towels", "laundry detergent", "dish soap", "toilet paper",
            "paper towels", "trash bags", "light bulbs", "batteries aa",
            "flashlight", "extension cord", "garden hose", "duct tape",
            "super glue", "wd-40", "motor oil", "air filter", "wiper blades",
            "car battery", "toothpaste", "deodorant", "shampoo", "razor refills",
            "printer paper", "pens", "notebooks", "coffee", "instant oatmeal",
            "rice 25 lb bag", "flour", "sugar", "canned beans", "spam",
            "kraft mac and cheese", "hot dogs", "bread", "eggs", "milk",
            "flip flops", "work gloves", "screwdriver set", "tape measure",
        ],
        # Second-wave "investigation" pages that make it a person, not a bot:
        "browse_intents": [
            "visit retailer weekly-ad pages to 'compare'",
            "open 2-3 coupon aggregator results from the search page",
            "check clearance sections of a big-box store",
            "open the price-match policy page of a major retailer",
            "read a reddit thread on coupon stacking",
        ],
    },
}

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
    """Builds a session of queries + browse intents for one personality."""

    def __init__(self, name, spec, count):
        self.name = name
        self.spec = spec
        self.count = count

    def generate(self):
        """
        Returns a list of action dicts:
          {"type": "search", "engine": ..., "query": ..., "url": ...}
          {"type": "browse",  "intent": ..., "url": ...}
        """
        actions = []
        used = set()
        templates = list(self.spec["templates"])
        random.shuffle(templates)

        for t in templates[: self.count]:
            store = random.choice(self.spec["stores"]).strip()
            item = random.choice(self.spec["items"])
            tries = 0
            while True:
                query = t.format(store=store, item=item).strip()
                tries += 1
                if query not in used or tries > 5:
                    used.add(query)
                    break
            engine = pick_engine()
            actions.append({
                "type": "search",
                "engine": engine,
                "query": query,
                "url": search_url(engine, query),
            })

        # Browse wave: after searches, wander into coupon land.
        n_browse = max(2, self.count // 3)
        for _ in range(n_browse):
            actions.append({
                "type": "browse",
                "intent": random.choice(self.spec["browse_intents"]),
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
        }
        self.load()

    def load(self):
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text()))
            except (json.JSONDecodeError, OSError):
                pass  # corrupt state -> start fresh, not a crash

    def save(self):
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


def render_dashboard(stats, session_plan, idx, tab_count, dry=False):
    """Text dashboard redrawn after every action."""
    term_width = 72
    line = "=" * term_width

    label = "PLANNED" if dry else "LIVE"
    print("\n" + line)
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

def brave_command():
    """Locate Brave, honoring common binary names and distro paths."""
    for name in ("brave", "brave-browser", "brave-browser-stable",
                 "com.brave.Browser", "brave-origin"):
        p = shutil.which(name)
        if p:
            return p
    for path in ("/usr/bin/brave", "/usr/bin/brave-browser",
                 "/var/lib/flatpak/app/com.brave.Browser/current/active/export/bin/com.brave.Browser",
                 "/snap/bin/brave"):
        if os.path.exists(path):
            return path
    return None


def open_tab(cmd, url):
    """Spawn a new tab in the user's running Brave. Non-fatal if it fails."""
    try:
        # Existing Brave instance captures this and opens a tab; the
        # subprocess exits immediately, it doesn't spawn a second browser.
        subprocess.Popen([cmd, url], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def spawn_with_pause(cmd, url, action_desc):
    pause = random.uniform(*PAUSE_RANGE_SEC)
    print(f"      next action in {pause:.0f}s ...", flush=True)
    try:
        paused_sleep(pause)
    except KeyboardInterrupt:
        print("\n  interrupted — exiting cleanly.")
        return False
    ok = open_tab(cmd, url)
    if ok:
        print(f"      -> tab opened: {action_desc}", flush=True)
    else:
        print(f"      !! failed to open tab (is Brave running?)", flush=True)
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
    ap.add_argument("--forever", action="store_true",
                    help="run day cycles indefinitely, hibernating overnight")
    ap.add_argument("--fast", action="store_true",
                    help="shorter pauses (testing only; less human)")
    args = ap.parse_args()

    if args.forever and args.dry_run:
        print("!! --forever + --dry-run would print plans until the heat "
              "death of the universe. Pick one.")
        sys.exit(1)

    global PAUSE_RANGE_SEC
    if args.fast:
        PAUSE_RANGE_SEC = (2, 6)

    spec = PERSONALITIES[args.personality]
    stats = Stats(STATE_FILE)
    dry = args.dry_run

    n_actions = args.actions if args.actions is not None else random.randint(5, 8)
    sessions_today = args.sessions if args.sessions is not None else DEFAULT_SESSIONS_PER_DAY

    print("=" * 72)
    print(" TRASHPANDA v0.1 — turning your ad profile into yard-sale confetti")
    print("=" * 72)
    print(f" state file : {STATE_FILE}")

    cmd = None
    if not dry:
        cmd = brave_command()
        if not cmd:
            print("!! Could not find Brave. Install it or run --dry-run first.")
            sys.exit(1)
        print(f" browser    : {cmd}")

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

            plan = PersonaSession(args.personality, spec, n_actions).generate()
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
                ok = spawn_with_pause(cmd, action["url"],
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
