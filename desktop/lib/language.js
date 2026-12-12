// The app's language and its member's account's (issue #618): the app speaks what the account does, and a language
// chosen in the app's menu becomes the account's -- so the app, the site and the account's mails speak one.
// kept: the app's language for the member; toSend: one chosen in the app the site has not taken yet (offline, or a
// site a version behind); account: what the site says the account speaks, "" while it follows its pages'.
// riding: the page is not in its menu -- a ride is never loaded again in another language, and nothing is kept for it
// meanwhile, so the page's next asking, from its menu, still finds the account's another and takes it.
// The answer: { send } -- the member's latest word is the app's, the account to follow it -- or { adopt } -- the
// account's, changed on the site since -- or neither.
export function reconcile({ kept, toSend, account, languages, riding = false }) {
  if (languages.includes(toSend)) return toSend === account ? { sent: true } : { send: toSend };
  return languages.includes(account) && account !== kept && !riding ? { adopt: account } : {};
}
