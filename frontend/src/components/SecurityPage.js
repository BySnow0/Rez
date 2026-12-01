import React from 'react';
import api from '../api';
import usePoll from '../hooks/usePoll';
import { PROTECTIONS, eventLabel } from '../data/protections';

const ago = (seconds) => {
  const diff = Math.max(0, Date.now() / 1000 - seconds);
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
};

const SecurityPage = () => {
  const { data, error, loading } = usePoll(api.getSecurity, 15000);
  const kinds = Object.entries(data?.byKind || {});
  const max = Math.max(1, ...kinds.map(([, n]) => n));

  return (
    <div className="animate-fade-in bento-grid">
      <div className="glass-card">
        <h1 className="text-gradient" style={{ fontSize: '2.2rem', marginBottom: '10px' }}>Security</h1>
        <p className="muted" style={{ margin: 0, lineHeight: 1.55 }}>
          Rez watches your server around the clock. Every protection is off until you turn it on — run
          <span className="cmd-chip" style={{ margin: '0 6px' }}>/setup</span>to enable the recommended set.
        </p>
      </div>

      <div className="glass-card">
        <h3 className="section-title">Activity</h3>
        {error && !data ? (
          <p className="notice" style={{ margin: 0 }}>The bot is offline, so live activity isn't available.</p>
        ) : (
          <>
            <div className="stat-row">
              <div className="stat-tile">
                <div className="stat-number">{loading ? '—' : (data?.total ?? 0).toLocaleString('en-US')}</div>
                <div className="stat-caption">Threats blocked</div>
              </div>
              <div className="stat-tile">
                <div className="stat-number">{loading ? '—' : (data?.last24h ?? 0).toLocaleString('en-US')}</div>
                <div className="stat-caption">Last 24 hours</div>
              </div>
              <div className="stat-tile">
                <div className="stat-number">{loading ? '—' : (data?.cases ?? 0).toLocaleString('en-US')}</div>
                <div className="stat-caption">Moderation cases</div>
              </div>
            </div>

            {kinds.length > 0 && (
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
            )}

            {data?.recent?.length > 0 && (
              <>
                <h3 className="section-title" style={{ marginTop: '24px' }}>Most recent</h3>
                <div className="event-list">
                  {data.recent.map((ev, i) => (
                    <div key={i} className="event-row">
                      <span>{eventLabel(ev.kind)}</span>
                      <span className="when">{ago(ev.at)}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
            {!loading && data && data.total === 0 && (
              <p className="notice" style={{ marginTop: '16px', marginBottom: 0 }}>Nothing blocked yet — quiet is good.</p>
            )}
          </>
        )}
      </div>

      {PROTECTIONS.map((p) => (
        <div key={p.id} className="glass-card">
          <h2 style={{ fontSize: '1.15rem', marginBottom: '6px' }}>{p.title}</h2>
          <p className="muted" style={{ margin: '0 0 12px', lineHeight: 1.5 }}>{p.summary}</p>
          <ul style={{ margin: 0, paddingLeft: '18px', color: 'var(--text-secondary)', fontSize: '0.9rem', lineHeight: 1.7 }}>
            {p.details.map((d) => <li key={d}>{d}</li>)}
          </ul>
          <span className="cmd-chip">{p.command}</span>
        </div>
      ))}
    </div>
  );
};

export default SecurityPage;
