# three.js 0.187.0 addons

The desktop app's post-processing on high (issue #618, T047): the bloom of lit things at night.

- Source: the npm package `three@0.187.0` (integrity in `trainer/static/trainer/vendor/three/0.187.0/README.md`),
  `examples/jsm/`: `postprocessing/UnrealBloomPass.js`, `postprocessing/Pass.js`, `shaders/CopyShader.js`,
  `shaders/LuminosityHighPassShader.js`.
- Licence: MIT (`LICENSE`, the package's).
- One change: each file's `from 'three'` names the page's own three.js by its path,
  `../../../../../vendor/three/0.187.0/three.module.min.js` from `app://trainer/app/vendor/three-addons/0.187.0/<folder>/`,
  so the app needs no import map and the addons share the page's three.js. Nothing else is changed.
