import { memo, useCallback, useEffect, useRef, useState } from 'react';
import { relativeTime, request } from '../api.js';

const ThreadRow = memo(function ThreadRow({ row, active, onSelect, mutate }) {
  const [title, setTitle] = useState(null);
  return <div className="vault-row" data-active={active}>
    {title !== null ? <form onSubmit={async event => {
      event.preventDefault();
      if (title.trim() && await mutate(row, { title: title.trim() })) setTitle(null);
    }}>
      <input autoFocus aria-label="Conversation title" maxLength={160} value={title}
        onChange={event => setTitle(event.target.value)}
        onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); setTitle(null); } }} />
      <button className="quiet">Save</button>
    </form> : <button className="vault-open" onClick={() => onSelect(row.id)}>
      <strong>{row.title}</strong>
      <small><span className="vault-mode">{row.last_mode === 'summary' ? 'AI Summary' : 'Instant Brief'}</span> · {relativeTime(row.updated_at)}</small>
    </button>}
    <div className="vault-actions">
      <button className="quiet" onClick={() => mutate(row, { pinned: !row.pinned })}>{row.pinned ? 'Unpin' : 'Pin'}</button>
      <button className="quiet" onClick={() => setTitle(row.title)}>Rename</button>
      <button className="quiet" onClick={() => {
        if (window.confirm('Delete this conversation?')) mutate(row, undefined, 'DELETE');
      }}>Delete</button>
    </div>
  </div>;
});

export default function ThreadVaultModal({ open, close, onSelect, onDelete, active, domain }) {
  const dialog = useRef(null);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('All');
  const [items, setItems] = useState([]);
  const [notice, setNotice] = useState('');
  const [revision, setRevision] = useState(0);
  const callbacks = useRef({});
  callbacks.current = { onSelect, onDelete };
  const select = useCallback(id => callbacks.current.onSelect(id), []);
  useEffect(() => {
    if (open && !dialog.current.open) dialog.current.showModal();
    if (!open && dialog.current.open) dialog.current.close();
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const data = await request('/api/threads?domain=' + domain + '&q=' + encodeURIComponent(query), { signal: controller.signal });
        setItems(data);
        setNotice('');
      } catch (error) {
        if (error.name !== 'AbortError') setNotice('Could not load history.');
      }
    }, 120);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [open, query, revision, domain]);
  const mutate = useCallback(async (item, body, method = 'PATCH') => {
    try {
      await request('/api/threads/' + item.id, { method, body });
      if (method === 'DELETE') {
        setItems(rows => rows.filter(row => row.id !== item.id));
        callbacks.current.onDelete(item.id);
      }
      setRevision(value => value + 1);
      return true;
    } catch {
      setNotice('Could not update the conversation.');
      return false;
    }
  }, []);
  const rows = items.filter(row => filter === 'All' || (filter === 'Pinned' ? row.pinned : row.last_mode === 'summary'));
  const groups = [['Pinned', rows.filter(row => row.pinned)], ['Recent', rows.filter(row => !row.pinned)]];
  return <dialog ref={dialog} id="thread-vault" aria-labelledby="history-title" onClose={close}
    onClick={event => { if (event.target === dialog.current) close(); }}>
    <div className="modal-body">
      <div className="modal-heading"><h2 id="history-title">{domain === 'research' ? 'Research History' : 'News History'}</h2><button className="quiet" onClick={close}>Close</button></div>
      <input id="vault-search" autoFocus type="search" aria-label="Search conversations" placeholder="Find a conversation"
        maxLength={1000} value={query} onChange={event => setQuery(event.target.value)} />
      <div className="vault-filters" aria-label="Filter history">{['All', 'Pinned', 'AI Summary'].map(value =>
        <button className="quiet" key={value} aria-pressed={filter === value} onClick={() => setFilter(value)}>{value}</button>)}</div>
      <div className="vault-list">{groups.filter(([, list]) => list.length).map(([name, list]) => <section key={name}>
        <h3>{name}</h3>
        {list.map(row => <ThreadRow key={row.id} row={row} active={active === row.id}
          onSelect={select} mutate={mutate} />)}
      </section>)}</div>
      <p role="status">{notice || (!rows.length && 'No conversations found.')}</p>
    </div>
  </dialog>;
}
