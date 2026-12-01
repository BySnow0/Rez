// API client for the bot's dashboard endpoints.
// Every function throws when the bot is unreachable, so pages can show a real "offline" state.

import axios from 'axios';
import { API_CONFIG } from './config';
import fallbackCommands from './data/commands.json';

const api = axios.create({ baseURL: API_CONFIG.BASE_URL, timeout: 6000 });

const get = async (path) => (await api.get(path)).data;

export const getBotStatus = () => get('/status');
export const getBotStats = () => get('/stats');
export const getBankData = () => get('/bank-data');
export const getSecurity = () => get('/security');

// Commands: live list from the bot, or the catalog exported at build time when offline.
export const getCommands = async () => {
  try {
    const live = await get('/commands');
    if (Array.isArray(live) && live.length) return { commands: live, live: true };
  } catch {
    // fall through to the bundled catalog
  }
  return { commands: fallbackCommands, live: false };
};

const apiMethods = { getBotStatus, getBotStats, getBankData, getSecurity, getCommands };
export default apiMethods;
