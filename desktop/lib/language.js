// The app's language and its member's account's (issue #618): the app speaks what the account does, and a language
// chosen in the app's menu becomes the account's -- so the app, the site and the account's mails speak one.
// kept: the app's language for the member; toSend: one chosen in the app the site has not taken yet (offline, or a
// site a version behind); account: what the site says the account speaks, "" while it follows its pages'.
// The answer: { send } -- the member's latest word is the app's, the account to follow it -- or { adopt } -- the
// account's, changed on the site since -- or neither.
export function reconcile({ kept, toSend, account, languages }) {
  if (languages.includes(toSend)) return toSend === account ? { sent: true } : { send: toSend };
  return languages.includes(account) && account !== kept ? { adopt: account } : {};
}
