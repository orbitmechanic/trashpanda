# TrashPanda

**Turning your ad profile into yard-sale confetti.**

TrashPanda is a search data poisoner. It drives your *real* daily-driver browser
(Brave by default) to run searches and browse deal sites that make you look like
an obsessive cheapskate — tanking your value to advertisers and data brokers
while your actual life stays untouched.

It was inspired by watching an influencer ship a similar tool (FrankOS) as a
closed, unsigned macOS-only binary — and deciding the idea deserved an open,
system-agnostic, plain-Python version you can read before you run. Credit
where due: the idea is Chris the Producer's.

- FrankOS announcement video: <https://www.youtube.com/watch?v=1PLPBU5DYVk>
- FrankOS / Chris the Producer's site: <https://christheproducer.com/>

## How it works

Modern Chromium browsers deliberately refuse automation against your real,
logged-in profile (`--remote-debugging-port` no longer works on the default
data directory). TrashPanda doesn't fight that. Instead it opens each action as
a **normal browser tab** via the standard launch protocol:

- Tabs land in your genuine running browser — real cookies, real fingerprint,
  real advertising ID.
- No Selenium, no CDP, no `navigator.webdriver` flags, no automation signature
  whatsoever. To the search engine, it's just you, typing.
- The only tell is traffic rhythm, which is randomized (35–220 s pauses,
  multi-session days with long naps between bursts).

Since it can't close tabs programmatically without automation flags, it caps
each session at a tab budget and lets you clean up by hand — a deliberate
trade: less magic, more invisibility.

## The generative cheapskate persona

Ships one personality: **cheapskate**, built as a mad-libs generator rather
than a fixed template list:

- **89 sentence patterns** across 12 weighted "flavors" — deal hunting, bulk
  buying, second-hand channels, quality/scam checks, community threads,
  liquidation and estate-sale hunting, resale apps (Craigslist, OfferUp,
  Facebook Marketplace), DIY repair-vs-replace, unit-price math, and brand
  skepticism. Mainstream coupon hunts are weighted to dominate; exotic flavors
  are seasoning.
- **13 slot vocabularies** — 19 stores, 42 everyday items, plus deal methods,
  discount levels, communities, quality concerns, failure modes, used channels,
  bulk units, timing keywords, store qualifiers, venues, and item categories.
  Combined search space is in the **trillions** of distinct queries.
- **Persistent recency guard** — every emitted query is remembered (last 500,
  saved with your stats, surviving restarts), so no exact query repeats within
  that window. At default cadence that's roughly ten weeks of guaranteed-fresh
  searches, and the trillions-deep space behind it means the guard almost never
  has to strain.

Sample output:

```
when does menards mark down batteries aa
estate sale socks that's open late
worst work gloves brand dealnews doesn't fit standard sizes
nextdoor giveaway instant oatmeal that's open late
aldi rain check policy canned beans
deodorant refurbished vs new worth it
```

Beyond searches, a **browse wave** wanders onto mainstream coupon and deal
sites (RetailMeNot, Slickdeals, Coupons.com, ...) with generative browsing
goals — "peek at grocery app for 4th of july deals" — so the persona has
click-through behavior and not just a search log.

Persona refinement is guess-and-check: run sessions, snapshot your
[Google My Ad Center](https://myadcenter.google.com) interests, watch which
segments drift, and tune the word lists in `LEXICON` / patterns in `PATTERNS`
accordingly.

## Usage

```bash
./trashpanda.py                # run a cheapskate day: 3 sessions, opens tabs!
./trashpanda.py --dry-run      # print the plan, open nothing, save nothing
./trashpanda.py --sessions 5   # override session count
./trashpanda.py --actions 4    # override actions per session
./trashpanda.py --engine bing  # lock searches to one engine
./trashpanda.py --fast         # short pauses + no quiet hours (testing only)
./trashpanda.py --forever      # run day cycles indefinitely, hibernating overnight
./trashpanda.py --browser firefox   # pick a specific browser (default: OS default)
```

Requires: Python 3.8+ (stdlib only) and any browser. By default it drives
whatever the **operating system considers your default browser** — on Linux via
`xdg-settings`, on macOS via `open`, on Windows via the http URL association.
If that fails it falls back to the usual suspects (Chrome, Brave, Safari, Edge,
Firefox, Chromium, Vivaldi, Opera, Epiphany), known app-bundle and
Program Files locations, then a stem-scan that treats any other Chromium/Firefox
derivative as a candidate. Override anytime with `--browser NAME`, `--browser
/path/to/binary`, or the `TRASHPANDA_BROWSER` environment variable. Wrapper
launchers (like Omarchy's `omarchy-launch-browser`) are detected and skipped so
the URL always reaches a real browser.

Stats persist in `~/.local/state/trashpanda/history.json` — lifetime queries,
per-engine breakdown, sessions, timestamps, and the recency window — rendered
as a terminal dashboard after every action.

## Quiet hours

TrashPanda keeps a human schedule: nothing runs outside **07:00–22:00** local
time. Launched at 3 a.m., it hibernates until morning rather than browsing at
an hour no real cheapskate would. Pauses and naps are truncated at the 22:00
curfew, and a day that can't fit all its sessions before curfew ends politely
rather than sneaking over the boundary. Adjust `AWAKE_START_HOUR` /
`AWAKE_END_HOUR` at the top of the script to match your actual rhythm.
`--fast` disables quiet hours for testing.

## Run it forever

Two ways to keep the raccoon fed around the clock:

**Simple:**

```bash
./trashpanda.py --forever
```

Each day runs its sessions inside awake hours, then prints
`[night] day N complete — hibernating N min` and sleeps until 07:00. Repeat
forever, or Ctrl-C to shut down cleanly. Memory footprint is a rounding error;
the only state is the JSON stats file.

**Recommended: systemd user service** (survives reboots, auto-restarts on
crash, logs to journald). A ready-made unit ships in the repo:

```bash
mkdir -p ~/.config/systemd/user
cp trashpanda.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now trashpanda.service
```

Check on it:

```bash
systemctl --user status trashpanda.service   # is it alive
journalctl --user -u trashpanda -f           # live log stream
```

Stop it with `systemctl --user stop trashpanda.service`; disable with
`systemctl --user disable trashpanda.service`.

## Scope — what it does NOT touch

TrashPanda only poisons the **behavioral advertising pipeline** (search
history, ad IDs, inferred interests). It deliberately cannot affect:

- **Credit scores** — the bureaus don't ingest browsing data (FCRA-regulated
  tradelines only). The high-credit-cheapskate is a perfectly consistent
  archetype: thrifty people with 800 scores are hated by advertisers and
  beloved by lenders.
- **Background checks** — courthouses, state repositories, and bureau public
  records, not search engines.

## Fair-use limits baked in

Randomized human-rhythm pauses, 3 sessions/day of 5–8 searches each,
45–160-minute naps between sessions, quiet hours with an overnight curfew, and
a hard per-session tab budget. Noisy by design; polite about it.

## Legal

Provided as-is, Apache License 2.0. Running scripted searches against your
own browser is not unlawful, but you are responsible for complying with the
terms of service of any site it visits. This is a privacy countermeasure
experiment, not a hammer for attacking anyone else's infrastructure.

## Why "TrashPanda"?

Raccoons eat garbage and thrive. Your ad profile is about to do the same.
