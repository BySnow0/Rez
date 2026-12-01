// What Rez protects against — written in plain words for the home and security pages.

export const PROTECTIONS = [
  {
    id: 'antinuke',
    title: 'Anti-nuke',
    short: 'Stops anyone who tries to wreck the server, even an admin.',
    long: 'If someone starts deleting channels or roles, or banning lots of people, Rez takes away their powers right away and tells the owner.',
    command: '/antinuke enable',
    note: 'Only the server owner can turn it on or off.',
  },
  {
    id: 'antiraid',
    title: 'Anti-raid',
    short: 'Notices when lots of accounts join at once and locks the doors.',
    long: 'When a wave of accounts joins in a few seconds, Rez closes the channels (or kicks the raiders) and reopens everything when it’s over.',
    command: '/antiraid enable',
  },
  {
    id: 'automod',
    title: 'AutoMod',
    short: 'Deletes spam, scam links and bad words automatically.',
    long: 'Removes spam, repeated messages, mass pings, invite links, fake Discord or Steam links and any words you ban.',
    command: '/automod enable',
  },
  {
    id: 'verification',
    title: 'Verification',
    short: 'New members answer a quick question before getting in.',
    long: 'Newcomers press a button and solve a simple sum. That keeps most bots out.',
    command: '/verification setup',
  },
  {
    id: 'cases',
    title: 'Moderation',
    short: 'Warn, mute, kick and ban — every action is saved.',
    long: 'Each action gets a number so you can look it up later. Too many warnings and Rez punishes automatically.',
    command: '/warn',
  },
  {
    id: 'logs',
    title: 'Logs',
    short: 'Keeps a record of everything important that happens.',
    long: 'Deleted and edited messages, people joining and leaving, bans and role changes all go to one private channel.',
    command: '/config logs',
  },
];

export const EVENT_LABELS = {
  nuke_attempt: 'Nuke attempt stopped',
  unauthorized_bot: 'Unapproved bot removed',
  raid_detected: 'Raid detected',
  raid_kick: 'Raider kicked',
  young_account: 'New account blocked',
  captcha_failed: 'Failed verification',
  manual_lockdown: 'Server locked by staff',
  automod_spam: 'Spam removed',
  automod_duplicates: 'Repeated message removed',
  automod_mentions: 'Mass ping removed',
  automod_invites: 'Invite link removed',
  automod_links: 'Link removed',
  automod_caps: 'Shouting removed',
  automod_scam: 'Scam link removed',
  automod_bad_words: 'Banned word removed',
};

export const eventLabel = (kind) => EVENT_LABELS[kind] || kind.replace(/_/g, ' ');
