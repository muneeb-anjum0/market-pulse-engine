import { useEffect, useRef, useState } from 'react';
import { request } from '../api.js';

export default function TrendsModal({ open, close, feeds, domain }) {
  const dialog = useRef(null);
  const [trends, setTrends] = useState(null);
  const [entities, setEntities] = useState([]);
  const [category, setCategory] = useState('All');
  useEffect(() => {
    if (!open) {
      if (dialog.current.open) dialog.current.close();
      return;
    }
    if (!dialog.current.open) dialog.current.showModal();
    if (domain !== 'news') return;
    const controller = new AbortController();
    request('/trends?hours=24', { signal: controller.signal }).then(setTrends).catch(() => {});
    request('/entities?limit=8', { signal: controller.signal }).then(setEntities).catch(() => {});
    return () => controller.abort();
  }, [open, domain]);
  const count = Math.max(1, ...(trends?.hourly || []).map(row => row.count));
  const names = new Map(feeds.map(feed => [feed.id, feed.short_name || feed.name]));
  const distribution = {};
  for (const row of trends?.sources || []) {
    const counts = distribution[row.source] ||= { positive: 0, neutral: 0, negative: 0 };
    counts[row.sentiment_label] = row.count;
  }
  const outlets = Object.entries(distribution).sort((a, b) => sum(b[1]) - sum(a[1])).slice(0, 8);
  function sum(counts) { return Object.values(counts).reduce((a, b) => a + b, 0); }
  return <dialog ref={dialog} className="trends-modal" onClose={close} aria-labelledby="trends-title"
    onClick={event => { if (event.target === dialog.current) close(); }}>
    <div className="modal-body">
      <div className="modal-heading"><h2 id="trends-title">Live Sources &amp; Trends</h2><button className="quiet" onClick={close}>Close</button></div>
      <label>Category <select value={category} onChange={event => setCategory(event.target.value)}>
        {['All', ...new Set(feeds.map(feed => feed.category))].map(value => <option key={value}>{value}</option>)}
      </select></label>
      <div className="source-grid">{feeds.filter(feed => category === 'All' || feed.category === category).map(feed =>
        <span className="feed-pill" key={feed.id}>{feed.short_name || feed.name} <small>{feed.articles}</small></span>)}</div>
      {domain === 'news' && <>
        <div className="trend-charts">
          <section><h3>Ingestion in the last 24 hours</h3>
            <div className="trend-bars" role="img" aria-label="Hourly articles ingested">
              {trends?.hourly?.map(row => <span key={row.hour} title={row.hour + ': ' + row.count} style={{ height: 100 * row.count / count + '%' }} />)}
            </div>
          </section>
          <section><h3>Coverage tone by outlet</h3>{outlets.map(([source, counts]) =>
            <div className="trend-outlet" key={source}><span>{names.get(source) || source}</span>
              <div className="trend-segments">{Object.entries(counts).map(([tone, value]) => value > 0 &&
                <span key={tone} className={tone} style={{ flexGrow: value }} title={value + ' ' + tone} />)}</div>
            </div>)}</section>
        </div>
        <h3>Top entities</h3>
        <table><thead><tr><th>Entity</th><th>Mentions</th><th>Tone</th></tr></thead>
          <tbody>{entities.map(entity => <tr key={entity.entity}><td>{entity.entity}</td><td>{entity.mentions}</td><td>{entity.dominant_sentiment}</td></tr>)}</tbody>
        </table>
      </>}
    </div>
  </dialog>;
}
