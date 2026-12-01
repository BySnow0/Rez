import React from 'react';
import { Link } from 'react-router-dom';
import api from '../api';
import usePoll from '../hooks/usePoll';
import ProgressiveImage from './ProgressiveImage';
import { PROTECTIONS } from '../data/protections';

const fmt = (n) => (typeof n === 'number' ? n.toLocaleString('en-US') : '—');

const fetchHome = async () => {
  const [stats, status, security] = await Promise.all([api.getBotStats(), api.getBotStatus(), api.getSecurity()]);
  return { stats, status, security };
};

const DashboardHome = () => {
  const { data, error, loading } = usePoll(fetchHome, 20000);
  const online = !error && data?.status?.status === 'online';

  return (
    <div className="animate-fade-in bento-grid">
      {/* Intro */}
      <div className="glass-card">
        <div className="hero-row">
          <ProgressiveImage
            src="/images/bot_icon.jpg"
            placeholder="rgba(255,255,255,0.05)"
            alt="Rez"
            style={{ width: '72px', height: '72px', borderRadius: '18px', backgroundColor: '#18181b', flexShrink: 0 }}
          />
          <div>
            <h1 className="sand-text" style={{ fontSize: '2rem', margin: 0 }}>Rez</h1>
            <div className="status-line" style={{ marginTop: '6px', color: online ? '#23a559' : '#ed4245' }}>
              <span className={`status-dot ${online ? 'status-dot-pulse' : ''}`} style={{ background: online ? '#23a559' : '#ed4245' }} />
              {loading ? 'Checking…' : online ? 'Online' : 'Offline'}
            </div>
          </div>
        </div>
        <p className="hero-tagline" style={{ marginBottom: '18px' }}>
          Rez keeps your Discord server safe. It stops raids, nukes, spam and scam links on its own —
          and it also does moderation, tickets, giveaways and a fun economy.
        </p>
        <Link className="secondary-btn" to="/security">See how it protects you</Link>
      </div>

      {/* Numbers */}
      <div className="glass-card">
        <div className="stat-row">
          <div className="stat-tile">
            <div className="stat-number">{fmt(data?.security?.total)}</div>
            <div className="stat-caption">Threats blocked</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{fmt(data?.stats?.servers)}</div>
            <div className="stat-caption">Servers</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{online ? data?.stats?.uptime : '—'}</div>
            <div className="stat-caption">Online for</div>
          </div>
        </div>
        {error && !loading && (
          <p className="notice" style={{ marginTop: '16px', marginBottom: 0 }}>
            The bot is offline right now. The numbers come back when it’s running.
          </p>
        )}
      </div>

      {/* What it does */}
      <div className="glass-card">
        <h3 className="section-title">What Rez does</h3>
        <div className="feature-grid">
          {PROTECTIONS.map((p) => (
            <div key={p.id} className="feature-card">
              <h4>{p.title}</h4>
              <p>{p.short}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Start */}
      <div className="glass-card">
        <h3 className="section-title">Get started</h3>
        <ol className="steps">
          <li><span className="step-n">1</span><span>Add Rez with the <b style={{ color: 'var(--text-primary)' }}>Add to Server</b> button at the top.</span></li>
          <li><span className="step-n">2</span><span>In your server settings, drag Rez’s role to the top of the list.</span></li>
          <li><span className="step-n">3</span><span>Type <span className="cmd-chip" style={{ marginTop: 0 }}>/setup</span> — protection turns on.</span></li>
          <li><span className="step-n">4</span><span>Type <span className="cmd-chip" style={{ marginTop: 0 }}>/security</span> to see your score.</span></li>
        </ol>
      </div>

    </div>
  );
};

export default DashboardHome;
