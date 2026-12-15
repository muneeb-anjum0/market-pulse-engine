# Where the stories come from, and how they feel to read

[Back to the project](../README.md) · [Data flow](data-and-architecture.md) · [API guide](operations-and-api.md)

The point is to read across a useful spread of reporting without keeping a dozen
news tabs open all day. The current registry has **25 source groups and 27 RSS/Atom
endpoints**. Hacker News and CNBC each have two endpoints. All groups share the
**300-second** cadence, with an immediate sweep at scraper startup.

The roster is defined in [feeds.yaml](../infra/feeds.yaml), including enable flags, categories, request headers and per-feed rate limits. The table below lists
that active configuration, not a promise that every publisher answers every poll.
The scraper logs and telemetry show actual fetch successes and failures.

## The live feed directory

### Tech and AI

| Source group | Feed endpoints | Polling |
|---|---|---|
| Hacker News | [Feed 1](https://hnrss.org/newest?points=15) · [Feed 2](https://hnrss.org/frontpage) | Every 300 seconds |
| Hugging Face Blog | [Feed](https://huggingface.co/blog/feed.xml) | Every 300 seconds |
| NVIDIA Developer Blog | [Feed](https://developer.nvidia.com/blog/feed/) | Every 300 seconds |
| TechCrunch | [Feed](https://techcrunch.com/feed/) | Every 300 seconds |
| Ars Technica | [Feed](https://feeds.arstechnica.com/arstechnica/technology-lab) | Every 300 seconds |
| The Verge | [Feed](https://www.theverge.com/rss/index.xml) | Every 300 seconds |
| Lobsters | [Feed](https://lobste.rs/rss) | Every 300 seconds |
| Dev.to AI | [Feed](https://dev.to/feed/tag/ai) | Every 300 seconds |

### Markets

| Source group | Feed endpoints | Polling |
|---|---|---|
| CNBC Tech & Markets | [Feed 1](https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910) · [Feed 2](https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664) | Every 300 seconds |
| MarketWatch Top Stories | [Feed](https://feeds.content.dowjones.io/public/rss/mw_topstories) | Every 300 seconds |

### Pakistan

| Source group | Feed endpoints | Polling |
|---|---|---|
| Dawn | [Feed](https://www.dawn.com/feeds/home) | Every 300 seconds |
| Geo News | [Feed](https://www.geo.tv/rss/1/1) | Every 300 seconds |
| The Express Tribune | [Feed](https://tribune.com.pk/feed/home) | Every 300 seconds |
| The News International | [Feed](https://www.thenews.com.pk/rss/1/1) | Every 300 seconds |
| Business Recorder | [Feed](https://www.brecorder.com/feeds/latest-news) | Every 300 seconds |

### World and Middle East

| Source group | Feed endpoints | Polling |
|---|---|---|
| Al Jazeera English | [Feed](https://www.aljazeera.com/xml/rss/all.xml) | Every 300 seconds |
| BBC World | [Feed](https://feeds.bbci.co.uk/news/world/rss.xml) | Every 300 seconds |
| NPR World | [Feed](https://feeds.npr.org/1004/rss.xml) | Every 300 seconds |
| New York Times World | [Feed](https://rss.nytimes.com/services/xml/rss/nyt/World.xml) | Every 300 seconds |
| The Jerusalem Post | [Feed](https://www.jpost.com/rss/rssfeedsfrontpage.aspx) | Every 300 seconds |
| Middle East Monitor | [Feed](https://www.middleeastmonitor.com/feed/) | Every 300 seconds |
| Middle East Eye | [Feed](https://www.middleeasteye.net/rss) | Every 300 seconds |

### Sports

| Source group | Feed endpoints | Polling |
|---|---|---|
| ESPN Top Headlines | [Feed](https://www.espn.com/espn/rss/news) | Every 300 seconds |
| BBC Sport | [Feed](https://feeds.bbci.co.uk/sport/rss.xml) | Every 300 seconds |
| Dawn Sport | [Feed](https://www.dawn.com/feeds/sport) | Every 300 seconds |

Business Recorder is grouped with Pakistan in the registry and naturally adds
financial coverage too. CNBC's two endpoints cover tech and markets. NPR World is
NPR's feed, not a Reuters endpoint. The News International, Business Recorder and
The Jerusalem Post replaced earlier blocked Pakistan Today and Times of Israel
feeds; Middle East Monitor adds another Middle East reporting path.

The default scraper User-Agent is `Vantage/1.0 (+https://github.com/muneeb-anjum0/vantage)`. Al Jazeera uses
browser-standard request headers. Per-domain concurrency, bounded retries and a
whole-feed deadline keep failures isolated. See the [ingestion walkthrough](data-and-architecture.md#gather-concurrently-fail-separately)
for the mechanics. No Reddit endpoints are currently active.

## A calm landing page

Daylight Emerald starts with an alabaster `#FAFAFA` canvas, a faint emerald mist and
"Ask us anything." White elevated surfaces, obsidian text and restrained green
accents give the page some depth without turning it into a wall of dashboards.
The mist fades when a conversation starts.

The composer grows with the question, keeps the send arrow upright and offers a
color-coded Perspectives menu. The sliding mode control chooses Instant Brief or
AI Summary on the GTX 1060. New chat resets
the conversation and mode; Enter sends, Shift+Enter adds a line.

Three dynamic prompt suggestions sit below the composer. Reshuffle cycles through
live storylines and fetches another batch when needed. These come from recent,
source-diverse article clusters rather than hardcoded example questions.

## Source counts that stay out of the way

Under "Gathered locally, every 300 seconds", source badges form two opposing
infinite marquee rows. Each track has an identical second copy, so the half-track
translation loops without an empty gap. One row moves left, the other right.
The ends fade into the canvas, and hovering pauses both rows.

Every badge is a non-clickable span. Count refreshes update both copies in place,
with reserved numeric width so the track does not jump or restart. Duplicate
copies are hidden from assistive technology. Reduced-motion mode makes the rows
static and horizontally scrollable instead.

The refresh icon requests new counts. Counts also refresh after the health response
reports a newly completed scrape cycle. The header's `Updated HH:MM:SS` shows that
completion time in UTC, not a timer invented by the browser.

## Chat, with the source trail still attached

The frosted bottom dock lets the conversation dissolve gently beneath the composer.
Assistant paragraphs and source rows reveal with a brief blur-in; reduced-motion
preferences turn that motion off.

AI Summary puts its Overview in a white callout with a 3px emerald left accent.
Supporting details remain outside it. Both reply modes finish with a deduplicated
Sources directory: original headline links, deterministic publisher monograms,
brand tints and one color-coded outlet/sentiment tag per article. Examples include
BBC, DW for Dawn, AJ, HN, NV, NYT, TC and MEE.

Inline references open verified retrieved URLs in a new tab. There are no raw
`[S1]` markers in the rendered answer. The [AI guide](ai-and-rag.md#4-local-llm-choose-when-a-longer-answer-is-worth-it)
explains why a resolved link still is not independent fact verification.

## The Media Framing Contrast ring

When different outlets' retrieved articles span negative and neutral/positive tone,
a compact horizontal coverage bar combines sentiment counts, a radial SVG ring and
outlet chips. Positive is emerald, neutral slate and negative rose.

Arc proportions are exact **article counts** from the retrieved result set. The
center shows the dominant tone percentage; hovering an arc reveals its count and
percentage. Several articles from one publisher count several times, so this is
not equal weighting of publishers. An outlet can have articles in multiple tones.

Once the source directory is ready, clicking or keyboard-activating an outlet chip
scrolls to its matching outlet/sentiment rows in that reply. A soft emerald pulse
marks them briefly, without restarting their text-reveal animation. A live status
message announces the matches for assistive technology.

The title says "framing", but the measurement is FinBERT's language score. It is
not a political-bias detector or evidence that every result describes the same event.
The accompanying [retrieval explanation](ai-and-rag.md#3-hybrid-rag-find-meaning-keep-exact-words-useful)
helps put these signals in context.

## Hardware and analytics, one step away

The header keeps only the last refresh time and a `Razer GTX 1060` pill. Hover or
keyboard focus opens its telemetry card: GPU temperature, utilization, VRAM and
power, host CPU/RAM, queue counts and worker throughput. Health refreshes every
five seconds. Host CPU/RAM counters come from read-only procfs; GPU values use NVML.

Choose **Open Live Sources & Trends** at the card's bottom, or press **Shift + T**
outside a text field. The drawer contains gathered/enriched totals, category-filtered
source counts, two compact charts and the top eight cleaned entities. Escape closes
it. The main reading canvas stays uncluttered.

The chart endpoints are [trends and entities](operations-and-api.md#analytics-endpoints).
Chart.js loads from a CDN; the interface itself is one HTML file with no Node build.
A chart-loading problem does not need to stop the conversation UI.

## Current response interface

Overview and In-Depth share locally served Manrope at 15px, line height 1.65
and #1F2937. Paragraph citations open retrieved articles. Sources form a
comma-separated paragraph with emerald, crimson and gray sentiment links.

The metadata row stays horizontal and scrolls on narrow screens. Coverage Tone
stays 28px tall and reveals inline counts to the right. Majority-positive tone
uses pastel green, majority-negative uses pastel red, and balanced or neutral
tone uses gray. The dock remembers Instant Brief or AI Summary in localStorage.
AI Summary enables a restrained electric canvas trace. The send button stays
stationary on hover. Hardware telemetry remains in the top header.
