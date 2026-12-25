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
  var FILES = { Windows: "win", macOS: "mac", Linux: "linux" }; // desktop-release.yml's zips: a Mac's for Apple chips alone
  var CHIPS = { x64: "x64", arm64: "ARM64", x86: "x86 (32-bit)", arm: "ARM (32-bit)" };
  function file(chip) { return "virtual-ride-\u2026-" + FILES[name] + "-" + chip + ".zip"; }
  function say(chip) {
    var mac = name === "macOS", which, system = name, words = {};
    if (chip) system += ", " + (mac ? (chip === "arm64" ? "Apple (ARM64)" : "Intel") : CHIPS[chip]);
    if (!FILES[name] || chip === "x86" || chip === "arm" || (mac && chip === "x64")) which = "none";
    else if (chip) which = "known";
    else which = mac ? "mac" : "either";
    words = { "{system}": system, "{file}": file(chip || (mac ? "arm64" : "x64")), "{other}": file("arm64") };
    places.forEach(function (place) {
      place.textContent = place.dataset[which].replace(/\{\w+\}/g, function (word) { return words[word]; });
    });
  }
  if (!FILES[name]) say("");
  else if (hints && hints.getHighEntropyValues) {
    hints.getHighEntropyValues(["architecture", "bitness", "wow64"]).then(function (got) {
      var wide = got.bitness === "64" || got.wow64; // a 32-bit browser on 64-bit Windows says so
      say(got.architecture === "arm" ? (wide ? "arm64" : "arm") : got.architecture === "x86" ? (wide ? "x64" : "x86") : "");
    }).catch(function () { say(""); });
  } else if (name === "Linux") say(/aarch64|arm64/.test(ua) ? "arm64" : /x86_64/.test(ua) ? "x64" : /i\d86/.test(ua) ? "x86" : "");
  else say("");
})();
