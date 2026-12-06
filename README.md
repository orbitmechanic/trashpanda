# TrashPanda

**Turning your ad profile into yard-sale confetti.**

TrashPanda is a search data poisoner. It drives your *real* daily-driver browser
(Brave by default) to run searches and browse deal sites that make you look like
an obsessive cheapskate — tanking your value to advertisers and data brokers
while your actual life stays untouched.

It was inspired by watching an influencer ship a similar tool (FrankOS) as a
closed, unsigned macOS-only binary — and deciding the idea deserved an open,
system-agnostic, plain-Python version you can read before you run.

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

## The cheapskate persona

Version 1 ships one personality: **cheapskate** — 30 query templates × 19
stores × 42 everyday items, plus a "browse wave" onto mainstream coupon and
deal sites (RetailMeNot, Slickdeals, Coupons.com, ...) so the persona has
click-through behavior and not just a search log.

Query examples:

```
what time does publix mark down meat
clearance wiper blades 90 percent off
coupon stacking guide sam's club
meat markdown schedule kroger reddit
rent to own car battery total cost ripoff
```

Persona refinement is guess-and-check: run sessions, snapshot your
[Google My Ad Center](https://myadcenter.google.com) interests, watch which
segments drift, and tune the templates in `PERSONALITIES` accordingly.

## Usage

```bash
./trashpanda.py                # run a cheapskate session (opens tabs!)
./trashpanda.py --dry-run      # print the plan, open nothing
./trashpanda.py --sessions 5   # override session count
./trashpanda.py --engine bing # lock searches to one engine
./trashpanda.py --fast         # short pauses (testing only)
```

Requires: Python 3.8+ (stdlib only), a running Brave browser. Finds Brave in
`PATH`, `/usr/bin`, Flatpak, or Snap locations. Easy to point at another
Chromium browser by editing `brave_command()`.

Stats persist in `~/.local/state/trashpanda/history.json` — lifetime queries,
per-engine breakdown, sessions, and timestamps rendered as a terminal
dashboard after every action.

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
45–160-minute naps between sessions, and a hard per-session tab budget.
Noisy by design; polite about it.

## Legal

Provided as-is, Apache License 2.0. Running scripted searches against your
own browser is not unlawful, but you are responsible for complying with the
terms of service of any site it visits. This is a privacy countermeasure
experiment, not a hammer for attacking anyone else's infrastructure.

## Why "TrashPanda"?

Raccoons eat garbage and thrive. Your ad profile is about to do the same.
