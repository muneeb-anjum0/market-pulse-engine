import { useEffect, useRef, useState } from 'react';
import ElectricBorder from './ElectricBorder.jsx';

const perspectives = [['', 'All perspectives'], ['positive', 'Positive'], ['neutral', 'Neutral'], ['negative', 'Negative']];

export default function ChatDock({ onSend, busy, mode, setMode, sentiment, setSentiment, domain }) {
  const [value, setValue] = useState('');
  const textarea = useRef(null);
  const menu = useRef(null);
  useEffect(() => {
    textarea.current.style.height = 'auto';
    textarea.current.style.height = Math.min(140, textarea.current.scrollHeight) + 'px';
  }, [value]);
  useEffect(() => {
    const dismiss = event => {
      if (menu.current && (!menu.current.contains(event.target) || event.key === 'Escape')) menu.current.open = false;
    };
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', dismiss);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('keydown', dismiss);
    };
  }, []);
  function submit(event) {
    event.preventDefault();
    if (!busy && value.trim()) {
      onSend(value.trim());
      setValue('');
    }
  }
  return <form id="composer" className="composer" data-mode={mode} onSubmit={submit}>
    {mode === 'summary' && <ElectricBorder />}
    <textarea id="question" ref={textarea} rows={1} maxLength={1000} value={value}
      aria-label="Your question" placeholder={domain === 'news' ? 'Ask about the news' : 'Ask about the research'}
      onChange={event => setValue(event.target.value)}
      onKeyDown={event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
      }} />
    <div className="composer-controls">
      {domain === 'news' && <details ref={menu} className="perspectives">
        <summary className="quiet">{perspectives.find(([key]) => key === sentiment)?.[1]} <span aria-hidden="true">⌄</span></summary>
        <div className="perspective-menu">{perspectives.map(([key, label]) => <button type="button" key={key}
          className={key} aria-pressed={key === sentiment}
          onClick={() => { setSentiment(key); menu.current.open = false; }}>{label}</button>)}</div>
      </details>}
      <div className="segmented mode-switch" role="group" aria-label="Response mode" data-mode={mode}>
        <span className="mode-thumb" aria-hidden="true" />
        {[['instant', 'Instant Brief'], ['summary', 'AI Summary']].map(([key, label]) =>
          <button type="button" key={key} aria-pressed={mode === key} onClick={() => setMode(key)}>{label}</button>)}
      </div>
      <button id="send" type="submit" disabled={busy || !value.trim()} aria-label={busy ? 'Working' : 'Send question'}>
        {busy ? <span className="spinner" /> : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V4M5 11l7-7 7 7" /></svg>}
      </button>
    </div>
  </form>;
}
