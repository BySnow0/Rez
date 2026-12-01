import React, { useEffect, useMemo, useState } from 'react';
import api from '../api';
import { useToast } from '../context/ToastContext';

const CATEGORIES = ['Security', 'Setup', 'Moderation', 'Tickets', 'Giveaways', 'Economy', 'Casino', 'Levels', 'Utility'];

// One-line descriptions for commands that have several options.
const GROUP_INFO = {
  '/antinuke': 'Stop anyone from wrecking the server.',
  '/antiraid': 'Lock the server when lots of accounts join at once.',
  '/automod': 'Delete spam, scam links and banned words.',
  '/verification': 'Make new members answer a question first.',
  '/config': 'Change Rez’s settings for this server.',
  '/ticket': 'Private help channels with the staff.',
  '/giveaway': 'Run a giveaway with an Enter button.',
};

// Turn the flat command list into rows: single commands, or one row per command group.
const toRows = (items) => {
  const byRoot = new Map();
  items.forEach((c) => {
    const root = c.name.split(' ')[0];
    if (!byRoot.has(root)) byRoot.set(root, []);
    byRoot.get(root).push(c);
  });
  return [...byRoot.entries()].map(([root, list]) => (list.length === 1 && list[0].name === root
    ? { name: root, description: list[0].description, role: list[0].role, options: [] }
    : {
      name: root,
      description: GROUP_INFO[root] || list[0].description,
      role: list.every((c) => c.role === 'admin') ? 'admin' : 'user',
      options: list.sort((a, b) => a.name.localeCompare(b.name)),
    }));
};

const CommandRow = ({ row, showStaff, onCopy }) => {
  const [open, setOpen] = useState(false);
  const isGroup = row.options.length > 0;
  return (
    <div>
      <button type="button" className="cmd-row" onClick={() => (isGroup ? setOpen(!open) : onCopy(row.name))}>
        <span className="cmd-name">
          {row.name}
          {isGroup && <span className="cmd-more">{open ? '−' : `+${row.options.length}`}</span>}
        </span>
        <span className="cmd-desc">
          {row.description}
          {showStaff && row.role === 'admin' && <span className="staff-tag">staff</span>}
        </span>
      </button>
      {open && (
        <div className="cmd-options">
          {row.options.map((o) => (
            <button key={o.name} type="button" className="cmd-row small" onClick={() => onCopy(o.name)}>
              <span className="cmd-name">{o.name}</span>
              <span className="cmd-desc">{o.description}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

const CommandsList = () => {
  const [commands, setCommands] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const { addToast } = useToast();

  useEffect(() => {
    let alive = true;
    api.getCommands().then(({ commands: list }) => {
      if (!alive) return;
      setCommands(list.filter((c) => c.role !== 'owner'));
      setLoading(false);
    });
    return () => { alive = false; };
  }, []);

  const sections = useMemo(() => {
    const q = search.trim().toLowerCase();
    const matches = commands.filter((c) =>
      (category === 'All' || c.category === category)
      && (!q || `${c.name} ${c.description}`.toLowerCase().includes(q)));
    return CATEGORIES
      .map((cat) => {
        const items = matches.filter((c) => c.category === cat);
        return { cat, rows: toRows(items), staffOnly: items.length > 0 && items.every((c) => c.role === 'admin') };
      })
      .filter((s) => s.rows.length);
  }, [commands, search, category]);

  const copy = (name) => {
    navigator.clipboard?.writeText(name);
    addToast(`Copied ${name}`);
  };

  return (
    <div className="animate-fade-in bento-grid">
      <div className="glass-card">
        <h1 className="text-gradient" style={{ fontSize: '2.2rem', marginBottom: '8px' }}>Commands</h1>
        <p className="muted" style={{ margin: '0 0 18px' }}>Type <b>/</b> in Discord to use them. Click one to copy it.</p>
        <input className="search-input" type="text" placeholder="Search…" value={search}
          onChange={(e) => setSearch(e.target.value)} />
        <div className="chip-row" style={{ marginTop: '14px' }}>
          {['All', ...CATEGORIES].map((c) => (
            <button key={c} className={`chip ${category === c ? 'active' : ''}`} onClick={() => setCategory(c)}>{c}</button>
          ))}
        </div>
      </div>

      {loading && <div className="glass-card skeleton-card shimmer-sweep" />}

      {sections.map(({ cat, rows, staffOnly }) => (
        <div key={cat} className="glass-card" style={{ padding: '18px 12px' }}>
          <h3 className="section-title" style={{ padding: '0 10px' }}>
            {cat}{staffOnly && <span className="staff-tag">staff only</span>}
          </h3>
          <div className="cmd-list">
            {rows.map((row) => <CommandRow key={row.name} row={row} showStaff={!staffOnly} onCopy={copy} />)}
          </div>
        </div>
      ))}

      {!loading && sections.length === 0 && (
        <div className="glass-card" style={{ textAlign: 'center', padding: '40px' }}>
          <p className="muted" style={{ margin: 0 }}>Nothing found.</p>
        </div>
      )}
    </div>
  );
};

export default CommandsList;
