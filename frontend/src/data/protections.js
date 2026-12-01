// What Rez protects against — shown on the home and security pages.

export const PROTECTIONS = [
  {
    id: 'antinuke',
    title: 'Anti-nuke',
    summary: 'Stops anyone — even an admin — who mass-deletes channels, roles or bans members.',
    details: [
      'Watches the audit log in real time',
      'Strips dangerous roles, kicks or bans the attacker',
      'DMs the server owner instantly',
      'Only the owner can change it, so a hijacked admin can’t switch it off',
    ],
    command: '/antinuke enable',
  },
  {
    id: 'antiraid',
    title: 'Anti-raid',
    summary: 'Detects join floods and locks the server or kicks raiders automatically.',
    details: [
      'Configurable joins-per-seconds trigger',
      'Lockdown restores every channel exactly as it was',
      'Blocks throwaway accounts younger than N days',
    ],
    command: '/antiraid enable',
  },
  {
    id: 'automod',
    title: 'AutoMod',
    summary: 'Removes spam, scam links, mass mentions, invites and banned words.',
    details: [
      'Detects fake Discord/Steam/Nitro domains',
      'Delete, warn or timeout — your choice',
      'Exempt roles and channels',
    ],
    command: '/automod enable',
  },
  {
    id: 'verification',
    title: 'Verification',
    summary: 'New members solve a quick captcha before they can see the server.',
    details: ['Button + captcha modal', 'Survives bot restarts', 'Works with anti-raid account-age gate'],
    command: '/verification setup',
  },
  {
    id: 'cases',
    title: 'Moderation cases',
    summary: 'Every warn, timeout, kick and ban is numbered and kept per server.',
    details: ['Auto punishment after N warnings', 'Temporary bans that lift themselves', 'Full history per member'],
    command: '/warnings @user',
  },
  {
    id: 'logs',
    title: 'Server logs',
    summary: 'Deleted and edited messages, joins, bans, role and permission changes.',
    details: ['Admin-permission grants highlighted', 'Ticket transcripts saved', 'Every security action recorded'],
    command: '/config logs #channel',
  },
];

export const EVENT_LABELS = {
  nuke_attempt: 'Nuke attempt stopped',
  unauthorized_bot: 'Unapproved bot removed',
  raid_detected: 'Raid detected',
  raid_kick: 'Raider kicked',
  young_account: 'New account blocked',
  captcha_failed: 'Failed captcha',
  manual_lockdown: 'Manual lockdown',
  automod_spam: 'Spam removed',
  automod_duplicates: 'Repeated message removed',
  automod_mentions: 'Mass mention removed',
  automod_invites: 'Invite link removed',
  automod_links: 'Link removed',
  automod_caps: 'Caps spam removed',
  automod_scam: 'Scam link removed',
  automod_bad_words: 'Banned word removed',
};

export const eventLabel = (kind) => EVENT_LABELS[kind] || kind.replace(/_/g, ' ');
