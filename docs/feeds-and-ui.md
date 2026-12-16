# Feeds and interface

[Project overview](../README.md) · [Architecture](architecture-and-rag.md) · [API](operations-and-api.md)

## Sources and polling

The [feed registry](../infra/feeds.yaml) lists each RSS URL, domain, category,
and rate limit. News covers 45+ configured channels including regional Pakistani
reporting, world news, markets, sports, technology, and science. Some publishers
are available via feed intermediaries. A listed source can be temporarily
unavailable or have zero ingested items.

News polls every 300 seconds by default. Research harvests hourly from
[Europe PMC](https://www.ebi.ac.uk/europepmc/webservices/rest/search),
[PubMed](https://www.ncbi.nlm.nih.gov/books/NBK25501/),
[OpenAlex](https://api.openalex.org/works), and arXiv RSS. Research includes both
published studies and preprints. The outlet or journal link and available
publication metadata help identify each source.

## React interface

News uses Daylight Emerald. Research uses Cobalt Blue. The header switches
the corpus and the theme together, and remembers the choice after reload.
The Vantage landing screen shows suggested prompts and two opposing rows of
source badges with live counts. The News suggestions come from the story radar.
Research suggestions provide examples of questions the corpus can answer.

The browser checks server status every 30 seconds. Refresh requests an immediate
scrape for the selected domain, then polls the job until newly collected
documents become searchable. Feed outages are reported in the refresh status.

The composer offers Instant Brief and AI Summary. In News, the perspectives
menu filters the relevant result set by sentiment. The compact Coverage Tone
pill expands to show counts. In Research, Evidence Consensus reflects shared
findings found in the retrieved excerpts. Source links open original documents.
The History overlay opens with Ctrl+K or Cmd+K. It searches, pins, renames, deletes,
and restores conversations in PostgreSQL. Existing saved responses are displayed
through a restricted set of elements and safe source URLs.

The Razer GTX 1060 menu shows hardware telemetry and opens the live trends panel.
The landing page, composer, response typography, and controls use the same
theme tokens. Semantic sentiment colors remain stable across both domains.

Casual questions such as `triceps grow when?` use the same hybrid ranking as
longer prompts. Research query expansion adds terms such as triceps brachii and
hypertrophy for lexical retrieval and external searches. Short queries with
matching evidence can clear a lower reranker cutoff. The original question
stays in the conversation.

The composer uses the upstream [React Bits Electric Border](https://www.reactbits.dev/animations/electric-border)
with a persistent WebGL2 canvas. The [upstream license](../frontend/src/components/ReactBits-LICENSE.txt)
ships with the component. Reduced motion hides the canvas and preserves the
regular focus ring. Refresh reports the number of new documents. RSS failures
are listed under `scraper.feed_failures` in telemetry.
