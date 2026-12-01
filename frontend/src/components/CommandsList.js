import React, { useEffect, useMemo, useState } from 'react';
import api from '../api';
import { useToast } from '../context/ToastContext';

const ROLES = [
  { id: 'all', label: 'All' },
  { id: 'user', label: 'Everyone' },
  { id: 'admin', label: 'Staff' },
];

const CATEGORY_ORDER = ['Security', 'Setup', 'Moderation', 'Tickets', 'Giveaways', 'Economy', 'Casino', 'Levels', 'Utility'];

const CommandsList = () => {
  const [commands, setCommands] = useState([]);
  const [live, setLive] = useState(true);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [role, setRole] = useState('all');
  const [category, setCategory] = useState('All');
  const { addToast } = useToast();

  useEffect(() => {
    let alive = true;
    api.getCommands().then(({ commands: list, live: isLive }) => {
      if (!alive) return;
      setCommands(list.filter((c) => c.role !== 'owner'));
      setLive(isLive);
      setLoading(false);
    });
    return () => { alive = false; };
  }, []);

  const categories = useMemo(() => {
    const present = new Set(commands.map((c) => c.category));
    return ['All', ...CATEGORY_ORDER.filter((c) => present.has(c))];
  }, [commands]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return commands
      .filter((c) => role === 'all' || c.role === role)
      .filter((c) => category === 'All' || c.category === category)
      .filter((c) => !q || `${c.name} ${c.usage} ${c.description} ${c.category}`.toLowerCase().includes(q))
      .sort((a, b) => CATEGORY_ORDER.indexOf(a.category) - CATEGORY_ORDER.indexOf(b.category) || a.name.localeCompare(b.name));
  }, [commands, role, category, search]);

  const copy = (name) => {
    navigator.clipboard?.writeText(name);
    addToast(`Copied ${name}`);
  };

  return (
    <div className="animate-fade-in">
      <div className="glass-card" style={{ marginBottom: '16px' }}>
        <h1 className="text-gradient" style={{ fontSize: '2.2rem', marginBottom: '8px' }}>Commands</h1>
        <p className="muted" style={{ margin: '0 0 18px' }}>
          {commands.length} commands · every one works as a <b>/slash</b> command or with the <b>!</b> prefix. Click to copy.
        </p>
        <input
          className="search-input"
          type="text"
          placeholder="Search commands…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <div className="chip-row" style={{ marginTop: '14px' }}>
          {ROLES.map((r) => (
            <button key={r.id} className={`chip ${role === r.id ? 'active' : ''}`} onClick={() => setRole(r.id)}>{r.label}</button>
          ))}
        </div>
        <div className="chip-row" style={{ marginTop: '10px' }}>
          {categories.map((c) => (
            <button key={c} className={`chip ${category === c ? 'active' : ''}`} onClick={() => setCategory(c)}>{c}</button>
          ))}
        </div>
        {!live && !loading && (
          <p className="notice" style={{ marginTop: '14px', marginBottom: 0 }}>Bot offline — showing the bundled command list.</p>
        )}
      </div>

      <div className="bento-grid">
        {loading
          ? [1, 2, 3].map((i) => <div key={i} className="glass-card skeleton-card shimmer-sweep" />)
          : filtered.map((cmd) => (
            <button key={cmd.name} type="button" className="glass-card cmd-card" onClick={() => copy(cmd.name)}>
              <div className="cmd-head">
                <span className="cmd-name">{cmd.name}</span>
                <span className={`role-tag ${cmd.role}`}>{cmd.role === 'admin' ? 'Staff' : 'Everyone'} · {cmd.category}</span>
              </div>
              <p className="cmd-desc">{cmd.description}</p>
              <span className="cmd-usage">{cmd.usage}</span>
            </button>
          ))}
      </div>

      {!loading && filtered.length === 0 && (
        <div className="glass-card" style={{ textAlign: 'center', padding: '40px' }}>
          <p className="muted" style={{ margin: 0 }}>No commands match.</p>
        </div>
      )}
    </div>
  );
};

export default CommandsList;
