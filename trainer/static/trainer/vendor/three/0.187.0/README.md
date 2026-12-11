# three.js 0.187.0

The trainer's three.js (issue #618), served by the site itself instead of a CDN.

- Source: the npm package `three@0.187.0`,
  `https://registry.npmjs.org/three/-/three-0.187.0.tgz`, integrity
  `sha512-Qiu7R+Cmh8CstZsY1uJOSWnVlfo7ZtNLV7mF8Jltk3LB3AtDu9cRZlcnRKkAk8Y4z6KKw35z7Y7Urd7jWY8etA==`.
- Licence: MIT (`LICENSE`, from the package).
- The package ships no minified build, so `build/three.core.js` and `build/three.module.js` were minified
  with terser 5.51.4 (`--module --compress --mangle --comments some`), and the module's two imports of
  `./three.core.js` point at `./three.core.min.js`. Nothing else is changed.
- A new release goes into a folder of its own, so a page never mixes two versions from a cache.
