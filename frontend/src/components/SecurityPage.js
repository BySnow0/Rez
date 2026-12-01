import React from 'react';
import api from '../api';
import usePoll from '../hooks/usePoll';
import { PROTECTIONS, eventLabel } from '../data/protections';

const ago = (seconds) => {
  const diff = Math.max(0, Date.now() / 1000 - seconds);
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`;
  return `${Math.floor(diff / 86400)} d ago`;
};

const SecurityPage = () => {
  const { data, error, loading } = usePoll(api.getSecurity, 15000);
  const kinds = Object.entries(data?.byKind || {}).slice(0, 6);
  const max = Math.max(1, ...kinds.map(([, n]) => n));

  return (
    <div className="animate-fade-in bento-grid">
      <div className="glass-card">
        <h1 className="text-gradient" style={{ fontSize: '2.2rem', marginBottom: '10px' }}>Security</h1>
        <p className="muted" style={{ margin: 0, lineHeight: 1.6 }}>
          Everything starts switched off. Type <span className="cmd-chip" style={{ margin: '0 4px' }}>/setup</span> in your
          server and Rez turns on the protection most servers need.
        </p>
      </div>

      {PROTECTIONS.map((p) => (
        <div key={p.id} className="glass-card">
          <h2 style={{ fontSize: '1.1rem', marginBottom: '8px' }}>{p.title}</h2>
          <p className="muted" style={{ margin: 0, lineHeight: 1.6 }}>{p.long}</p>
          {p.note && <p className="muted" style={{ margin: '8px 0 0', fontSize: '0.85rem' }}>{p.note}</p>}
          <span className="cmd-chip">{p.command}</span>
        </div>
      ))}

      <div className="glass-card">
        <h3 className="section-title">Blocked so far</h3>
        {error && !data ? (
          <p className="notice" style={{ margin: 0 }}>The bot is offline, so live numbers aren’t available.</p>
        ) : loading ? (
          <p className="muted" style={{ margin: 0 }}>Loading…</p>
        ) : data.total === 0 ? (
          <p className="notice" style={{ margin: 0 }}>Nothing yet — a quiet server is a good server.</p>
        ) : (
          <>
            <div className="stat-row two">
              <div className="stat-tile">
                <div className="stat-number">{data.total.toLocaleString('en-US')}</div>
                <div className="stat-caption">In total</div>
              </div>
              <div className="stat-tile">
                <div className="stat-number">{data.last24h.toLocaleString('en-US')}</div>
                <div className="stat-caption">Today</div>
              </div>
            </div>

            <div style={{ marginTop: '22px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
              {kinds.map(([kind, n]) => (
                <div key={kind}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.88rem' }}>
                    <span>{eventLabel(kind)}</span>
                    <span className="muted" style={{ fontVariantNumeric: 'tabular-nums' }}>{n.toLocaleString('en-US')}</span>
                  </div>
                  <div className="bar-track"><div className="bar-fill" style={{ width: `${(n / max) * 100}%` }} /></div>
                </div>
              ))}
            </div>

            {data.recent?.length > 0 && (
              <>
                <h3 className="section-title" style={{ marginTop: '24px' }}>Latest</h3>
                <div className="event-list">
                  {data.recent.slice(0, 5).map((ev, i) => (
                    <div key={i} className="event-row">
                      <span>{eventLabel(ev.kind)}</span>
                      <span className="when">{ago(ev.at)}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default SecurityPage;
