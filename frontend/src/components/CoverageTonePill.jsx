export default function CoverageTonePill({ counts = {}, domain, claims = [] }) {
  const { positive = 0, neutral = 0, negative = 0 } = counts;
  const total = positive + neutral + negative;
  if (!total) return null;
  const ranked = Object.entries({ positive, neutral, negative }).sort((a, b) => b[1] - a[1]);
  const [dominant, amount] = ranked[0];
  const percent = Math.round(100 * amount / total);
  const research = domain === 'research';
  const label = research ? (claims.length ? claims.length + ' shared findings' : 'Limited agreement')
    : ranked[1][1] === amount ? 'Balanced' : percent + '% ' + dominant;
  return <span className={'coverage-tone ' + (!research && percent > 50 ? dominant : 'neutral')} tabIndex={0}>
    {research ? 'Evidence Consensus' : 'Coverage Tone'} · {label}
    <span className="tone-details">
      {research ? total + (total === 1 ? ' study' : ' studies') : <>
        <span className="positive">{positive} Pos</span> · <span className="neutral">{neutral} Neu</span> · <span className="negative">{negative} Neg</span>
      </>}
    </span>
  </span>;
}
