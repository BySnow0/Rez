import React from 'react';
import { Link } from 'react-router-dom';

const NotFound = () => (
  <div className="animate-fade-in glass-card" style={{ textAlign: 'center', padding: '56px 24px' }}>
    <h1 style={{ fontSize: '2rem', marginBottom: '8px' }}>Page not found</h1>
    <p className="muted" style={{ margin: '0 0 24px' }}>This page doesn’t exist.</p>
    <Link to="/" className="secondary-btn" style={{ maxWidth: '220px', margin: '0 auto' }}>Go home</Link>
  </div>
);

export default NotFound;
