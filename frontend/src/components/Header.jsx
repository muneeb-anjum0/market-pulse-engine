import { documentLabel } from '../api.js';
import TelemetryPopover from './TelemetryPopover.jsx';
import { relativeTime } from '../api.js';

export default function Header({ domain, setDomain, status, sync, refresh, openHistory, newChat, openTrends }) {
  const count = status?.[domain + '_count'];
  return <header className="topbar">
    <div className="header-left">
      <div role="group" aria-label="Corpus" className="segmented corpus">
        <span className="corpus-thumb" aria-hidden="true" data-domain={domain} />
        {['news', 'research'].map(value => <button key={value} aria-pressed={domain === value}
          onClick={() => setDomain(value)}>{value === 'news' ? 'News' : 'Research'}</button>)}
      </div>
      <div className="sync-pill" title="Live status checks every 30 seconds">
        <span className="live-dot" aria-hidden="true" />
        <span className="sync-count">{count?.toLocaleString() ?? '…'} {documentLabel(domain, count)} · {relativeTime(sync.stamp || status?.last_refreshed_at)}</span>
        <button className="quiet refresh" onClick={refresh} disabled={sync.running}>
          <span className={sync.running ? 'spin' : ''} aria-hidden="true">↻</span> {sync.running ? 'Syncing...' : 'Refresh'}
        </button>
      </div>
    </div>
    <div className="header-actions">
      <button className="quiet" onClick={newChat}>+ New Chat</button>
      <button className="quiet history-trigger" onClick={openHistory} aria-haspopup="dialog">History <kbd>⌘/Ctrl K</kbd></button>
      <TelemetryPopover status={status} openTrends={openTrends} />
    </div>
    {sync.message && <span role="status" className="sync-note">{sync.message}</span>}
  </header>;
}
