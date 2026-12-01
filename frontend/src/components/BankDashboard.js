import React from 'react';
import api from '../api';
import usePoll from '../hooks/usePoll';

const medals = ['🥇', '🥈', '🥉'];

const BankDashboard = () => {
  const { data, error, loading } = usePoll(api.getBankData, 15000);

  if (loading) {
    return (
      <div className="animate-fade-in bento-grid">
        <div className="glass-card shimmer-sweep skeleton-card" />
        <div className="glass-card shimmer-sweep skeleton-card" />
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="animate-fade-in">
        <div className="glass-card" style={{ textAlign: 'center', padding: '56px 24px' }}>
          <h2 style={{ marginBottom: '8px' }}>Bot offline</h2>
          <p className="muted" style={{ margin: 0 }}>Economy stats appear when the bot is running.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-in bento-grid">
      <div className="glass-card">
        <h1 className="text-gradient" style={{ fontSize: '2.2rem', marginBottom: '8px' }}>Economy</h1>
        <p className="muted" style={{ margin: 0 }}>
          One wallet across every server. Earn with <span className="cmd-chip" style={{ margin: 0 }}>/work</span>{' '}
          <span className="cmd-chip" style={{ margin: 0 }}>/daily</span>, spend it in the shop or the casino.
        </p>
      </div>

      <div className="glass-card">
        <div className="stat-row">
          <div className="stat-tile">
            <div className="stat-number">${data.totalCoins.toLocaleString('en-US')}</div>
            <div className="stat-caption">In circulation</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">${Math.round(data.averageBalance).toLocaleString('en-US')}</div>
            <div className="stat-caption">Average wallet</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{data.totalUsers.toLocaleString('en-US')}</div>
            <div className="stat-caption">Wallets</div>
          </div>
        </div>
      </div>

      <div className="glass-card">
        <h3 className="section-title">Richest users</h3>
        {data.topUsers.length === 0 ? (
          <p className="muted" style={{ textAlign: 'center', margin: '12px 0' }}>Nobody has earned anything yet.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {data.topUsers.map((u, i) => (
              <div key={u.id} className="leader-row">
                <span className="who">
                  <span style={{ width: '26px', textAlign: 'center' }}>{medals[i] || `#${i + 1}`}</span>
                  {u.avatar ? <img src={u.avatar} alt="" /> : <span className="avatar-ph" />}
                  {u.name}
                </span>
                <span className="amount">${u.balance.toLocaleString('en-US')}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default BankDashboard;
