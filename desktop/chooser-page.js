// The app's device chooser (issue #618, T070): the devices found so far, each a button; Cancel closes it
const { words } = window.chooser;
document.title = words.title; document.getElementById('title').textContent = words.title;
document.getElementById('searching').textContent = words.searching;
document.getElementById('cancel').textContent = words.cancel;
document.getElementById('cancel').addEventListener('click', () => window.chooser.choose(''));
window.chooser.onList(list => {
  const ul = document.getElementById('list');
  ul.replaceChildren(...list.map(d => {
    const li = document.createElement('li'), b = document.createElement('button');
    b.type = 'button'; b.textContent = d.name || words.unnamed; b.addEventListener('click', () => window.chooser.choose(d.id));
    li.append(b); return li;
  }));
});
