// The app's own words -- its menu, its questions -- in the page's three languages (the page's words are its own
// catalogues, trainer/static/trainer/alatau/text/)
export const TEXT = {
  ru: { language: 'Язык', view: 'Вид', reload: 'Обновить', fullscreen: 'Во весь экран', quit: 'Выход',
    account: 'Аккаунт', guest: 'Гость', signIn: 'Войти через сайт…', signOut: 'Выйти на этом компьютере',
    back: 'Готово: вернитесь в приложение.', refused: 'Вход не выполнен. Вернитесь в приложение и попробуйте ещё раз.',
    failed: 'Войти не удалось: {why}. Попробуйте ещё раз.', weak: 'На этом компьютере нет хранилища ключей: вход будет храниться со слабой защитой. Сохранить?',
    keep: 'Сохранить', notKeep: 'Не сохранять' },
  kk: { language: 'Тіл', view: 'Көрініс', reload: 'Жаңарту', fullscreen: 'Толық экран', quit: 'Шығу',
    account: 'Тіркелгі', guest: 'Қонақ', signIn: 'Сайт арқылы кіру…', signOut: 'Осы компьютерде шығу',
    back: 'Дайын: қосымшаға оралыңыз.', refused: 'Кіру орындалмады. Қосымшаға оралып, қайта көріңіз.',
    failed: 'Кіру сәтсіз аяқталды: {why}. Қайта көріңіз.', weak: 'Бұл компьютерде кілттер қоймасы жоқ: кіру әлсіз қорғаумен сақталады. Сақтау керек пе?',
    keep: 'Сақтау', notKeep: 'Сақтамау' },
  en: { language: 'Language', view: 'View', reload: 'Reload', fullscreen: 'Full screen', quit: 'Quit',
    account: 'Account', guest: 'Guest', signIn: 'Sign in through the site…', signOut: 'Sign out on this computer',
    back: 'Done: go back to the app.', refused: 'Not signed in. Go back to the app and try again.',
    failed: 'Could not sign in: {why}. Try again.', weak: 'This computer has no keychain: the sign-in would be kept with weak protection. Keep it?',
    keep: 'Keep it', notKeep: 'Do not keep' },
};
// each language named in itself, as a menu of languages names them
export const LANGUAGE_NAMES = { ru: 'Русский', kk: 'Қазақша', en: 'English' };
