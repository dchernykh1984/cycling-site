// Beside a link to the desktop app's downloads: the reader's system and processor and the release's file for them, or
// that the app does not support the system yet (the maintainer, 2026-12-25: most people do not know which processor they
// have, their browser does). The words come with the element, a system the browser does not name leaves it empty.
(function () {
  var places = document.querySelectorAll(".app-platform");
  if (!places.length) return;
  // Chromium names the system and, asked, the processor; Firefox and Safari have the user agent alone, where Windows and
  // macOS keep the processor to themselves -- a Mac on an Apple chip says "Intel" there -- and Linux does not
  var ua = navigator.userAgent, hints = navigator.userAgentData, named = (hints && hints.platform) || ua;
  var NAMES = [[/Android/, "Android"], [/CrOS|Chrom(e|ium) OS/, "ChromeOS"], [/iPhone|iPod/, "iOS"], [/iPad/, "iPadOS"],
    [/Windows/, "Windows"], [/Mac/i, "macOS"], [/Linux/, "Linux"]];
  var name = (NAMES.find(function (n) { return n[0].test(named); }) || [])[1];
  if (!name) return;
  if (name === "macOS" && navigator.maxTouchPoints > 1) name = "iPadOS"; // an iPad's Safari says it is a Mac
  var FILES = { Windows: "win", macOS: "mac", Linux: "linux" }; // desktop-release.yml's zips
  // the oldest macOS the app's engine takes (desktop/lib/updates.js); down to 10.15 there is a file on an older engine,
  // for Intel -- every Mac with an Apple chip takes a newer macOS (issue #833)
  var MACOS = 13, OLDEST = 10.15, OLD = "x64-old-macos";
  var CHIPS = { x64: "x64", arm64: "ARM64", x86: "x86 (32-bit)", arm: "ARM (32-bit)" };
  function zip(chip) { return FILES[name] + "-" + chip + ".zip"; }
  function say(chip, macos) { // macos: a Mac's, as a number, where the browser gives it away
    var mac = name === "macOS", old = mac && macos < MACOS, olds = OLDEST + "\u2013" + (MACOS - 1), which, system = name, words;
    if (old) system += " " + (chip ? macos : olds); // no closer by Safari's own version
    if (chip) system += ", " + (mac ? (chip === "arm64" ? "Apple (ARM64)" : "Intel") : CHIPS[chip]);
    if (!FILES[name] || chip === "x86" || chip === "arm" || (old && macos < OLDEST)) which = "none";
    else if (old && chip === "arm64") which = "update";
    else if (chip) which = "known";
    else which = !mac ? "either" : old ? "old" : macos ? "mac" : "macs";
    words = {
      "{system}": system, "{file}": "virtual-ride-\u2026-" + zip(old && chip !== "arm64" ? OLD : chip || (mac ? "arm64" : "x64")),
      "{other}": "\u2026-" + zip(mac ? "x64" : "arm64"), "{apple}": zip("arm64"), "{intel}": zip("x64"), "{old}": zip(OLD),
      "{macos}": MACOS, "{olds}": olds,
    };
    places.forEach(function (place) {
      place.textContent = place.dataset[which].replace(/\{\w+\}/g, function (word) { return words[word]; });
    });
  }
  if (!FILES[name]) say("");
  else if (hints && hints.getHighEntropyValues) {
    hints.getHighEntropyValues(["architecture", "bitness", "wow64", "platformVersion"]).then(function (got) {
      var wide = got.bitness === "64" || got.wow64; // a 32-bit browser on 64-bit Windows says so
      say(got.architecture === "arm" ? (wide ? "arm64" : "arm") : got.architecture === "x86" ? (wide ? "x64" : "x86") : "", parseFloat(got.platformVersion));
    }).catch(function () { say(""); });
  } else if (name === "Linux") say(/aarch64|arm64/.test(ua) ? "arm64" : /x86_64/.test(ua) ? "x64" : /i\d86/.test(ua) ? "x86" : "");
  else {
    // Safari and Firefox name a macOS up to 10.14 and call every later one 10.15; but by Apple's release notes Safari's
    // own up to 16.0 run on macOS 12 and older alone, and 18 on needs macOS 13
    var early = (/Mac OS X 10[._](1[1-4])/.exec(ua) || [])[1], safari = parseFloat((/10_15.*Version\/(\d+\.\d+)\S* Safari\//.exec(ua) || [])[1]);
    if (early) say("x64", +("10." + early));
    else say("", safari >= 18 ? MACOS : safari <= 16 ? 12 : NaN);
  }
})();
