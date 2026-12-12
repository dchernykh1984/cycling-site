// The app's own words -- its menu, its questions -- in the page's three languages (the page's words are its own
// catalogues, trainer/static/trainer/alatau/text/)
export const TEXT = {
  ru: { language: 'Язык', view: 'Вид', reload: 'Обновить', fullscreen: 'Во весь экран', quit: 'Выход',
    account: 'Аккаунт', guest: 'Гость', signIn: 'Войти через сайт…', signOut: 'Выйти на этом компьютере',
    back: 'Готово: вернитесь в приложение.', refused: 'Вход не выполнен. Вернитесь в приложение и попробуйте ещё раз.',
    failed: 'Войти не удалось: {why}. Попробуйте ещё раз.', weak: 'На этом компьютере нет хранилища ключей: вход будет храниться со слабой защитой. Сохранить?',
    keep: 'Сохранить', notKeep: 'Не сохранять',
    guestRides: 'На этом компьютере есть заезды гостя ({n}). Отправить их в кабинет {name}?', send: 'Отправить', notSend: 'Оставить гостю',
    guestSetup: 'Аккаунт {name} на сайте ещё пуст. Перенести в него настройки гостя и запомненные устройства?', carry: 'Перенести', notCarry: 'Начать с чистого листа',
    credits: 'Авторы и лицензии', update: 'Есть новая версия {v}…', updateAsk: 'Вышла новая версия приложения, {v}. Открыть страницу загрузки?', download: 'Открыть', later: 'Позже',
    chooser: { title: 'Выберите устройство', searching: 'Ищем устройства рядом…', cancel: 'Отмена', unnamed: 'Устройство без имени' } },
  kk: { language: 'Тіл', view: 'Көрініс', reload: 'Жаңарту', fullscreen: 'Толық экран', quit: 'Шығу',
    account: 'Тіркелгі', guest: 'Қонақ', signIn: 'Сайт арқылы кіру…', signOut: 'Осы компьютерде шығу',
    back: 'Дайын: қосымшаға оралыңыз.', refused: 'Кіру орындалмады. Қосымшаға оралып, қайта көріңіз.',
    failed: 'Кіру сәтсіз аяқталды: {why}. Қайта көріңіз.', weak: 'Бұл компьютерде кілттер қоймасы жоқ: кіру әлсіз қорғаумен сақталады. Сақтау керек пе?',
    keep: 'Сақтау', notKeep: 'Сақтамау',
    guestRides: 'Бұл компьютерде қонақтың заездері бар ({n}). Оларды {name} кабинетіне жіберу керек пе?', send: 'Жіберу', notSend: 'Қонаққа қалдыру',
    guestSetup: '{name} тіркелгісі сайтта әлі бос. Оған қонақтың баптаулары мен есте сақталған құрылғыларын көшіру керек пе?', carry: 'Көшіру', notCarry: 'Таза бастау',
    credits: 'Авторлар мен лицензиялар', update: 'Жаңа нұсқа бар: {v}…', updateAsk: 'Қосымшаның жаңа нұсқасы шықты: {v}. Жүктеу бетін ашу керек пе?', download: 'Ашу', later: 'Кейінірек',
    chooser: { title: 'Құрылғыны таңдаңыз', searching: 'Жақын маңдағы құрылғыларды іздеп жатырмыз…', cancel: 'Болдырмау', unnamed: 'Атауы жоқ құрылғы' } },
  en: { language: 'Language', view: 'View', reload: 'Reload', fullscreen: 'Full screen', quit: 'Quit',
    account: 'Account', guest: 'Guest', signIn: 'Sign in through the site…', signOut: 'Sign out on this computer',
    back: 'Done: go back to the app.', refused: 'Not signed in. Go back to the app and try again.',
    failed: 'Could not sign in: {why}. Try again.', weak: 'This computer has no keychain: the sign-in would be kept with weak protection. Keep it?',
    keep: 'Keep it', notKeep: 'Do not keep',
    guestRides: 'This computer has rides ridden as Guest ({n}). Send them to {name}\'s profile?', send: 'Send them', notSend: 'Leave them to Guest',
    guestSetup: '{name}\'s account on the site is still empty. Carry Guest\'s settings and remembered devices into it?', carry: 'Carry them', notCarry: 'Start afresh',
    credits: 'Credits and licences', update: 'A newer version: {v}…', updateAsk: 'A newer version of the app is out: {v}. Open its download page?', download: 'Open it', later: 'Later',
    chooser: { title: 'Choose a device', searching: 'Looking for devices nearby…', cancel: 'Cancel', unnamed: 'A device with no name' } },
};
// each language named in itself, as a menu of languages names them
export const LANGUAGE_NAMES = { ru: 'Русский', kk: 'Қазақша', en: 'English' };
