'use strict';
/* ---------------- Гонщики: стили, персонажи, форма и типы велосипедов ---------------- */
const STYLES = {
  climber: { name: 'Горняк', hint: 'сильнее на подъёмах' },
  sprinter: { name: 'Спринтер', hint: 'взрывной финиш' },
  rouleur: { name: 'Раздельщик', hint: 'ровный темп на равнине' },
  attacker: { name: 'Атакующий', hint: 'рваные ускорения' },
  allround: { name: 'Универсал', hint: 'без слабых мест' }
};
// a — основной цвет формы, b — узор, pat — тип узора. Никаких надписей и логотипов.
const CHARS = [
  { id: 'aybar', name: L({ ru: "Айбар", kk: "Айбар", en: "Aibar" }), style: 'climber', a: 0x1f4e8c, b: 0xeef2f6, pat: 'peaks', helmet: 0xeef2f6, bike: 0x1f4e8c, skin: 0xc68e62, shoe: 0xeef2f6, hair: 'none', mass: 64, size: .97 },
  { id: 'dana', female: true, name: L({ ru: "Дана", kk: "Дана", en: "Dana" }), style: 'sprinter', a: 0xc3323b, b: 0xe8a33a, pat: 'split', helmet: 0x1d2024, bike: 0x26292e, skin: 0xd9a77f, shoe: 0x1d2024, hair: 'pony', hairC: 0x2a1b12, mass: 62, size: .95 },
  { id: 'erlan', name: L({ ru: "Ерлан", kk: "Ерлан", en: "Erlan" }), style: 'rouleur', a: 0x33383f, b: 0xa8d03c, pat: 'sash', helmet: 0xa8d03c, bike: 0x33383f, skin: 0xb98159, shoe: 0x1d2024, hair: 'beard', hairC: 0x1f1610, mass: 80, size: 1.04, deep: true },
  { id: 'madina', female: true, name: L({ ru: "Мадина", kk: "Мадина", en: "Madina" }), style: 'attacker', a: 0x1f9aa3, b: 0xf07b5a, pat: 'hoops', helmet: 0xf07b5a, bike: 0xf4f6f8, skin: 0xe2b48c, shoe: 0xf4f6f8, hair: 'pony', hairC: 0x120c08, mass: 58, size: .94 },
  { id: 'timur', name: L({ ru: "Тимур", kk: "Тимур", en: "Timur" }), style: 'allround', a: 0xc28a2e, b: 0x2f4a33, pat: 'stripes', helmet: 0x2f4a33, bike: 0x2f4a33, skin: 0xa8734c, shoe: 0x1d2024, hair: 'none', mass: 72, size: 1 },
  { id: 'aliya', female: true, name: L({ ru: "Алия", kk: "Әлия", en: "Aliya" }), style: 'climber', a: 0x6d4fb0, b: 0xf4f6f8, pat: 'chevron', helmet: 0xf4f6f8, bike: 0x6d4fb0, skin: 0xd9a77f, shoe: 0x6d4fb0, hair: 'pony', hairC: 0x5a3a22, mass: 54, size: .93 },
  { id: 'nurzhan', name: L({ ru: "Нуржан", kk: "Нұржан", en: "Nurzhan" }), style: 'sprinter', a: 0xe0702c, b: 0x1c2f5a, pat: 'bands', helmet: 0x1c2f5a, bike: 0xe0702c, skin: 0xc0875a, shoe: 0xf4f6f8, hair: 'none', mass: 78, size: 1.03, deep: true },
  { id: 'saule', female: true, name: L({ ru: "Сауле", kk: "Сәуле", en: "Saule" }), style: 'allround', a: 0xf0c430, b: 0x2b2e33, pat: 'sun', helmet: 0x2b2e33, bike: 0x2b2e33, skin: 0xe8c09a, shoe: 0x2b2e33, hair: 'pony', hairC: 0x8a5a2b, mass: 60, size: .96 },
  { id: 'arman', name: L({ ru: "Арман", kk: "Арман", en: "Arman" }), style: 'rouleur', a: 0x17191c, b: 0xaab2bb, pat: 'pin', helmet: 0xaab2bb, bike: 0x17191c, skin: 0xb07a50, shoe: 0x17191c, hair: 'beard', hairC: 0x15100c, mass: 77, size: 1.02, deep: true },
  { id: 'zhanna', female: true, name: L({ ru: "Жанна", kk: "Жанна", en: "Zhanna" }), style: 'attacker', a: 0xb53f7a, b: 0x2aa39a, pat: 'diag', helmet: 0x2aa39a, bike: 0xb53f7a, skin: 0xd6a27a, shoe: 0xf4f6f8, hair: 'pony', hairC: 0x2a1b12, mass: 59, size: .95 },
  { id: 'ilyas', name: L({ ru: "Ильяс", kk: "Ілияс", en: "Ilyas" }), style: 'climber', a: 0x2c7a4b, b: 0x101214, pat: 'dots', helmet: 0x101214, bike: 0x2c7a4b, skin: 0xc68e62, shoe: 0x101214, hair: 'none', mass: 63, size: .97 },
  { id: 'kamila', female: true, name: L({ ru: "Камила", kk: "Камила", en: "Kamila" }), style: 'allround', a: 0x3d7bb6, b: 0xe9f1f8, pat: 'wave', helmet: 0xe9f1f8, bike: 0xe9f1f8, skin: 0xe2b48c, shoe: 0x3d7bb6, hair: 'pony', hairC: 0x1a120c, mass: 57, size: .94 }
];
// гонщик игрока: одна модель в форме UBT
const PLAYER_CH = { id: 'me', name: t('you'), style: 'allround', a: 0xEE6A1F, b: 0x17181a, pat: 'ornament', helmet: 0x17181a, stripe: 0xEE6A1F, glass: 0x101216, bike: 0x17181a, rim: 0xEE6A1F, deep: true, skin: 0xeec3a0, shoe: 0xf4f6f8, hair: 'none', mass: 75, size: 1, build: 1 };
const charById = id => CHARS.find(c => c.id === id) || PLAYER_CH;
// the kits a rider of the page's own may wear, in the maintainer's order (2026-11-30): the teams' first -- UBT's white
// and its orange, the default, Alatau Racing Team's, RideBikes', Sundaybike's, Dakam's, Almaty BroTeam's (2026-12-03) and
// Almaty's own team's (2026-12-31), each as its riders' photos show it: its colours, panels and the team's name, no
// sponsor's logo -- then each bot's
// jersey, helmet, shoes and bike, all of them on the rider's own figure, a woman's or a man's. A team's kit sets what it
// draws: `accent`/`accent2` its third and fourth colours, `stops` a jersey's colours from the collar down, `ink` its
// letters, `mark` the rider's colour in the race's lists where the jersey is white, `bust` a woman's figure's where the
// chest is not the main colour, `longSleeve`, `sock`, on the shorts `legBand` (the hem), `legStripe`, `legText`, and
// `lace` its second colour's lace over the jersey, the sleeves and the shorts, with `panel` down the front and
// `nameLines`, the team's name in lines, on it and high on the back above a race's number; `word` a name in the letters the
// jersey itself has (js/riders.js LETTERED), `rightLegWord` one down the outside of the right leg alone, `sleeveFlag`
// Kazakhstan's flag on the outside of either sleeve, `sleeveFade` a sleeve that goes over to the jersey's colour toward
// the shoulder, `trueBack` a back the desktop app draws as wide as it is drawn here
const KITS = {
  ubtwhite: { name: L({ ru: "UBT, белая", kk: "UBT, ақ", en: "UBT, white" }), over: { a: 0xf4f6f8, b: 0xEE6A1F, trim: 0xEE6A1F, pat: 'word', mark: 0xEE6A1F, chestText: 'UBT', backText: 'UBT', sleeve: 0xf4f6f8, sleeveTex: true, cuff: 0xEE6A1F, bib: 0xeff0ec, helmet: 0xf4f6f8, glass: 0xe0552a, mirror: true, bike: 0x5ccdb0, rim: 0x1c1f23, deep: true, shoe: 0xf4f6f8, sock: 0xf4f6f8 } },
  ubt: { name: L({ ru: "UBT, оранжевая", kk: "UBT, қызғылт сары", en: "UBT, orange" }), over: { a: 0xEE6A1F, b: 0x17181a, trim: 0x17181a, pat: 'ornament', sleeve: 0xEE6A1F, sleeveTex: true, cuff: 0xFFD21F, orn: 0xFFD21F, bib: 0x17181a, backText: 'UBT' } },
  alatau: { name: 'Alatau Racing Team', over: { a: 0xf2f4f6, b: 0x2f5a74, trim: 0xf2f4f6, pat: 'panels', mark: 0x2f5a74, accent: 0x4bb3d6, accent2: 0xf0c819, ink: 0xf8f9fa, sideText: ['alatau', 'RACING TEAM'], sleeve: 0xf2f4f6, longSleeve: true, bib: 0x2f5a74, legBand: 0xf0c819, legStripe: 0x4bb3d6, helmet: 0x1f4a60, glass: 0xd8c83a, mirror: true, bike: 0x17191c, rim: 0x1c1f23, deep: true, shoe: 0x1d2024, sock: 0x1d3550 } },
  ridebikes: { name: 'RideBikes', over: { a: 0xefe6cf, b: 0x2aa7a0, trim: 0x2aa7a0, pat: 'gradient', mark: 0xf07b2c, bust: 0xf2d595, stops: [[0, 0x2aa7a0], [.2, 0xefe6cf], [.45, 0xf3c457], [.66, 0xf07b2c], [.88, 0xd8392b], [1, 0x6a1a1a]], ink: 0x2aa7a0, backText: 'RIDE BIKES', sleeve: 0xefe6cf, sleeveTex: true, cuff: 0x2aa7a0, bib: 0x18191b, helmet: 0x26304a, glass: 0xd8402a, mirror: true, bike: 0x7fd6c8, rim: 0x1c1f23, deep: true, shoe: 0x2a2d33, sock: 0x5fb7c9 } },
  sundaybike: { name: 'Sundaybike', over: { a: 0xf4f6f8, b: 0x18191b, trim: 0xf4f6f8, pat: 'band', mark: 0xc8232c, accent: 0xc8232c, ink: 0xf8f9fa, bandText: 'SUNDAYBIKE', sideText: ['CYCLING TEAM'], sleeve: 0x18191b, bib: 0x18191b, legText: 'SUNDAYBIKE', helmet: 0xf4f6f8, glass: 0xe0682a, mirror: true, bike: 0xeef0f2, rim: 0x1c1f23, deep: true, shoe: 0xf4f6f8, sock: 0xf4f6f8 } },
  dakam: { name: 'Dakam', over: { a: 0x5a2c9e, b: 0xf08a2a, trim: 0xf08a2a, pat: 'fade', bust: 0xf08a2a, ink: 0xf8f9fa, backText: 'DAKAM', sleeve: 0x5a2c9e, sleeveTex: true, cuff: 0xf08a2a, bib: 0x5a2c9e, legText: 'DAKAM', helmet: 0xf4f6f8, glass: 0xe8742a, mirror: true, bike: 0x2b3fc9, rim: 0x1c1f23, deep: true, shoe: 0xf4f6f8, sock: 0x5a2c9e } },
  broteam: { name: 'Almaty BroTeam', over: { a: 0xb01e27, b: 0x5e0f14, trim: 0xb01e27, pat: 'lace', lace: true, panel: 0x262628, bust: 0x262628, ink: 0xf8f9fa, nameLines: ['Almaty', 'BroTeam'], sleeve: 0xb01e27, sleeveTex: true, cuff: 0x7a1219, bib: 0xb01e27, helmet: 0xf4f6f8, glass: 0xd8402a, mirror: true, bike: 0xc8405a, rim: 0x1c1f23, deep: true, shoe: 0xf4f6f8, sock: 0xf4f6f8 } },
  almaty: { name: L({ ru: "Сборная Алматы", kk: "Алматы құрамасы", en: "Almaty city team" }), over: { a: 0x565c66, b: 0xfed301, trim: 0x565c66, pat: 'city', ink: 0xf8f9fa, word: 'Almaty', sleeve: 0x4a4d54, sleeveFade: true, sleeveTex: true, cuff: 0xfed301, sleeveFlag: true, trueBack: true, bib: 0x4a5059, legBand: 0xfed301, rightLegWord: 'Almaty', helmet: 0x33383f, bike: 0x33383f, rim: 0x1c1f23, deep: true } }
};
const KIT_UBT = 'ubt';
const RIDER_KITS = [...Object.keys(KITS), ...CHARS.map(c => c.id)];
const FIGURE = { FEMALE: 'female', MALE: 'male' };
// the colours a rider may choose for the bike, the helmet, the glasses (the maintainer, 2026-12-25) and the gloves (#803)
// over their own: among them every bike's, helmet's and lens's of the riders and kits above, those the eye cannot tell
// apart -- the blacks, the whites -- once; a new kit's join them (tests/e2e/test_virtual_ride_colours.py). An id goes to the
// riders beside and stays with the settings: none is renamed
const RIDE_COLOURS = {
  black: { c: 0x17181a, name: L({ ru: "Чёрный", kk: "Қара", en: "Black" }) },
  anthracite: { c: 0x26292e, name: L({ ru: "Антрацитовый", kk: "Антрацит", en: "Anthracite" }) },
  graphite: { c: 0x33383f, name: L({ ru: "Графитовый", kk: "Графит", en: "Graphite" }) },
  silver: { c: 0xaab2bb, name: L({ ru: "Серебристый", kk: "Күміс түсті", en: "Silver" }) },
  white: { c: 0xf4f6f8, name: L({ ru: "Белый", kk: "Ақ", en: "White" }) },
  burgundy: { c: 0x6a1a24, name: L({ ru: "Бордовый", kk: "Қара қызыл", en: "Burgundy" }) },
  red: { c: 0xc3323b, name: L({ ru: "Красный", kk: "Қызыл", en: "Red" }) },
  scarlet: { c: 0xd8402a, name: L({ ru: "Алый", kk: "Алқызыл", en: "Scarlet" }) },
  raspberry: { c: 0xc8405a, name: L({ ru: "Малиновый", kk: "Таңқурай түсті", en: "Raspberry" }) },
  pink: { c: 0xf2a7c0, name: L({ ru: "Розовый", kk: "Қызғылт", en: "Pink" }) },
  magenta: { c: 0xb53f7a, name: L({ ru: "Пурпурный", kk: "Күлгін қызыл", en: "Magenta" }) },
  violet: { c: 0x6d4fb0, name: L({ ru: "Фиолетовый", kk: "Күлгін", en: "Violet" }) },
  ultramarine: { c: 0x2b3fc9, name: L({ ru: "Ультрамариновый", kk: "Ультрамарин", en: "Ultramarine" }) },
  blue: { c: 0x1f4e8c, name: L({ ru: "Синий", kk: "Көк", en: "Blue" }) },
  navy: { c: 0x1c2f5a, name: L({ ru: "Тёмно-синий", kk: "Қою көк", en: "Navy" }) },
  slate: { c: 0x26304a, name: L({ ru: "Сланцевый", kk: "Тақтатас түсті", en: "Slate" }) },
  steel: { c: 0x1f4a60, name: L({ ru: "Стальной синий", kk: "Болат көк", en: "Steel blue" }) },
  sky: { c: 0x4bb3d6, name: L({ ru: "Голубой", kk: "Көгілдір", en: "Sky blue" }) },
  turquoise: { c: 0x2aa39a, name: L({ ru: "Бирюзовый", kk: "Көкшіл жасыл", en: "Turquoise" }) },
  aqua: { c: 0x7fd6c8, name: L({ ru: "Аквамариновый", kk: "Аквамарин", en: "Aquamarine" }) },
  mint: { c: 0x5ccdb0, name: L({ ru: "Мятный", kk: "Жалбыз түсті", en: "Mint" }) },
  forest: { c: 0x2f4a33, name: L({ ru: "Тёмно-зелёный", kk: "Қою жасыл", en: "Dark green" }) },
  green: { c: 0x2c7a4b, name: L({ ru: "Зелёный", kk: "Жасыл", en: "Green" }) },
  lime: { c: 0xa8d03c, name: L({ ru: "Лаймовый", kk: "Лайм түсті", en: "Lime" }) },
  lemon: { c: 0xd8c83a, name: L({ ru: "Лимонный", kk: "Лимон түсті", en: "Lemon" }) },
  yellow: { c: 0xf0c430, name: L({ ru: "Жёлтый", kk: "Сары", en: "Yellow" }) },
  gold: { c: 0xc28a2e, name: L({ ru: "Золотистый", kk: "Алтын түсті", en: "Gold" }) },
  orange: { c: 0xee6a1f, name: L({ ru: "Оранжевый", kk: "Қызғылт сары", en: "Orange" }) },
  pumpkin: { c: 0xe0702c, name: L({ ru: "Тыквенный", kk: "Асқабақ түсті", en: "Pumpkin" }) },
  flame: { c: 0xe0552a, name: L({ ru: "Огненный", kk: "Жалын түсті", en: "Flame" }) },
  coral: { c: 0xf07b5a, name: L({ ru: "Коралловый", kk: "Маржан түсті", en: "Coral" }) }
};
// Популярные типы велосипедов: типичный вес, сопротивление качению (шины), посадка (аэродинамика), ширина шины на рисунке
const BIKE_TYPES = {
  road: { name: L({ ru: "Шоссейный", kk: "Шоссейлік", en: "Road" }), kg: 8.5, crr: .0045, aero: 1.0, tire: .021 },
  aero: { name: L({ ru: "Аэро-шоссейный", kk: "Аэро шоссейлік", en: "Aero road" }), kg: 8.0, crr: .0042, aero: .94, tire: .021 },
  tt: { name: L({ ru: "Разделочный (ТТ)", kk: "TT (жеке старт)", en: "Time trial (TT)" }), kg: 9.0, crr: .0042, aero: .8, tire: .02 },
  gravel: { name: L({ ru: "Гравийный", kk: "Гравел", en: "Gravel" }), kg: 9.8, crr: .0058, aero: 1.06, tire: .03 },
  hybrid: { name: L({ ru: "Гибрид / городской", kk: "Гибрид / қалалық", en: "Hybrid / city" }), kg: 13, crr: .0065, aero: 1.22, tire: .028 },
  mtb: { name: L({ ru: "Горный хардтейл", kk: "Тау хардтейлі", en: "Mountain hardtail" }), kg: 12.5, crr: .0085, aero: 1.18, tire: .042 },
  fs: { name: L({ ru: "Горный двухподвес", kk: "Екі амортизаторлы", en: "Full-suspension" }), kg: 14.5, crr: .009, aero: 1.2, tire: .045 }
};
