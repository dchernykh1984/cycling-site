'use strict';
/* The ride's ticks while its page is hidden (js/loop.js): a hidden page draws no frames and its own timers are slowed to
   one a second, a minute after five; a worker's are not. Told a period in ms it ticks at it, told 0 it stops. */
let timer = null;
onmessage = e => {
  clearInterval(timer);
  timer = e.data > 0 ? setInterval(() => postMessage(0), e.data) : null;
};
