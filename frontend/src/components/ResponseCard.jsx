import { documentLabel } from '../api.js';
import { Fragment, useMemo } from 'react';
import { safeUrl } from '../api.js';
import CoverageTonePill from './CoverageTonePill.jsx';

function Links({ rows, publisher = row => row.source, sentiment = false }) {
  const seen = new Set();
  const outlets = new Set();
  return rows.flatMap(row => {
    const url = safeUrl(row.url);
    if (!url || seen.has(url)) return [];
    const separator = seen.size ? ', ' : '';
    seen.add(url);
    const name = row.source_name || publisher(row) || row.title;
    const title = outlets.has(name) ? row.title : name;
    outlets.add(name);
    const tone = ['negative', 'positive'].includes(row.sentiment_label) ? row.sentiment_label : 'neutral';
    return <Fragment key={url}>{separator}<a className={sentiment ? 'source-tone-' + tone : 'inline-citation'}
      href={url} target="_blank" rel="noopener noreferrer" title={row.title}>{title}</a></Fragment>;
  });
}

function Paragraph({ item }) {
  const prose = (item.prose ?? item.claim ?? (item.segments || []).filter(part => part.type === 'text')
    .map(part => part.text).join('')).replace(/\s+([,.!?])/g, '$1').trim();
  return <p className="stream-line">
    {item.lead && <strong className="depth-lead">{item.lead}: </strong>}
    {prose}{item.citations?.length > 0 && <>{prose && (!/[.!?]$/.test(prose) ? '. ' : ' ')}<Links rows={item.citations} /></>}
  </p>;
}

function LegacyResponse({ html }) {
  const content = useMemo(() => {
    const template = document.createElement('template');
    template.innerHTML = html;
    const tags = new Set(['section', 'div', 'p', 'span', 'strong', 'h3', 'a', 'figure', 'figcaption', 'small']);
    function convert(node, key) {
      if (node.nodeType === Node.TEXT_NODE) return node.textContent;
      const tag = node.localName;
      if (!tags.has(tag)) return null;
      const Tag = tag;
      return <Tag key={key} className={node.className}
        {...(tag === 'a' ? { href: safeUrl(node.getAttribute('href')) || undefined, target: '_blank', rel: 'noopener noreferrer' } : {})}>
        {Array.from(node.childNodes).map(convert)}
      </Tag>;
    }
    return Array.from(template.content.childNodes).map(convert);
  }, [html]);
  return content;
}

export default function ResponseCard({ item, feeds, onSwitch }) {
  if (item.pending) return <article className="answer thinking" role="status"><span className="spinner" /> Searching the corpus...</article>;
  if (item.payload?.html && !item.payload.sections) return <article className="answer">
    <LegacyResponse html={item.payload.html} />
    <CoverageTonePill counts={item.payload.briefing?.sentiments} />
  </article>;
  const data = item.payload;
  if (!data) return <article className="answer" role="status">{item.content}</article>;
  const names = new Map(feeds.map(feed => [feed.id, feed.name]));
  const sources = data.sources || data.articles || [];
  return <article className="answer" data-synthesized={data.mode === 'summary' ? 'true' : undefined}>
    {data.articles?.length > 0 && <div className="response-meta">
      <span className="mode-pill">{data.mode === 'summary' ? 'AI Summary' : 'Instant Brief'}</span>
      <span>{data.seconds?.toFixed(1)} s · {data.articles.length} {documentLabel(data.domain, data.articles.length)}</span>
      <CoverageTonePill counts={data.briefing?.sentiments} domain={data.domain} claims={data.consensus} />
    </div>}
    {data.bridge && <button className="quiet" onClick={() => onSwitch(data.bridge, data.prompt)}>
      Switch to {data.bridge === 'news' ? 'News' : 'Research'} ({data.count} {documentLabel(data.bridge, data.count)} found)
    </button>}
    {data.note && <p className="mode-note" role="status">{data.note}</p>}
    {data.message ? <p role="status">{data.message}</p> : (data.sections || []).filter(section => section.paragraphs.length)
      .map((section, index) => <section key={index} className={index === 0 ? 'overview-callout' : 'in-depth'}>
        <h3 className="briefing-heading">{section.title}</h3>
        {section.paragraphs.map((point, i) => <Paragraph key={i} item={point} />)}
      </section>)}
    {data.visuals?.map((visual, index) => <Visual key={index} visual={visual} />)}
    {sources.length > 0 && <section className="answer-sources">
      <h3 className="briefing-heading">Sources</h3>
      <p className="source-links"><Links rows={sources} publisher={row => names.get(row.source) || row.source} sentiment /></p>
    </section>}
  </article>;
}

function Visual({ visual }) {
  const items = visual.items || visual.rows || [];
  if (!items.length) return null;
  const max = Math.max(1, ...items.map(item => Number(item.value) || 0));
  return <figure className="depth-visual">
    <figcaption>{visual.title}</figcaption>
    {items.map((item, index) => <div key={index}>
      <span>{item.label || item.source}</span>
      {visual.type === 'comparison_bar' && <meter min={0} max={max} value={item.value} aria-label={item.source} />}
      <strong>{item.display || (typeof item.value === 'number' ? item.value + (visual.unit || '') : null) ||
        (item.counts && Object.entries(item.counts).map(([key, value]) => value + ' ' + key).join(' · '))}</strong>
    </div>)}
  </figure>;
}
