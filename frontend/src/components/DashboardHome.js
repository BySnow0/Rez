import React from 'react';
import { Link } from 'react-router-dom';
import api from '../api';
import { LINKS } from '../config';
import usePoll from '../hooks/usePoll';
import ProgressiveImage from './ProgressiveImage';
import TiltCard from './TiltCard';
import updates from '../data/UpdatesData';
import { PROTECTIONS } from '../data/protections';

const fmt = (n) => (typeof n === 'number' ? n.toLocaleString('en-US') : '—');

const fetchHome = async () => {
  const [stats, status, security] = await Promise.all([api.getBotStats(), api.getBotStatus(), api.getSecurity()]);
  return { stats, status, security };
};

const DashboardHome = () => {
  const { data, error, loading } = usePoll(fetchHome, 20000);
  const online = !error && data?.status?.status === 'online';
  const stats = data?.stats;
  const security = data?.security;

  return (
    <div className="animate-fade-in bento-grid">
      {/* Hero */}
      <div className="glass-card">
        <div className="hero-row">
          <ProgressiveImage
            src="/images/bot_icon.jpg"
            placeholder="rgba(255,255,255,0.05)"
            alt="Rez"
            style={{ width: '84px', height: '84px', borderRadius: '20px', backgroundColor: '#18181b', flexShrink: 0 }}
          />
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <h1 className="sand-text" style={{ fontSize: '2rem', margin: 0 }}>Rez</h1>
              <span className="badge">Security</span>
            </div>
            <div className="status-line" style={{ marginTop: '8px', color: online ? '#23a559' : '#ed4245' }}>
              <span className={`status-dot ${online ? 'status-dot-pulse' : ''}`} style={{ background: online ? '#23a559' : '#ed4245' }} />
              {loading ? 'Checking…' : online ? 'Online' : 'Offline'}
              {online && data?.status?.latency != null && <span className="muted" style={{ fontWeight: 500 }}>· {data.status.latency} ms</span>}
            </div>
          </div>
        </div>
        <p className="hero-tagline">
          The security-first Discord bot. Rez stops nukes, raids, spam and scam links before they hurt your
          community — and still brings moderation, tickets, giveaways and an economy.
        </p>
        <div className="btn-row">
          <a className="primary-btn" href={LINKS.INVITE} target="_blank" rel="noopener noreferrer">Add to server</a>
          <Link className="secondary-btn" to="/security">How it protects you</Link>
        </div>
      </div>

      {/* Live numbers */}
      <TiltCard className="glass-card">
        <h3 className="section-title">Live</h3>
        <div className="stat-row">
          <div className="stat-tile">
            <div className="stat-number">{fmt(security?.total)}</div>
            <div className="stat-caption">Threats blocked</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{fmt(security?.last24h)}</div>
            <div className="stat-caption">Last 24 hours</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{fmt(security?.protectedServers)}</div>
            <div className="stat-caption">Protected servers</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{fmt(stats?.servers)}</div>
            <div className="stat-caption">Servers</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number">{fmt(stats?.users)}</div>
            <div className="stat-caption">Members</div>
          </div>
          <div className="stat-tile">
            <div className="stat-number" style={{ fontSize: '1.1rem', lineHeight: '1.9rem' }}>{online ? stats?.uptime : '—'}</div>
            <div className="stat-caption">Uptime</div>
          </div>
        </div>
        {error && !loading && (
          <p className="notice" style={{ marginTop: '16px', marginBottom: 0 }}>
            Can't reach the bot right now — numbers will appear when it's back online.
          </p>
        )}
      </TiltCard>

      {/* Protections */}
      <div className="glass-card">
        <h3 className="section-title">Protection</h3>
        <div className="feature-grid">
          {PROTECTIONS.map((p) => (
            <div key={p.id} className="feature-card">
              <h4>{p.title}</h4>
              <p>{p.summary}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Getting started */}
      <div className="glass-card">
        <h3 className="section-title">Protected in one minute</h3>
        <ol className="steps">
          <li><span className="step-n">1</span><span><a href={LINKS.INVITE} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--text-primary)' }}>Add Rez</a> and drag its role to the top of the role list.</span></li>
          <li><span className="step-n">2</span><span>Run <span className="cmd-chip" style={{ marginTop: 0 }}>/setup</span> — AutoMod, anti-raid, logs and (for the owner) anti-nuke turn on.</span></li>
          <li><span className="step-n">3</span><span>Check <span className="cmd-chip" style={{ marginTop: 0 }}>/security</span> for your score and what to improve.</span></li>
        </ol>
      </div>

      {/* Updates */}
      <TiltCard className="glass-card">
        <h3 className="section-title">Latest updates</h3>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          {updates.slice(0, 3).map((u) => (
            <div key={u.id} style={{ borderLeft: '2px solid #27272a', paddingLeft: '16px' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '4px' }}>{u.date}</div>
              <div style={{ fontWeight: 600, marginBottom: '4px' }}>{u.title}</div>
              <div style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>{u.description}</div>
            </div>
          ))}
        </div>
      </TiltCard>
    </div>
  );
};

export default DashboardHome;
