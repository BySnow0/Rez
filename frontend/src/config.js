// Frontend configuration. Override with REACT_APP_* variables at build time.

const CLIENT_ID = process.env.REACT_APP_BOT_CLIENT_ID || '1465120268996444375';

// Exactly the permissions Rez needs (no Administrator). Generated from backend/cogs/utility.py.
const PERMISSIONS = '1392509316342';

export const API_CONFIG = {
  BASE_URL: process.env.REACT_APP_API_URL || 'http://localhost:3001/api',
};

export const LINKS = {
  INVITE: `https://discord.com/oauth2/authorize?client_id=${CLIENT_ID}&permissions=${PERMISSIONS}&scope=bot%20applications.commands`,
  GITHUB: 'https://github.com/BySnow0/Rez',
};
