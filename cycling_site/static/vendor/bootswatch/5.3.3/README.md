# Bootswatch 5.3.3, the Lux theme

Bootstrap 5.3.3 in Lux's look, under every skin of the site.

- Source: `https://cdn.jsdelivr.net/npm/bootswatch@5.3.3/dist/lux/bootstrap.min.css`
  (sha256 `6dc9ae32d5086269f3b62433f5f30c1305161cf9a751f580a74cea4c7f73f4b6`), kept here as `lux.min.css`.
- Two changes: its `@import` of Google Fonts is replaced by the `@font-face` rules of the files beside it -- a page
  waited for two other hosts before it showed anything, on the skins that never use the font too --, and the last line,
  which names a source map that is not here, is gone: production's storage refuses a stylesheet that names a missing file.
- Nunito Sans v19, the light and dark skins' font, weights 200 to 700: the four files Google Fonts serves for
  `Nunito+Sans:wght@200;300;400;500;600;700` (latin, latin-ext, cyrillic, and cyrillic-ext with the Kazakh letters),
  unchanged; its Vietnamese one is left out.
- Licences: MIT (`LICENSE`), the font's SIL OFL 1.1 (`OFL.txt`).
