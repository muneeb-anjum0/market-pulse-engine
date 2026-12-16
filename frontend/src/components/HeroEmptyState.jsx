export default function HeroEmptyState({ domain }) {
  return <div className="hero">
    <h1>Vantage</h1>
    <p className="theme-enter" key={domain}>{domain === 'news'
      ? 'Real-time regional & tech news intelligence across 45+ verified outlets.'
      : 'Peer-reviewed sports science, biomechanics, nutrition & tech research intelligence.'}</p>
  </div>;
}

export function FeedMarquee({ feeds }) {
  if (!feeds.length) return null;
  const midpoint = Math.ceil(feeds.length / 2);
  return <section className="feed-directory" aria-label="Live sources">
    <h2>Live sources</h2>
    {[feeds.slice(0, midpoint), feeds.slice(midpoint)].filter(row => row.length).map((row, index) =>
      <div className="marquee-row" key={index}>
        <div className={'marquee-track ' + (index ? 'marquee-right' : 'marquee-left')}>
          {[0, 1].map(copy => <div className="marquee-group" key={copy} aria-hidden={copy ? true : undefined}>
            {row.map(feed => <span className="feed-pill" key={feed.id}>
              {feed.short_name || feed.name} <small>{feed.articles ?? 0}</small>
            </span>)}
          </div>)}
        </div>
      </div>)}
  </section>;
}
