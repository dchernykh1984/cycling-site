# html2canvas-pro 2.6.6

What the web page's snapshot is drawn with (the maintainer, 2026-12-16): the page as it is, the scene and everything
over it in a ride, drawn into one picture. A browser lets no page photograph itself; the desktop app photographs its
own window instead and never loads this.

- Source: the npm package `html2canvas-pro@2.6.6`,
  `https://registry.npmjs.org/html2canvas-pro/-/html2canvas-pro-2.6.6.tgz`, integrity
  `sha512-NW1h46+StCYjK/nw0NQknROR6SfYbOUOyK1DYODFeK6lHNZpIZp4bZYuVaBTEmG7nNcM7qmeixV4coFfrBjhMg==`.
- Licence: MIT (`LICENSE`, from the package).
- `html2canvas-pro.min.js` is the package's own `dist/html2canvas-pro.min.js`, unchanged: it makes the global
  `html2canvas`. A fork of html2canvas that reads the colour functions the page's styles use (`color-mix()`), on which
  html2canvas 1.4.1 stops.
- Loaded by `virtual-ride/js/shots.js` with the first snapshot of a visit, not with the page.
- A new release goes into a folder of its own, so a page never mixes two versions from a cache.
