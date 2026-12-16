import TelemetryPopover from './TelemetryPopover.jsx';
import { relativeTime } from '../api.js';

export default function Header({ domain, setDomain, status, sync, refresh, openHistory, newChat, openTrends }) {
  const count = status?.[domain + '_count'];
  return <header className="topbar">
    <div role="group" aria-label="Corpus" className="segmented corpus">
      {['news', 'research'].map(value => <button key={value} aria-pressed={domain === value}
        onClick={() => setDomain(value)}>{value === 'news' ? 'News' : 'Research'}</button>)}
    </div>
    <div className="sync-info" title="Live status checks every 30 seconds">
      <span>Gathered locally every 30s</span>
      <small>{count?.toLocaleString() ?? '…'} {domain === 'news' ? 'articles' : 'studies'} · {relativeTime(sync.stamp || status?.last_refreshed_at)}</small>
    </div>
    <button className="quiet refresh" onClick={refresh} disabled={sync.running}>
      <span className={sync.running ? 'spin' : ''} aria-hidden="true">↻</span> {sync.running ? 'Syncing...' : 'Refresh'}
    </button>
    <div className="header-actions">
      <button className="quiet" onClick={newChat}>+ New Chat</button>
      <button className="quiet history-trigger" onClick={openHistory} aria-haspopup="dialog">History <kbd>⌘/Ctrl K</kbd></button>
      <TelemetryPopover status={status} openTrends={openTrends} />
    </div>
    {sync.message && <span role="status" className="sync-note">{sync.message}</span>}
  </header>;
}
