import React, { useState, useEffect } from 'react';
import Navbar from './Navbar';
import LoadingScreen from './LoadingScreen';
import ParticlesBackground from './ParticlesBackground';
import CustomCursor from './CustomCursor';
import './Layout.css';

// Brief intro, shown once per browser session.
const INTRO_MS = 900;

const Layout = ({ children }) => {
  const [isLoading, setIsLoading] = useState(() => !sessionStorage.getItem('rez-intro-seen'));

  useEffect(() => {
    if (!isLoading) return undefined;
    const timer = setTimeout(() => {
      sessionStorage.setItem('rez-intro-seen', '1');
      setIsLoading(false);
    }, INTRO_MS);
    return () => clearTimeout(timer);
  }, [isLoading]);

  return (
    <div className="layout-container">
      <CustomCursor />
      {isLoading && <LoadingScreen />}

      {!isLoading && (
        <>
          <ParticlesBackground />
          <div className="animate-fade-in" style={{ width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative', zIndex: 1 }}>
            <header className="layout-header">
              <Navbar />
            </header>
            <main className="layout-content">
              <div className="content-wrapper">{children}</div>
            </main>
          </div>
        </>
      )}
    </div>
  );
};

export default Layout;
