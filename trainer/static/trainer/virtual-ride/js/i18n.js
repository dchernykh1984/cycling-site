'use strict';
/* ---------------- Слова страницы: t(), формы числа, единицы и перевод разметки ---------------- */
// t(key, { name }) fills {name}; a key missing in a language falls back to Russian, then to the key. The words are
// the page's language's, or another's when named (an event's words go out in all three)
function t(key, vars, lang = LANG) {
  const s = (TEXT[lang][key] != null ? TEXT[lang] : TEXT.ru)[key] ?? key;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)) : s;
}
const tr = t; // the same, for the functions that keep the ride time in a local `t`
const langPath = p => p.replace(/^\/(ru|kk|en)\//, '/' + LANG + '/'); // a site address in the language of the page
const PLURAL = new Intl.PluralRules(LOCALE);
function tn(key, n) { const f = t(key); return typeof f === 'string' ? f : (f[PLURAL.select(n)] || f.other); }
const L = o => o[LANG] || o.ru; // a name in the route catalogue: { ru, kk, en }
// a word written in the world -- a sign, a canopy, a pylon: { ru, kk, en } in the page's language, the one the ride
// started in, whatever language it has in life (#804); a logo, one string for all three, as the place writes it
const written = v => (v == null ? '' : typeof v === 'string' ? v : L(v));
const lc = s => LANG === 'en' ? s : s.toLowerCase(); // a type name inside a sentence
const numF = (v, d, lang = LANG) => v.toFixed(d).replace('.', lang === 'en' ? '.' : ',');
// a day in words, by the options of toLocaleString. Chrome names Kazakh among its languages but carries no Kazakh dates
// ("M12 24, Thu 07:00"): the page writes them itself as Safari does, the year first, the month always short
const KK_MONTHS = ['қаң.', 'ақп.', 'нау.', 'сәу.', 'мам.', 'мау.', 'шіл.', 'там.', 'қыр.', 'қаз.', 'қар.', 'жел.'], KK_DAYS = ['жс', 'дс', 'сс', 'ср', 'бс', 'жм', 'сб'];
function dateWords(d, o) {
  if (LANG !== 'kk') return d.toLocaleString(LOCALE, o);
  const z = v => String(v).padStart(2, '0');
  if (o.month === '2-digit') return [z(d.getDate()), z(d.getMonth() + 1), z(d.getFullYear() % 100)].join('.');
  return (o.year ? d.getFullYear() + ' ' : '') + d.getDate() + ' ' + KK_MONTHS[d.getMonth()] + (o.weekday ? ', ' + KK_DAYS[d.getDay()] : '') + (o.hour ? ', ' + z(d.getHours()) + ':' + z(d.getMinutes()) : '');
}
const durLabel = sec => sec < 60 ? sec + ' ' + t('u.s') : sec < 3600 ? sec / 60 + ' ' + t('u.min') : sec / 3600 + ' ' + t('u.h');
document.documentElement.lang = LANG; document.title = t('title');
document.querySelectorAll('[data-t]').forEach(el => { el.textContent = t(el.dataset.t); });
document.querySelectorAll('[data-t-label]').forEach(el => el.setAttribute('aria-label', t(el.dataset.tLabel)));
document.querySelectorAll('[data-t-alt]').forEach(el => el.setAttribute('alt', t(el.dataset.tAlt)));
document.querySelectorAll('#mpDelay option:not([data-t])').forEach(o => { o.textContent = t('mp.startIn', { t: durLabel(+o.value) }); });
const fmt1 = v => numF(v, 1);
