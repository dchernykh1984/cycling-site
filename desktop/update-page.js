// The window of a newer version (FR-DSK-061): { title, text, done, buttons } as the app says it -- done the share of the
// download that is here, null while no share is known, absent with nothing under way; buttons as { name: words }, the
// first the main one
const at = id => document.getElementById(id);
let shown = '';
window.update.onSaid(({ title, text, done, buttons = {} }) => {
  document.title = title; at('title').textContent = title; at('text').textContent = text;
  const bar = at('bar');
  bar.hidden = done === undefined;
  if (typeof done === 'number') bar.value = done; else bar.removeAttribute('value');
  // the same buttons are left as they are: one made anew under a press would never get it
  if (shown === JSON.stringify(buttons)) return;
  shown = JSON.stringify(buttons);
  at('buttons').replaceChildren(...Object.entries(buttons).map(([name, words], k) => {
    const button = document.createElement('button');
    button.type = 'button'; button.textContent = words; if (!k && name !== 'cancel') button.className = 'main';
    button.addEventListener('click', () => window.update.press(name));
    return button;
  }));
  const main = document.querySelector('.main');
  if (main) main.focus();
});
