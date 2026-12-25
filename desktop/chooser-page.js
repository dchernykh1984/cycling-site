// The app's own list to choose from (issue #618): the devices found so far (T070), or who rides at the start -- each a
// button; Cancel, where the list has one, closes it. The row the app marks (the one who rode last) has the focus. A row
// with words for its basket (a member's: remove) has one beside it, which deletes the account from this computer.
const { words } = window.chooser;
document.title = words.title; document.getElementById('title').textContent = words.title;
for (const id of ['searching', 'cancel']) { const el = document.getElementById(id); el.textContent = words[id] || ''; el.hidden = !words[id]; }
document.getElementById('cancel').addEventListener('click', () => window.chooser.choose(''));
window.chooser.onList(list => {
  const ul = document.getElementById('list');
  ul.replaceChildren(...list.map(d => {
    const li = document.createElement('li'), b = document.createElement('button');
    b.type = 'button'; b.textContent = d.name || words.unnamed; b.addEventListener('click', () => window.chooser.choose(d.id));
    if (d.last) b.dataset.last = '1';
    li.append(b);
    if (d.remove) {
      const basket = document.createElement('button');
      basket.type = 'button'; basket.className = 'remove'; basket.title = d.remove; basket.setAttribute('aria-label', d.remove);
      basket.append(document.getElementById('basket').content.cloneNode(true));
      basket.addEventListener('click', () => window.chooser.remove(d.id));
      li.append(basket);
    }
    return li;
  }));
  const last = ul.querySelector('[data-last]');
  if (last) last.focus();
});
