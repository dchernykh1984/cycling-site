# Site Specification: The site around every page

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21; the profile in the folded menu against branch
feat/menu-my-account on 2026-11-21, its place before Search against feat/menu-cabinet-before-search,
the profile in a desktop's row against branch menu-cabinet-desktop-deploy-schedule on 2026-11-22, the virtual
ride's settings with the account, remembered devices, setup layout and ride invitation against branch
virtual-ride-tweaks on 2026-11-24, the setup on a 320 px phone (Safari's menus, the route cards) against branch
fix/trainer-webkit-narrow-setup on 2026-11-24, the routes on their streets and the full screen against branch
fix/trainer-routes-on-streets on 2026-11-25, the share buttons' rule and an event's text for a chat against branch
613-share-text on 2026-12-08
**Code**: `cycling_site/` (templates `base.html`, `_setup_hint.html`, `_share_button.html`;
`setup_hints.py`, `context_processors.py`, `middleware.py`, `richtext.py`, `storage.py`),
`cycling_site/static/js/cycling_site.js` (the share buttons), `calendar_app/share.py` (an event's text for a chat), `home/`
(home page, site content, legal pages), `search/`
**Tests**: `home/tests.py`, `tests/test_home_cards.py`, `tests/test_partners.py`, `tests/e2e/test_partners.py`,
`cycling_site/tests.py`, `tests/test_setup_hints.py`, `tests/test_share_button.py`, `tests/test_share_text.py`,
`tests/test_language_switch.py`, `tests/test_locale_cache.py`,
`tests/test_kazakh_account_pages.py`, `tests/test_page_meta.py`, `tests/test_favicon.py`, `search/tests.py`,
`tests/test_template_comments.py`, `tests/test_sign_in_link.py`, `tests/test_signing_out.py`,
`tests/test_menu_profile_link.py`,
`tests/e2e/test_home_page.py`, `test_header.py`, `test_locale.py`, `test_setup_hints.py`,
`test_share_button.py`, `test_reader_timezone.py`, `test_sign_in_returns.py`, `test_sign_out_stays.py`,
`test_menu_profile.py`, `test_navbar_fits.py`
**Related**: [accounts](accounts.md), [skins](skins.md), [search visibility](search-visibility.md)

## Overview

Every page shares one frame: a sticky navbar (site title, News, Calendar, Map and About when their
pages exist, Ratings ([ratings](ratings.md), right after Calendar), Knowledge Base, Gallery ([gallery](gallery.md)), Virtual ride, Statistics for the owners
([statistics](statistics.md)), a member's profile -- in the folded menu on a phone and in the row on a
desktop -- Search last, the skin chooser, the three language buttons, sign-in or the member's
menu (the profile too, the admin for staff, sign-out); sign-in brings the reader back to the page it was pressed on, filters and all -- a button pressed after the session
ended, to the page the button stands on --, except from an
account page, and signing out stays on the page -- or, where a guest may not open it, goes to the
home page in its language), a banner of moderation tasks for moderators, one of requests waiting for a member's answer, one of the events they took part in to rate and, for the owners while none is marked, one asking to mark the agents' account ([ratings](ratings.md))
([accounts](accounts.md)), one setup hint, the page, and a footer with the legal pages and a link to
report a bug. The menu's and the footer's links stay in the page's language: a Wagtail page (the
home page, Places, Knowledge Base) is addressed under its own language's prefix
(`cycling_site/page_mixins.OwnLanguageUrlMixin`), not under the default language's.

**Virtual ride** (`trainer/`, `/<lang>/virtual-ride/`) frames an indoor-trainer page,
`trainer/static/trainer/virtual-ride.html`, in an iframe that may use Web Bluetooth, WebUSB (an ANT+ stick), the screen
wake lock and full screen. "Open full screen" puts that frame on the whole screen, as a protocol's button does, and
Escape brings the page back; where a frame cannot go full screen (an iPhone) the link opens the same page on its own
(`trainer/static/trainer/virtual-ride.js`, `tests/e2e/test_virtual_ride.py`). Wagtail's userbar, drawn on the site's
other pages for a member who may open its admin, is left off this one in every skin: its button sat over the trainer's
pause button in the frame's corner (`tests/test_virtual_ride.py`). The page is a static file that loads its own files
from `trainer/static/trainer/virtual-ride/`. Its name -- its files', its title and menu heading ("Virtual rides") and
the keys it keeps in the browser (`virtual-ride:...`) -- is the ride's, no place's (the maintainer, 2026-12-15): until
then it was "Alatau", one range of mountains, said of every map, and what a member kept under `alatau:` moves to the new
keys once, nothing lost (`js/helpers.js`, `tests/e2e/test_virtual_ride.py`). It loads them in the order it lists them:
`virtual-ride.css`, its words (`text/<lang>.js`), its maps (`maps/`, below), its rider catalogue (`data/`) and its code,
a file per part of it (`js/`: the physics, the ride, the scene, the riders, the devices, the HUD, the site's API and the
rest). three.js 0.187.0 comes from the site itself (`trainer/static/trainer/vendor/three/0.187.0/`), as a module
(`js/boot.js` makes it the global `THREE`) the page's other files run after, deferred; it draws as r128 did -- no colour
management, linear output, lights times pi (issue #618). It needs WebGL2 and a browser from 2023 on (Safari 16.4): an
older one is told it is too old, one without WebGL2 what it lacks, and only one whose three.js did not come to check its
network. A page that cannot start names what broke first: the script that did not come, or that the browser would not
run, with its words, before the error it led to -- on the loading screen at once, by `js/failed.js`, for the script
missing may be the one that says it (`js/start.js`, `tests/e2e/test_virtual_ride.py`). The page's files share one global
scope with whatever the browser itself puts into a page: Bluefy, an iPhone's browser with a Bluetooth of its own, ran
none of `js/bluetooth.js`, most likely for one of its names taken already, and a rider read "Can't find variable:
AVG_CHOICES" (2026-12-26); so that file keeps its names in a block and hands the other files, at its end, only what they
use (`tests/e2e/test_virtual_ride_iphone.py`: the ride starts, and a trainer drives it, with every one of them taken --
one it keeps, however a script may take it; one it hands out, by a `var` or a function: over a `let` nothing can be
handed). The ride is stepped apart from its drawing: the physics (`js/physics.js` -- the speed from power or gear, the
riders' drag, the bots, what a smart trainer is set to) and the ride's state and step (`js/ride.js` -- the countdown,
the rider, the bots, laps, sights, the finish, a plan's steps)
neither read the page nor draw, and nothing else steps the physics. Each frame the ride takes its step, the trainer is
told the grade -- scaled by the setup page's difficulty, a slider from 0 to 100 % by 5 (the maintainer, 2026-12-29; the
nearest of 0, 25, 50, 75 and 100 is kept beside it, for a page or an app from before whose menu had only those), which
the page says the legs feel and the speed never does: that comes from the route's own grade and the power -- and the
rider's own drag (the rolling resistance of their bike and CdA x air density from their height, weight and bike, the
numbers the ride moves them by, less the share a wake ahead takes), and the scene and the HUD are drawn from the ride's
state; what happened in the step reaches the page
through `rideHooks`. Without a power source -- a smart trainer or a power meter -- the power comes from a wheel or
cadence sensor by the trainer type the setup page names (fluid, magnetic, rollers; a smart one counts as fluid), and the
page says the type matters only then. Each reading -- the power, the cadence, the pulse and the wheel's speed -- comes
from the devices that send it (`Sensors.reading`, the maintainer, 2026-12-03): in the member's order, the first that
sends it leading and the next taking over once it drops out or falls silent (3 s; a pulse of 0 is a strap off the
chest), or as the average of all that send it, chosen for each reading apart and kept with the member's settings
(`settings.sources`). Appearance's block "Sensor readings" ("Readings" until #786; in the devices section until
the maintainer moved it, 2026-12-23) shows every reading a device the member keeps gives, one device's too (2026-12-08):
every remembered device counts as connected (2026-12-23: a device coming or going in Devices must not change
Appearance), a Bluetooth device by what it has given -- its readings, whether it is a trainer, kept with the settings
under its key in the member's order (`settings.gives`) as it gives them --, an ANT+ sensor by its kind and what it
gave (a power meter's cadence); Forget takes a
device and what it gave out of it, and a device coming or going changes only its figures there, a dash while it is
away. For each reading: its way, what its figures show -- now, or their mean over the last 3, 10 or 30 s
(`settings.avg`, the choice shown as made; in force while a connected device gives the reading and kept for its
return; shown only, the ride goes by the reading itself, on its plate and its devices' figures under it alike, a
workout's colours against the figure shown) --, and in order the devices with up and down buttons, those the member
has not ordered after them, a trainer first for the power, then in the order they first gave anything; a new device
goes after those ordered. A reading the member has not set is taken as Readings lists its devices (the maintainer,
2026-12-23; from the first device connected until then): the power from a smart trainer first, then the devices in
the order they first gave anything, the cadence from the first device that turns -- a device that dropped out or fell
silent passed over. Each device's own readings show under its name in the list and in the block. In a ride every
reading has a plate of its own -- the power large, the cadence and the pulse beside it -- with the reading it takes
large and, where two or more devices give it, each device's own under it in the member's order, named as shortly as
tells it from the others ("KICKR", "Assioma"); a device fallen silent keeps its place with a dash, so the order never
changes under the eye; pedals or a cadence sensor that stop turning while they still send -- their power, the same count
of turns -- read a cadence of 0, here and in the list and the block (the maintainer, 2026-12-05: the devices' own
readings, a small grey line beside the power, went unseen in a ride). On every screen the plates share the column's
width -- the power's the widest where there is room, the three equal on the narrowest phones, a phone held sideways
under 800 px and a column from 641 to 800 px -- a unit under its figure, a figure too wide for its plate drawn smaller
-- a sprint's 1200 or 2400 W as large as 243 on a computer (the maintainer, 2026-12-05: one layout for all). Nothing on
them moves unless the rider did something -- connected or let go of a device, turned the screen, began a ride: a plate's
width is the screen's, never its figures'; a device's value keeps the room of three figures (the power's devices four),
so a name cut short stays as it is cut; in Kazakh, on those narrowest plates, the pulse's unit keeps two lines, its
zone's words taking two there. The pulse's RR intervals are the leading strap's own. A trainer reconnecting no longer
leaves the power at 0 while a power meter sends it. The demo's power runs to 5 kW on a progressive slider, its steps
finer near nothing than near the top. The air's density is the International Standard Atmosphere's at the height of the
road under each rider. A rider close behind another, the rider and the bots alike, rides in the best wake ahead: the
share of the air drag saved follows on-site measurements of riders pedalling (Spoelstra et al. 2020: 45 % in line 0.7 m
behind the wheel, 1.3 points more for each 10 cm closer, 3.9 points less for each 10 cm aside), and the same slopes
further out, so it is gone 4.2 m back or 1.2-1.4 m aside, scaled by whom the rider hides behind -- the square root of
the drag areas ahead and behind, within 0.8 to 1.2: a model, the measurements saying only that a bigger rider ahead
shelters more (37 % behind a small rider on a TT bike, 53 % behind a big one on an MTB); a smart trainer is told a
change of that drag within the second. A cadence sensor alone rides by the physics, from the trainer's power curve,
unless the rider chose the gear's speed; a step of the own plan by gears rides at its gear's speed whatever the choice.
A signed-in member's settings on the page -- body, bike, trainer, mode, plan -- are kept with their account too, so
every device they sign in on shows the same. The account stamps each copy by the site's clock, never a device's: a
browser's change, sent a moment and a half after it, replaces the account's copy only if that is the copy the browser
had, and otherwise the later copy comes to the browser. Settings a browser never changed are never sent, so a fresh
browser's defaults cannot replace what the member chose elsewhere, and settings an old browser kept before the account
did go only to an account still empty (`tests/e2e/test_virtual_ride.py`). Nothing of one member's goes to the next in a
browser they share (the maintainer, 2026-11-29): the account's copy takes the browser's place whole -- a setting it
lacks is the default, never what another member left -- a member who has never ridden starts from the defaults and sends
nothing until they change something, and a guest after a member signed out starts from the defaults too. A change not
sent yet goes to the account as the page closes, a member signing out or going elsewhere. Bluetooth devices and the
auto-connect box stay with the browser, each rider's apart -- a member's under their id, a guest's under none -- and
come once the site says who rides, for one who signed in over an open page at its menu, with the devices connected there;
those kept before they were each rider's go with the member whose settings the browser kept. A member's devices also go with their account, among its settings (`settings.devices`; the maintainer,
2026-12-13): a Bluetooth device by its name -- a browser's id for it is that browser's own --, an ANT+ sensor whole. One
the account names and a browser does not know is listed there as remembered, and Connect asks the browser's chooser for
it by its name (the desktop app's own chooser takes it at once); connected or forgotten in one browser, the account's
list follows, and what another browser knew by the name alone goes with it. An account that keeps none takes the ones
the member's browser keeps; a guest's go nowhere. The records a browser kept for a member are let go for a guest or
another member (`tests/e2e/test_virtual_ride.py`). Every device once connected is remembered in the browser, by the id
the browser gives it for the site and its name, newest first, at most eight; one not connected now is listed with
Connect and Forget. A device's card breaks no word at any width: its readings wrap under its name, and its two
buttons stand one over the other where the card is as narrow as a phone's (the maintainer, 2026-12-24), and under its
words on the narrowest, up to 359 px on the site's page, as the ANT+ chooser's do up to 345. Connect opens it again
without the chooser where the browser lists the site's devices (`navigator.bluetooth.getDevices`, in Chrome behind
`chrome://flags/#enable-web-bluetooth-new-permissions-backend`), and
elsewhere opens the chooser with that device alone in it. With "Connect automatically" on, the page opens every
remembered device it may as it starts and tries each until it wakes; where the browser does not allow it, the box says
which flag turns it on, and on an iPhone, where none does, to press Connect beside the device. Sensors left alone until
they fall asleep come back as they wake, before a ride and in it, and one asleep holds up no other (issue #839: after
ten or fifteen minutes in the menu none came back, and "Find devices" did nothing until the page was opened anew): each
device is asked for in a hidden frame of its own, for a browser may end a frame's whole Bluetooth over one silent device;
a try to connect ends after 45 s, a device chosen that gave no answer by then is said to have given none; and the device
a search finds is taken in place of the one tried till then (`js/bluetooth.js` askFor,
`tests/e2e/test_virtual_ride_asleep.py`, and in the app `desktop/smoke/start.test.js`). A remembered device not
connected -- one the page keeps trying and cannot reach, one it waits
for, but none the member disconnected on this visit -- is searched for with "Find devices", wherever the member is (the
maintainer, 2026-12-04: the trainer came in as the page opened, the strap put on and the pedals turned afterwards never
did):
- under the devices in the menu as they are listed, every remembered device not connected, saying which devices it
  waits for and how the search finds them, the words a warning once a device the page keeps trying has had 8 s to come
  in by itself -- nothing below moves when they do; the box goes once every device it names is in, as the list above
  it changes then too;
- under the ride's figures and on the pause, only the devices the page keeps trying -- "Connect automatically" on, or
  lost on this visit; one not tried today, a second bike's meter with the box off, is offered in the menu alone (the
  maintainer, 2026-12-04);
- under the ride's figures, once a device has had those 8 s, on a pill darker than the HUD's panels, after the
  cool-down's and the time trial's banners, which follow the figures in their column too, none of them over another,
  their words in two lines rather than cut; on a phone held upright the column is drawn over a segment's window;
- on the pause, under its buttons, with the devices not connected as it opens, and again as the page comes back from
  hiding (a pause open as the page hid names the devices lost meanwhile); while it is open its box keeps the room it
  took, the search first in it and the devices' names under it, named again each second as they come in, and the
  search gone once none is out; a device's news -- one come back, why the browser would not search, why a device would
  not connect -- is said in its card, red for a failure only, read before the names take its place again.
A browser that has not searched since a device woke cannot reach it -- Chrome on a Mac reaches a device only while it
searches, and a page searches only through the chooser: the search opens the chooser with those devices alone in it,
the ones the page keeps trying come in by themselves as it finds them and the member closes it (the box then says to
close it), and each still trying tries again at once as it closes; where the page is not trying a device -- the box
off, or a browser that lists no devices for the site -- the one chosen in it connects (the box says to choose it)
(`tests/e2e/test_virtual_ride.py`).
A device that would not connect, or connect again after its link dropped, says what the browser answered, as
the browser names it ("NetworkError: Connection attempt failed."): after the "found but would not connect" hint;
in its row, "reconnecting" followed by the last try's answer; once in a ride, after the first try that failed; and in
the console. The browser gives no reason for a link that dropped, only for a try that failed. A device that connects
with none of the services the page uses answers with the first service's refusal, the trainer's own
(`tests/e2e/test_virtual_ride.py`, 2026-11-29: a trainer the chooser found never connected on Windows).
A pulse under 25 bpm from any sensor is no heart's -- a strap's dropout, something else read as a pulse -- and is not
taken, the pulse before it standing; 0 is a strap off the chest (the maintainer's ride of 2026-12-12: 1-2 bpm for a
second every two minutes in its track).
Watts over 3000 from any sensor, the most a ride keeps, are no rider's -- a meter's own error -- and are not taken, the
watts before them standing (the maintainer's ride of 2026-12-27: some 12 000 W at 7 rpm for a second and a half, a 5 s
power and a top speed no rider has kept as records).

A power meter connected over Bluetooth that has a control point (Cycling Power Control Point) is calibrated as a bike
computer does it, in a window of its own -- on the web and in the desktop app alike: what to do -- cranks upright, feet
off the pedals, the bike left alone --, Start, which asks the meter to set its zero (offset compensation), and how it
went: done, with the zero offset the meter names -- a 0 names none (the maintainer, 2026-12-16): Stages' users report a
0 over Bluetooth after every calibration, and the maintainer's Stages gave 0 here while their Garmin, over ANT+, showed
914 --, or failed, or that the meter takes no such command, or that it never answered (30 s), or that its link dropped,
or the browser's own refusal; Again and Close. The meter's card keeps its last result on the visit -- when, and its
offset or that it failed -- under its tags (the maintainer, 2026-12-16: said in the devices' hint under the list, it
went unseen) -- kept, with the box below, while the meter sleeps. Calibrate beside its Disconnect opens the window; and
a box on the card, "offer calibration when it connects", kept with the member's settings and so with the account, opens
it by itself each time the meter connects -- a connection the member or the page made, not the meter's waking from
sleep; in the menu or on a ride's results, two meters in turn, and a meter that connected before the account's copy came
once it comes. In a ride it does not open, the rider pedalling: the screen says the meter connected and can be
calibrated from the pause, whose card offers it until it is done; a ride being built counts as a ride. A ride that
starts with the window open closes it; a calibration under way goes on and how it went is said on the screen. Such news
waits for the countdown's digits and is kept to be read whole, coming back after words that took its place. The window
holds the focus, its words its description, and gives the focus back to the button that opened it, else to where it was,
else to the pause's Resume. A smart trainer has no such window -- its spin-down is its maker's own procedure
(`tests/e2e/test_virtual_ride_sources.py`).
A power meter heard over ANT+ is calibrated the same way (the maintainer, 2026-12-24): the same button, window, box --
kept by the meter's kind and number, the same in every browser -- and card's line, with the number it answers with. The
stick sends it the request of the Bicycle Power profile while it listens on, again each second until the meter has heard
it and after 10 s without an answer, 30 s in all. A meter silent while it measures is not taken for a lost one; the
stick pulled out or the meter disconnected ends the wait; a stick that would not send the request is said apart from a
meter that did not answer, in the stick's own code -- the stick sends it as the meter next speaks, so of one that says
nothing meanwhile the stick is not blamed. A calibration asked of the meter elsewhere -- by a bike computer, by its own
pedals -- is on its card as well, with its number and time: a meter tells every display near how it went, over and over
for some seconds, and those are one calibration (the maintainer, 2026-12-24). Seen with a stick made up for the tests
alone: no real meter has answered it yet (`tests/e2e/test_virtual_ride_ant.py`).

On an iPhone and an iPad Safari gives a site no Bluetooth, and neither does Chrome, which runs on Safari's engine there;
Bluefy brings one of its own. In a browser without it the setup page opens with that, over its first words, and with two
links: the page the ride stands in, opened in Bluefy (`bluefy://open?url=`), and Bluefy in the App Store; the demo rides
there as anywhere (riders' letters, 2026-12-26: Chrome found no trainer, and the page said why at its devices alone, a
dozen screens down; `js/start.js`, `tests/e2e/test_virtual_ride_iphone.py`).
Any other browser without it says to use Chrome or Edge, or on Linux the desktop app: Chrome itself has it there behind
a flag alone (2027-01-02).
Bluefy's Bluetooth is not Chrome's, and the page goes by what riders and other sites' makers met on real iPhones and
iPads (2026-12-26). Services and their points are asked for by their names in full: a number was refused with a bare
`2`, no list opened and nothing could be connected. A refusal without a word -- that browser's only one, for a list
the rider closed too -- says that no device was chosen and what to check. In the site's page the ride stands in a
frame, where that browser answered nothing, so on an iPhone it asks through the page around it. There a subscription
and a write that asks for no answer are waited for a moment only, for that browser answers neither, and whatever the
device may lack or not tell for six seconds, after one such silence for two each; and a remembered device is
chosen in the browser's list again, by its name. The tests' stand-in for Bluefy refuses, and keeps silent, as much
(`js/bluetooth.js`, `tests/e2e/test_virtual_ride_iphone.py`).

ANT+ sensors -- heart rate straps, power meters, speed and cadence sensors, electronic shifters, listened to, nothing
sent to them but a power meter's calibration; a smart trainer is driven over Bluetooth alone -- come through a USB ANT+
stick (Dynastream's USB2 or USB-m, or a clone that names itself as one, as the maintainer's Magene does) where the
browser opens USB devices for sites (WebUSB: Chrome and Edge on a computer or Android) (the maintainer, 2026-12-05). Two
ways, two buttons (the maintainer, 2026-12-06:
a page cannot list the Bluetooth devices near, only the browser's chooser can): "Connect via Bluetooth" opens the
browser's Bluetooth chooser,
as "Connect a device" did before it was named for its way, and "Connect via ANT+" beside it, shown only there, opens the
stick -- through the browser's chooser of sticks the first time (closed with none chosen, the page says that it takes a
USB stick: a phone's own ANT+ is out of a page's reach; the maintainer, 2026-12-26), at once after that, the site being
given the stick -- and then the page's own chooser of sensors: the stick listens all the time (ANT's receive scan mode), and the chooser
lists every sensor it hears, the member's and others', in the order heard, each with its kind, its name and its
readings, and Connect -- the member knows theirs by its readings. A device in the devices' list, and where the readings
come from, goes by its protocol first, "Bluetooth: HRM-Pro+:541169" and "ANT+: Garmin 541169" (the maintainer,
2026-12-06: "BT" reads as nothing to most): an ANT+ sensor by its maker where it says it (a strap's or a speed or
cadence sensor's page 2, a power meter's page 80) and the number every stick hears it by. A sensor with Bluetooth too is
listed both ways, each the member's to connect; connected both ways it is two devices giving the reading (the
maintainer, 2026-12-05: "show both, so the member chooses"). A sensor connected is a device as a Bluetooth one is -- its
readings once it is heard, its place in a reading's order by its kind and number, the same in every browser, and a
strap's RR intervals for "Record HRV" from its beats' times: page 4's previous beat, else the beat just before, a beat
the stick missed leaving none --, remembered with the rider's devices, and with "Connect automatically" on listened for
as the page starts, or as a stick is plugged in afterwards, through a stick the browser already lets the site open. One
not heard for 5 s is reconnecting until it is heard again, its last counts let go. A power meter whose page has come
the same, the count of its readings with it, for 3 s has its pedals still: 0 W and 0 rpm -- it goes on sending its
last page, and the watts of a rider off the bike stood (the maintainer, 2026-12-27). A ride drawn slowly reads its
sensors no later: the page keeps sixteen reads waiting on the stick, each answered with a message, where one alone
took a message a frame and a shift showed seconds late (the maintainer, 2026-12-24). A stick pulled out
says so, and its sensors come back as it is plugged in again; a stick that will not open says so with the browser's words under the
devices, and a stick pulled out while the chooser is open, in it; the stick is let go once no sensor and no chooser
needs it (`tests/e2e/test_virtual_ride_ant.py`).
An electronic groupset's shifter -- the ANT+ Shifting profile's: the maintainer's LTWOO ER9, SRAM's, Campagnolo's,
Wheeltop's; not Shimano's Di2, whose network and key are its own (the maintainer, 2026-12-11: no Shimano key) -- is
listed by its kind and the gear it is in ("2x6 . 50x15": the gears from the smallest chainring and the largest
sprocket, their teeth from the bike set on the page), named by its number alone, the ER9 naming Garmin's maker id.
Connected, its gear is the one ridden where the trainer rides by its gears -- a cadence sensor's speed, a ride's start,
a plan by gears, whose step then only says its gear -- on the chainrings and cassette set here: the trainer's own
cassette, not the bike's (the maintainer, 2026-12-11); the gear box's buttons wait while it tells a gear, a shifter that
knows none yet leaving a plan's step to shift; a gear past them is ridden on the last, and one the shifter
counts other numbers of than the bike set here says so under them. On a ride its gear stands on a plate of its own
beside the readings -- the gear, its teeth under it, a dash once it has told a gear and then tells none; before its
first word there is no plate --, on a screen over 900 px wide and 520 px high, the desktop app's window as any
other; not on a phone or a narrower window, whose row has no room for a fourth plate, nor beside the gear box of a
ride by a cadence sensor alone, which says the gear itself (the maintainer, 2026-12-12). Asleep between shifts it falls silent and stays
connected with its gear, reconnecting only once the stick is gone. The ride's track keeps its gear a second at a time,
each point's gear and their teeth, 0 for what is unknown, every point with it once one has it; in the ride's file each
shift is a gear change of its derailleur as a Garmin writes it, a side not known for a moment keeping its gear
(`tests/e2e/test_virtual_ride_shifting.py`, `tests/test_virtual_ride_gears.py`).
"Record HRV" (kept with the settings, and so with the account) keeps the RR intervals a heart rate strap sends with
its pulse -- 220 to 2500 ms each, from the start of the ride to its finish, at most six hours of them -- and the
ride is saved with them beside its track. Every ride goes to Strava and intervals.icu as a FIT file (`trainer/fit.py`;
the maintainer, 2026-12-29: one format for all), which has a place for them and for a shifter's gears: its `hrv`
messages and gear changes; a ride without either went as a TCX till then.
A strap may send its pulse with no RR intervals at all -- the maintainer's HRM-Pro Plus over Bluetooth did, 2026-11-29:
with the box on, a strap that has sent its pulse 20 s without one is said to send none (its 20 s counted anew after
5 s of silence, when its pulse is let go), in a box on the warning colour
under "Record HRV" while it lasts and once in a ride, 15 s in (`tests/test_virtual_ride_hrv.py`,
`tests/e2e/test_virtual_ride_hrv.py`).
The zones of the pulse are shares of the rider's maximum heart rate. Its field stands empty until they give their own,
185 in it as a placeholder and the words under it saying that the zones are worked out from that; while a strap is on
and none is given, a box on the warning colour under the devices asks for it (the maintainer, 2026-12-26), its link
opening the field in the rider's section, by their height and mass (#786; under the devices until 2027-01-02). A number past
the field's bounds, 120 to 230, is written back as the nearest of them, which the zones go by, as the rider's height
and mass are.
A smart trainer is sent one command at a time, each once it has answered the one
before, as FTMS requires; a trainer that never answers is given two seconds a command and driven all
the same. A trainer that no longer grants control is asked for it once more and, if it still says no,
is shown as not under control and left alone; a grade sent before the trainer reconnected is sent
again. A trainer may stop its session by itself while the pedals stand, down a long descent, and then takes the next climb's
grade and holds none of it (a rider's complaint, 2026-12-25: the speed fell on the climb, the resistance stayed): one
whose Fitness Machine Status says it stopped or paused, and one that answers and whose data showed no pedalling for 5 s,
is started again (Start or Resume) as the pedals turn and told the grade, or the power, anew at once; one that fails a
setting is started again the first time (`tests/e2e/test_virtual_ride_trainer_stops.py`). A trainer that knows no
FTMS is driven by its maker's own way (`js/bluetooth.js` `OWN_WAYS`; a rider's ThinkRider X5 Neo was taken for a power
meter, no climb came to the pedals and nothing was said, 2026-12-25): Tacx's, ThinkRider's and others made after them
by ANT+'s FE-C pages sent over Bluetooth, Wahoo's from before 2020 by the point beside their power. Both are told
the rider's and the bike's weight, which FTMS has no place for, and hold a workout's power as the rest do. One that
has FTMS as well goes by FTMS, but for a ThinkRider, whose FTMS gives its power and takes no grade. Nothing answers
these messages, so five settings in a row that did not reach a trainer, of any kind, are said as a refusal is
(`tests/e2e/test_virtual_ride_own_ways.py`). A trainer still coming in is told nothing: a phone does one thing with a
device at a time, and a setting written meanwhile cost it its readings. A ride on a trainer that does not ride the
route -- it gave no control, or it refuses the grade or a workout's power -- says so under the grade in words, dark on
amber, rather than only writing "gradient" where "trainer 2 %" would stand;
once a ride, after any message already on screen, a message says why. A refusal belongs to the connection that
made it, a trainer holding a workout's power is riding as asked, and a bike that only sends its data (no
control point) is not warned: its resistance is set by hand. A box on the setup page is ticked from its
box and its words, not from the empty row beside them. A trainer whose Fitness Machine Feature says it holds a
power (Power Target Setting) is set to
a workout step's power instead of the grade, within the range it reports, while the lock -- the power's plate -- is
shut (FTMS Set Target Power) -- shut at every workout's start, whatever the last one ended with (the maintainer,
2026-12-16: the workout's ERG switch moved into the power's lock, one button for every power held); open, it goes back
to the grade and the rider holds the power by feel. What ERG
holds is chosen beside the trainer's difficulty (`settings.ergBy`, the maintainer, 2026-12-03): the trainer's power, its
own measure, as before; or the power meter's -- the leading power, the one "Sensor readings" gives --
the trainer then told the target scaled by its own power over the leading one, both averaged over 10 s (`ErgMatch`):
a crank meter's jumps averaged out, only while both read 50 W and more, the scale kept within 0.7..1.3, and 1 while
the trainer's own power leads.
A rider not yet off, paused, or stopped for 2 s rides a flat road instead of that power, and ERG takes it back
after 3 s of pedalling: holding a power, a trainer brakes a slow flywheel as hard as it can, and getting going
against it is a fight (the maintainer, 2026-12-02).
The power held (the maintainer, 2026-12-16): the lock is the power's whole plate -- a lock in a line of its own under
the plates did not say what it held, and a small one by the power's unit was too small to hit while riding --, its sign
at the plate's right as tall as the figures and their unit (a list of the plate's devices under them keeps the whole
width), and a double click on it a single press. While the trainer holds a power the sign and a ring round the plate
are coloured by how it keeps it, as a workout's figures against their target -- green within 5 % of the power, yellow
within 10 %, never closer than 5 W and 10 W, red past it, and in a workout's step that asks a cadence the worse of that
and the cadence within 5 and 10 rpm where a cadence is read --, grey as the other plates while the lock is open (the maintainer, 2026-12-17); under the
pointer a coloured sign keeps its colour. In a ride free or together under
way -- not its countdown --, on such a
trainer, pressed anywhere it has the trainer hold the power ridden -- its last 3 s' average by time, in 5 W, from 20 W
(a child rides at some 40 W) and within what the trainer holds; below 20 W it asks for pedalling and holds nothing --
whatever the road. While it holds, the power held and its - and + either side, moving it 5 W, stand in a line under
the plate, their middle under the plate's as far as their line allows -- on a phone they are wider than the plate and
start at its left -- (E, + and - too, taken by their place on the keyboard; a key held moves it once, Ctrl or Cmd with
them is the browser's); the power held is words, as the average under the plates, not a button. Pressed again the
trainer rides the road again. The plate grows for the sign where the lock may stand unless a plate beside it lists
its devices -- their names keep their room, and the power's figures are drawn smaller beside the sign where they are
short of it --, and its figures keep the sign's room from a ride's countdown on, so that nothing moves when the lock
shows at the start. Its name says what it does; aria-pressed whether it holds. In a
workout the lock shows from the countdown, with no line under it: the steps set the power, and its name says the
trainer holds the workout's power. The colour shows only while the trainer holds a power -- not on a workout's step
of no power, where it rides the grade, on a pause, while the trainer is away, nor while it has let a stopped rider go.
Stopped, the trainer lets go and takes the power back as ERG does, and what it holds is chosen the same way
(`settings.ergBy`). A race and a time trial have no lock: a race is ridden on the road. Either lock waits through the
dropout of a trainer that held a power when last online, shown where it was -- a press then says the trainer is
reconnecting --, and the trainer back is told the power again; a trainer that holds none shows no lock at its dropout.
The lock goes with its ride, and with a
trainer back that holds no power, which is said. On a 320 x 568 phone held upright the words said in a workout keep
clear of the step's box (`js/lock.js`, `tests/e2e/test_virtual_ride_lock.py`).
Back on the setup page a trainer is set to a flat road, not left holding a power. The plan screen lists (Training,
issue #712, `specs/712-training`) the member's own workouts of the site -- the dated ones in their own eight days and the
undated ones --, once they connected intervals.icu the cycling workouts planned there for today and the next seven days
that are not the site's own sent there or brought from there (issue #471) -- until they do, a line that such workouts can
be here, with a link to connect it (the maintainer, 2026-12-26) --, and "Ready workouts", in their groups; a
guest sees the ready ones alone. A workout by FTP with no FTP to ride it comes greyed, saying why: take an FTP test, or,
for a guest, sign in. The own plan by gears and cadence left the ride with its editor: a member's kept plan became their
workout "My plan" on Training (FR-712-033); the bike's chainrings and cassette stay with the bike's settings. A picked
workout comes in watts through the site and is ridden step by step: a step lasts its minutes, its metres or -- open --
until the rider presses on, its time then counted up and the plate saying so; a range of power is held at its middle and
shown whole, the cadence and the heart rate a step asks for are said on the line under its target and their figures
coloured as the power's is (within the range green), the heart rate never driving the trainer; the step's name, else
its part -- warm-up, interval, rest, cool-down --, heads its title; its target (a ramp moves from one power to the
other) -- a line for each, the power's saying who holds it ("ERG: the trainer holds the power" while ERG holds it) and
the cadence's under it (the maintainer, 2026-12-02: on one line, "the trainer holds it" read as holding the cadence),
the box keeping its size and the reading plates by it their place through the plan, ERG on or off, a strap gone
quiet or not --,
the cadence it asks for, its cues as messages on the way, the time spent on the target -- the power's figure green
within 5 % of the step's power and yellow within 10 %, never closer than 5 W and 10 W (5 % of a child's 40 W is 2 W,
less than a reading jumps; the maintainer, 2026-12-17) -- and the time on the target, counted on the power as read
within the same 5 % and 5 W (the figure is graded on the power as shown, a mean of the seconds chosen if one is); a
rider without a smart trainer sees the target over their estimated power, and the demo rides it.
The rider steps through the plan themselves (the maintainer, 2026-12-22): either side of the step's time left a button
goes back -- to the step's own start past its first 5 s, else to the step before, as a player's back does, so a step
gone on from by mistake is one press away -- and one goes on to the next step's start, none past the last: a plan ended
by a press could not be gone back to, and ending early is the pause's Finish. A step gone to is said and begun from its
start -- a gear step's gear shifted, ERG on its power, the plan's time to the end with it, a step passed over no longer
ahead --; the steps passed over and
their cues go unsaid, a step gone back to says its own again, and what was ridden of each step stays its own, the time
on target too. The countdown's first step has not begun: the buttons wait for the ride, and the pause's window covers
them, its arrows taking no step either. The plate keeps its size and the buttons their place from step to step, on a
short screen too, where the time left is not shown and they stand beside the target's figure, 12 px apart, the box no
taller than before; it is no wider than its column -- on a tablet held upright, between the steps' list and the map, the
time left takes two lines --; on a phone each button answers a finger across 44 px (`js/workout.js` planStepBy,
`js/ride.js` Work).
Only the picked workout's source and id are kept in the browser (`settings.planPick`), and with none picked, or one that
did not load, the start waits until one is (`tests/e2e/test_virtual_ride_workouts.py`). A finished ride names the
workout it rode and the rider's own day, and an FTP test's results say what it came to: the FTP proposed, the same one,
or why none (FR-712-031). Under the plan screen
the plan to ride is drawn a bar a step, as long as the step and as high as its target: the power where the plan
sets one (a ramp a slope), else the cadence, each bar titled with its time and target. A frame's time is ridden in steps of at most 50 ms, so the ride keeps real time on a device
that draws few frames or many. Every ride goes on whatever becomes of its page (the maintainer, 2026-12-05;
tmp/tasks.txt tasks 2 and 8: another app over a full-screen browser stopped a group race, its rider 30 s behind, and
the file sent to Strava had all before it 27 s late): a hidden page draws nothing but rides on from a worker's ticks,
ten a second (`js/ticker-worker.js`, `js/loop.js` `rideStep`) -- its devices read, the trainer told the road, its track
written, the site told where its rider is -- and pauses for no one; a browser frozen whole for more than 5 s -- the lid
closed, the system asleep -- has its ride's time run on through it, its rider stood where they were, a stop in its
track and zeros in its power log, and says so on the way back ("The browser froze for 1:30: the clock ran on, you
stood still"), the sights waiting for it; a ride or race together's time is the real time from its start, whatever
its page went through (`tests/e2e/test_virtual_ride_hidden.py`). Production names each file after a hash of
its content, as it names the page, and the page links those names (`cycling_site/storage.py`), so the
page and its files are cached together. The ride
runs in the browser: the page talks to the site only through `Site.req` (`js/site.js`), to
`/api/v1/virtual-ride/` -- who rides, a member's records and rides, the lobby and group races, a
finished ride and its Strava upload, the workouts planned in intervals.icu. The page is updated from delivered revisions. It speaks the language its address names (`?lang=ru|kk|en`, which the
site's page passes from its own; Russian without one): its texts, units, number and date formats
and the names of its routes, landmarks and riders come from the page itself -- its words in `text/`,
the names in `maps/` and `data/`, the formats from its language and locale (`LANG`, `LOCALE` in `js/page.js`) --
rather than from the translation catalogues: an exception to FR-SHL-006 that keeps the page standing on its own, apart
from the site's templates. A route name the page sends with a saved ride or a group race is in the
language the page spoke then; the page itself shows the routes it knows in its current language,
the profile shows the stored name. The site out of reach -- the internet gone, the site deployed (issue #730): a
ride rides on, and the ride screen says after 10 s without an answer that there is no connection, until its
first; a page the site refused (401, 403) asks it again in 30 s; a ride the site did not take as it ended is kept
in the browser under its member (`virtual-ride:unsent:<id>:<client id>`, the page naming its member on its calls) and sent by itself, never twice (its client id) --
with the site's answers to the page, as the page opens, or by the results' "Send again" -- its results saying
why, and, the page once closed, to open it again within a few days: nothing goes while it is closed, and Safari clears
what a site keeps after seven days without a visit (2027-01-02) -- and the history "not sent to the site yet"; one the browser could not keep says not to close the page, and
closing it asks first (`tests/e2e/test_virtual_ride_unsent.py`, `test_virtual_ride_hidden.py`). A guest's ride on the web is
the open page's alone (below). A member's page records the ride's track, a point a second, each at the real time
it was ridden -- its pauses in, so a pause is a stop in it, the ride's own time leaving them out; on a pause nothing is
ridden or written, and the plates still show what the devices read, the demo alone standing with the ride (the
maintainer, 2026-12-12); a rider who stops is a cadence of 0 in the ride's files where its cranks were read at all,
not a turn left out, which a file's reader held through the stop -- and ending as the
ride is saved, so its files place every point when it was ridden, each in a second of its own
(`tests/test_virtual_ride_strava.py`): where
the rider is on the route's map (a route follows the streets its description names, along OpenStreetMap's
ways on the side a rider keeps to, each corner rounded within the street; its heights are SRTM's, smoothed over
150 m, and the page lays its points 4 m apart along it and averages their heights three times over 60 m, so the
grade rises and falls without steps, and bends it between them as their ways say, so a rider turns through a
corner smoothly; the map's sights stand where OpenStreetMap has them), height, distance, speed, power, cadence and pulse.
The site keeps a saved ride's track packed, a file a ride on its media disk, under the part it never hands out
(`trainer/tracks.py`, `tests/test_ride_tracks.py`; the maintainer, 2026-12-05: the disk grows more easily than the
database): each value to the precision the page writes, kept as its difference from the one before, gzipped -- 14 KB
an hour of riding where the database kept 97; the database keeps none of it (the tracks it held before were moved
to the disk, #597, and its copy dropped). A file that cannot be written -- the disk full or gone -- fails the save,
the admins told: a ride is not kept without its track, and its page says so in its language (the maintainer,
2026-12-06). A file lost, cut short or garbled reads as no track, the admins told; a ride's file goes with the ride.
The setup page lays its sections one a row -- the route, the mode, group rides ("With friends" until #723), the rider,
the devices and the bike, the ones set once last; then a sixth, Appearance (the maintainer, 2026-12-23; Graphics, the
desktop app's alone, until then): what the ride's screen shows, what matters most first (#786) -- "Sensor readings"; the
segments' windows to show, two boxes (the mode's until 2027-01-02), then what those windows show, chosen whether or not
either is on (`tests/e2e/test_virtual_ride_segments.py`); the Nearby table's figures, these
and the readings in two columns on a computer --, each on a plate of its own under its name, framed and shaded apart
from the section, as a group ride's card is, and so are a race's checkpoints in the second
(`tests/e2e/test_virtual_ride_appearance.py`), and over them the view while riding, with the rider until 2027-01-02
(#786), and in the desktop app alone the headlight, the lamps along the route, how the app draws on this computer and
the date and time the sky shows -- now, or one chosen (2026-12-14) -- with the lines on where the rides go under them
all; a 320 px phone never scrolls it sideways, whatever a remembered device is called or a menu has chosen, Safari
included, and the route cards keep inside their section, what the chosen route passes said on one line under them
(#786; in every card until 2027-01-02, its start and finish two screens down on a computer and four on a phone;
`tests/e2e/test_virtual_ride_setup_places.py`). Each section folds by its header, as the cabinet's do (the maintainer,
2026-12-09): the whole header is the button, a finger's 44 px, its chevron down while the section is open and aside
while it is folded, and a folded section is its header alone; each is open until folded, and the folded ones are kept
with the settings -- in the browser and with a member's account. A section the page opens to show what is in it -- the
friends' one on a group's link, the mode's when a workout from intervals.icu has not loaded and holds the start -- is
open for that visit alone (`tests/e2e/test_virtual_ride.py`). The mode offers a free ride, a workout and a race with
opponents, in that order, and opens on the free ride (the maintainer, 2026-12-28): the race was the default until then,
and stored settings cannot tell who picked it, so it is moved once and kept by whoever picks it again.
Every field of its sections and their windows -- a dropdown, a number, a date or a
time, the Nearby table's figures and a group ride's own among them -- takes one look (the maintainer, 2026-12-23): the
line's frame on the panel's colour, rounded 10 px, 14 px words; 44 px tall where a finger taps, at least 37 under a
mouse (a date or a time a little taller by its own controls); one put out of use fainter. WebKit draws a dropdown
its own way otherwise: there the page draws its arrow, 3:1 against the panel, and keeps the words short of it
(`tests/e2e/test_virtual_ride_fields.py`). A hint stands nearer to its own box or field than to what comes next, a box's
right under its box (the maintainer, 2027-01-02: between two boxes it read as the next one's;
`tests/e2e/test_virtual_ride_setup_places.py`). The page has one volume (the maintainer, 2026-12-19): the menu's music
(`data/menu-music.mp3`, looped) while the setup page is on screen, twice quieter than the volume says (the maintainer,
2026-12-25), and a ride's world's sounds through a ride, as loud as it says -- no music in a ride (`audio/sound.js`). Its
slider stands at the bottom right on a computer, beside Start in the menu as among a ride's controls (the maintainer,
2026-12-25: it jumped there from the menu's top corner), and in the top bar's right corner on a phone, above My records,
which leaves it no room beside (the records
close by their Close button or by a click on the dimmed page beside their card); its volume is kept with the member's
settings (`musicVol`), as their height is -- 0, silent, for a new one, the web's and the app's alike (a page that sounds
unasked is the maintainer's bane), a kept one sounding from the page's first touch; the app's menu waits for none, its
music playing from the start or as the account's settings arrive (issue #823). The music plays while the setup page
is on screen and the volume is above 0 -- from the first touch of the slider, as a browser lets a page sound -- and
stops for a ride; a browser that refuses to play it stays silent, and on an iPhone, which lets no page set an element's
volume, the slider only turns the music on and off (the world's sounds go through Web Audio and follow it). The same
slider stands among a ride's controls, beside the camera, the snapshot and the pause, on a screen over 900 px wide and
440 px high -- the site's frame on a small laptop is 448 px high at least, a phone on its side less than that --, the
web's and the app's alike (the maintainer, 2026-12-24: in a ride it was on the pause alone) -- without
its word under 1200 px, the route's profile needing the room; a phone's row has none for it --, and is moved into the
pause while the pause is open, so a ride's sounds are set there too: a speaker, the word
"Sound" and the slider, named "Sound: volume of the menu's music and the ride's sounds". Dragged in a ride, it leaves
the ride its keys. A ride music volume kept from
before (`rideMusicVol`) goes as the settings load, the menu's kept as the one.
A ride's world is heard (the maintainer, 2026-12-19, tmp/tasks.txt task 25). Each stretch of a route is a zone -- a
kids' map's biome by its name, a real map's land by its scenery (a city's town -- a street's traffic, recorded: a
park's birds there were heard as a jungle, the maintainer, 2026-12-21 --, a gorge's mountain, the steppe), a
town's sounds rising as the buildings within 150 m of the road do -- with its beds, real stereo, looped (each round
overlapping the next by 3 s, faded at equal power, so that no seam is heard), faded into the next zone's over 150 m
either side of where it begins, the one falling as the other rises, and its calls now and then, left or right. Kitty
Town's cats meow, purr and chirrup themselves, each from where it is, in its own time and at random, by the clock all
riders share: riders in one place hear the same cat at the same moment, as they see it in the same place, on the site
and in the app alike (the maintainer, 2027-01-02, issue #845); so do the Sea of Monsters' gulls, goats, bats, dolphins and
whales, and its two monsters are heard as they are seen: breaking the water, crying over the road, falling back. What its
road runs through -- rock, a tunnel of glass on the sea's floor, a tube over its rift -- is heard from mouth to mouth,
faded at once where a land is over 150 m (issue #814). What is
heard where is `audio/zones.js`'s, apart from the drawing: a sound and a map's look are changed apart. Nothing is made
for a member whose volume is 0 -- not even the page's sound context -- and the world falls quiet as a ride ends. The
web plays a zone's day and these animals; the desktop app adds its night by the sky's clock and each thing's sound where it stands
(`specs/618-desktop-client/spec.md` FR-DSK-077). A ride's moments have a quiet sound each, on the web and in the app
alike (the maintainer, 2026-12-19): the countdown's last three seconds and the start, a lap, a lap record -- the
lap's own window saying a lap faster than its best before it, one that counts as the route's record has it (no demo
mode in it, no wind over the record's) --, a Strava segment ridden and one ridden faster than its best, a checkpoint, the
finish, a workout's next step and its warning ten seconds before, a kids' map's star, a device lost in a ride and back,
a snapshot, a calibration done or failed; one sound once in 0.12 s, so that a run of stars is a sparkle, and moments
told together heard as the one that matters most (the finish over its line's checkpoint, a record over its lap); the
sound sleeps while no ride is heard, a moment waking it till it is over. Every biome
of every route has its zone: a route is added with its sounds, and a route may be heard at a scale of its own -- on
Thumbelina's, whose rider is a thumb tall, its zones' beds and calls an octave lower and twice as slow (`audio/zones.js`
"routes"). A real route may have zones of its own by its metres from the start line (issue 741, 2026-12-25: a village, a
stream, a pine wood, the sea beside the road): it is heard by them alone, not by its scenery nor its buildings, and on
a road ridden out and back the same both ways. The Cosmostation is a town through the city to the eco-post (the
maintainer, 2026-12-21), then an autumn gorge: its leaves and river, the river among the spruces, the wind over the lake
and, by the snow, a cold one.
The page's credits line names the sounds' kinds and links their authors (`audio/CREDITS.txt`). The files are MP3, one format, made by `scripts/virtual_ride/sounds.py` from public domain, CC0 and CC BY
recordings and the site's own synthesis (`scripts/virtual_ride/sound_synth.py`), each credited in `audio/CREDITS.txt`
(`tests/e2e/test_virtual_ride_sounds.py`, `tests/test_virtual_ride_sounds.py`). The pause's three buttons keep one row
on a 360 px phone in every language (a modal's card wider there and its buttons' words at 13 px; "Back to the menu"
was cut off at its edge) and take two rows on a 320 px one. Their words say what each does (the maintainer,
2026-12-04: "Back to the menu" kept nothing of a free ride, and nothing said so), and the pause offers the same three
whatever the ride and its moment (the maintainer, 2026-12-07): "Resume"; "Finish and save" -- greyed out on the start
line, where nothing is ridden yet, the pause saying so, and alive once a group's start passes with it open -- saves the
ride as ridden: a free ride of any length, a workout, a ride together on a loop, a race over and cooled down with its
cool-down in it, and a race before its line, alone with bots or gathered, ending where it was left on the loop and
titled "Race stopped before the finish", so it sets no time or best average power on its route and takes no place;
"Leave unsaved" saves nothing -- a ride together's card offers to carry it on. A group race left past one's own start,
saved or not, asks first, in the pause itself -- a first press says what it does, a second of the same button does it;
a browser's dialog stopped the ride behind it --: as telling its judges "I'm done", its rider has left it for good --
did not finish in its protocol, the bib and the crossings made till then kept, none after taken, no way back, its card
saying "You left this race" at once --, and its card's "Leave" asks the same while the site says leaving would be that
(`tests/test_leaving_a_race.py`, `tests/e2e/test_virtual_ride_pause.py`); before one's own start, or from a ride
together, they may come back. It offers a member who
has not connected Strava to connect it with Strava's button, and tells one who has that the rides go
there, with a link to Strava's row on the profile's card of connected services (`tests/e2e/test_virtual_ride.py`);
the results say when the ride is on Strava ("View on Strava") or why not, with "Send again", and beside the
services' words offer "Save to a file" to anyone, a guest too (the maintainer, 2026-12-14): a FIT file the page builds
itself from the ride's track, message for message the one the site builds for the services -- so it is there with no
account and no network, in the desktop app too --, named by its route and when it began; a ride in demo mode or with no
track is offered none (`js/strava.js` rideFit, `tests/e2e/test_virtual_ride_kinds.py`, `desktop/smoke/start.test.js`); a
ride Strava already has is linked to that activity, never sent twice; the page asks Strava how the upload goes 5, 15
and 30 s after the save -- each question spends the read limit that signing in and the live segments share (the
maintainer, 2026-12-05) -- then says to look in Strava later; and a ride a service's limits hold back says when it goes
there (`tests/e2e/test_virtual_ride.py`). What waits for a service -- a ride saved before the member connected it,
one it refused, one its limits held back -- the site sends itself ([accounts](accounts.md), story 6). So after every
ride a service could take the results offer, under the ride's figures, the services the member has not connected, each
with what else it can give -- the segments on the route from Strava, the planned workouts from intervals.icu --, its
room held empty until the site has the ride, so nothing moves under a finger; the desktop app's Guest is asked to sign in
first, as a guest on the web is beside the ride's file (below). A service opens in a tab of its own: the results stay, and lose what the rider comes back with connected. "Do not show
again" puts the offer away, the app's Guest's and a member's each kept with their settings (the maintainer, 2026-12-26;
`js/strava.js` connectHint, `tests/e2e/test_virtual_ride_connect_hint.py`).
A ride sent to Strava or intervals.icu goes under the name of
the event it was ridden in -- the one its race holds the timing of, else one made from its ride or race on the
page, a coffee ride say; a published one the rider may see, whatever their role: never a deleted or unpublished
one, nor a hidden or invite-only one closed to them -- else under its route's as the page they rode on named it, in
that page's language, and carries a description: an invitation to ride with the club and the virtual ride page's
address. An event's name, the invitation and the address are in the
rider's language (an event with no name in it goes under another of its names) -- their profile's choice, else the
language of the page they rode on -- the club named by
`ORGANIZATION_SHORT_NAME`, else `ORGANIZATION_NAME`, else the site's name (`trainer/invitation.py`,
`tests/test_ride_invitation.py`).
On the web a guest's rides, records and history are the open page's alone, and nothing of them stays in the browser (the
maintainer, 2026-12-28: a rider's race was gone once they had signed in, and a computer may be anyone's). The page says
so in red, in the pause with "Sign in" beside it and in the results over "Save to a file" and "Sign in", and closing it
asks first, but for a ride in a file or in demo mode. While the page holds a ride, or one is under way, "Sign in" opens
on a tab of its own, which ends on a page of the site saying to go back to the ride's tab (`/virtual-ride/signed-in/`),
and so do the site's own "Log in" and "Create account" over the ride, in its menu and its hint, and the hint's "Confirm"
to one whose address is not confirmed; looked at again, the ride's page finds out who signed in, and those links, drawn
for a guest, are gone. The ride whose results or pause "Sign in" was pressed in goes to their account by itself, if that
was within half an hour; anyone who signed in otherwise is first asked, by their name, or their address where they gave
none, whether the rides held are theirs -- "This is not my ride" lets them go --, off a ride alone; a ride under way is
the member's from then on, asked about still as the page closes, and copied as below, till it is saved. The account's
settings come at the menu, so till then the results offer the menu alone and no "Once more", which would ride with a
guest's, nor the services, whose "Do not show again" would go with a guest's. From the press of "Sign in" the tab's own
memory (`sessionStorage`, gone with the tab) keeps a copy, a ride under way as it stands too, made again each time the
page goes out of sight: a phone may put it away from there, and an app's own browser with no tabs opens the sign-in over
it (`js/guest.js`, `tests/e2e/test_virtual_ride_guest.py`). The desktop app keeps its Guest's rides as files instead
([the desktop client](../618-desktop-client/spec.md)). An account whose address is not confirmed is a guest too: wherever
the ride asks a guest to sign in, one signed in already is told to confirm the address instead, with a link to the
profile, which sends the letter again (the maintainer, 2026-12-26; `unconfirmed` of `/me`, `js/site.js` guestWords). For a
confirmed member the page saves every finished ride through `/api/v1/virtual-ride/`
(see [the API](api.md)), and their records -- best time per route, peak power, top speed, totals --
are derived from those rides and shown on Training's Records, the profile keeping a summary ([accounts](accounts.md));
the ride's records window leads there; rides in demo mode
are kept but never count, in a guest's totals on the page too (the maintainer, 2026-12-09). The page's own list of the member's rides names each as the profile does -- a workout, a free ride,
a ride together, a group race, a time trial; a race alone by its route and place -- marks wind and the kilometre a
ride from further on started at (`tests/e2e/test_virtual_ride_kinds.py`). The route's box "Wind", at the foot of its section
(#786; in the mode's until 2027-01-02), sets a wind -- the bearing it blows from, one of
eight, and its speed, 1-30 m/s, the most a smart trainer can be told -- kept with the other settings (in the
browser, and with a member's account): the air drags each rider by their speed through it, the wind's share along
their way (the side wind is left out) -- a tailwind faster than the rider pushes, and only a safety net of 500 km/h
holds a rider's speed beyond what the drag allows (the maintainer, 2026-12-04: cut at 108 km/h, 5000 W in a tailwind of
30 m/s rode as without it) --, a smart trainer is told the wind against the rider, the HUD says it is
ahead, behind or beside them and the minimap, north up, shows it as an arrow the way it blows with its speed, and the start's
summary names it. A ride with wind is saved with it and marked so; it counts for peak power, the rider's own, and
for its time on the route in a wind of up to 10 m/s -- round a loop a wind mostly costs time, a light one of the
best bearing taking 1.5% off at the most --, and sets no top speed, which a wind behind the rider makes. In a group race every member rides in its host's wind, kept with the race and
named on its card; its host changes it on the card until the start, an admin through the API too (`PATCH
/api/v1/virtual-ride/groups/<id>`, 30 m/s at most), and a page already on its line rides in the new one; the own wind is for riding alone (`tests/e2e/test_virtual_ride.py`,
`tests/test_virtual_ride_api.py`). Appearance's box "Strava segments", for a signed-in member, races the member's starred Strava segments the route rides against their own times only -- its line under it says so --; the fields its window may show are chosen under it whether it is on or not, each a box (time on the segment, gap to the best, to go, done, place among the member's efforts, gap to the effort ahead, projected finish, the best time, gradient, average speed and power, the segment's profile; and as a segment comes up what Strava gives
of it, with its subscription or without: the best's day, the times ridden, its steepest grade and a climb's category), all kept with the other settings. The box's line asks first for what is missing -- signing in, or Strava's permission to read the member's segments and efforts, in a box on the warning colour that names the permission Strava has not given and links to connecting Strava again (`?segments=1`), which asks for every permission -- and otherwise names the member's segments on the chosen route; the starred list is read again at each start, so a segment starred while the page was open is raced, and a start Strava does not answer rides the list read before it; a ride started with the box on and that permission missing says so in the ride, 10 s after its start's own words. A segment is on the route where its start, its end ahead within half again its length and its line between them lie within 30-45 m of the route's, so a road ridden out and back takes it the way it runs, and every lap of a loop; a window on the left comes up 500 m before its start, times it from its start to its end in the route's metres against the best effort's pace, shows its result for 12 s against the best it raced -- a lap's before the next lap's try, begun where it ended -- and says it in the toast, the results of one step a line each, which stands clear of the window -- right of it, and above it on a phone held upright; up to three windows stand side by side on a desktop (the maintainer, 2026-12-08: a segment ridden hid the next coming up) -- picked as the tries under way, then the results just in, then the segments ahead, nearest first, as many as stand clear of the demo power's panel, each keeping its place while shown and a new one after them --, the toast then above their row, clear of the table of riders nearby, and kept where it is while it shows: a window more waits for it to be over; a phone held upright (up to 640 px wide) or any screen under 700 px tall -- a phone on its side, a low window on a desktop -- keeps one, and in a workout, whose target brings the figures at the top further down, any under 800 px (`tests/e2e/test_virtual_ride_segments.py`); on a phone's screen held upright too low for the whole of it between the figures and the map's card -- the ride on the site's own page among them -- it leaves its little profile out and keeps its first two fields, up to 620 px tall, in a workout its first four up to 700 px (`tests/e2e/test_virtual_ride_every_plate.py`); a try then counts for the rest of the visit, kept in the page alone -- among the member's efforts and their count, and as their best with its own pace when it beat it, so a loop's next lap races it (`js/segments.js`, `tests/e2e/test_virtual_ride_segments.py`). A try is timed on the ride's clock, from its start's moment to its end's, as the route's record times a lap -- a pause in a ride together and a frozen page's gap in it --, and a segment that begins where the ride does -- a lap's line, the route's start, within the 4 m a start is found to -- is timed from the go, the seconds stood after it too. The box beside it, "The route's lap as a segment" (the maintainer, 2026-12-19), for a member or a guest, its line saying its figures come from their rides on the site, shows each lap of the route -- from its own line, as long as a race on it runs: the lap the route's record times -- in the same window without Strava's mark and with the same fields, named by its number from the ride's distance, as the record counts its laps (a page come back mid-ride counts on;
the ride's own word of a lap counts from where it began), against the member's best lap (the route's record, its day and laps ridden; no place among them, the record keeping no list): a ride begun on the line itself has its first lap under way from the go, one begun further on -- a metre on too -- counts down to the next; each lap counts for the rest of the ride as a segment's try does, so the second races the first -- a ride saved counts in the record, and so in the next ride's window -- but none with demo mode's seconds in it, ridden in a wind over the record's or in a ride come from another browser, as the record keeps them; it gives way to the Strava segments -- under way, done or coming -- on a screen of fewer windows; a segment read after the go that begins where the ride did is timed from the go; its result is said with the new lap's number, or a race's finish words, under it. Members ride together as the mode says: a free ride gathers a ride together
(everyone starting at once; never a time trial nor held by an event, though one may announce it), a race a race with its settings at hand -- a group race or
an individual time trial, the gap between the categories' starts or the interval between the riders', whether
categories draft each other -- and a workout a workout together (specs/723-group-workouts): everyone starting at
once, each on the workout they chose for themselves in Workout, on the road as a ride together, with no finish, saved
as each rider's workout with its group and no places -- or, as its maker sets it in block 3, all on the one workout
picked in block 2, each by their own FTP (one in watts, an intervals.icu one and none picked said there on the warning
colour), a rider with no FTP asked for theirs in a window before it starts -- Start too --, its event's draft saying
everyone rides its organizer's workout; a link to a ride or a race opened in a workout turns the page
once to the mode that rides it, and a link to a workout together any other page to a workout. The
settings page lists who else is on it, each with what they ride and where -- a workout, a free ride, a race alone,
or their group's kind: a ride or a workout together, a group race, a time trial
(`tests/e2e/test_virtual_ride_kinds.py`) -- and
the open rides and races, each card saying which; a member gathers one
-- what the mode is, a line over the button saying it is chosen in the mode's section (#786) --
on the chosen route with a start 20 s to 1 h away (the
page offers 30 s to 1 h) or at a date and time on their own clock, up to a year ahead; one host's races start an
hour apart at least, ten waiting at most (every lobby lists them all), and a member joins any race an hour from the
others they are in. Others join, and every
member's page starts it at the same server time; a page waits only for its member's race starting within the hour,
and a card further ahead names its day and time; on the card of a ride or race the member is in, the time to its
start counts down each second in days, hours, minutes and seconds, and "Go to the start" takes them onto its
start line whenever they like, counting down there by the clock to its start -- the time left alone, the last ten seconds large; a time trial's
card and line count to the rider's own start, the line taking it again from the site as others come (its order
is by category, then bib, those who joined after its start last, in the order they came), and a race cancelled meanwhile sends them back to the menu, saying so; one who leaves
the line in those last seconds is not put straight back on it, and a second press on a card before the
first is answered asks the site nothing; back
in the menu before it, they may come again, and the ride takes them there by itself seven seconds before it -- half a
minute on a route whose surroundings come apart from its map, built before the line is stood on, unless it is the one just
ridden, its world still standing. A time trial without an event starts its riders an interval
apart in the order they joined, its card naming each rider's own start. A ride or race takes riders after its start
too, until none of its riders has ridden it for two hours, and never after the day of its start and the whole day
after it -- the days its Discord room lasts, counted the same way (`live.is_over`): a page closed by a power cut stops
sending, so nothing stays open for ever. Its card then says "Under way" and offers its members, its registered riders and,
where no event holds it, anyone "Join" in place of "Go to the start" -- anyone else still registers --: the latecomer starts from its start line, behind everyone, and their time runs from the race's start --
they stood on the line, brakes on (`tests/test_virtual_ride_rooms.py`, `tests/e2e/test_virtual_ride_rooms.py`).
A member whose page went off in the middle of a ride or race together -- a power cut, a crash -- comes back where the
site last saw them, as if they had fallen there (the maintainer, 2026-12-03): its card offers "Continue from km X"; the
clock has run on, so they chase the group; the page kept the ride every 10 s in the browser -- its track, power, heart
rate and stats carry on, and it goes to Strava as one ride with a pause (another device starts its record at that
place). The others see them stood grey where they were, leaving no wake, until they come back, save a ride of it, or
it closes (`tests/test_virtual_ride_resume.py`, `tests/e2e/test_virtual_ride_resume.py`). A race's rider back in its
cool-down carries on from the race's result at the line -- the browser's own, else built from their time there, which
the site keeps with their membership -- and cools down on, saved from the pause; finished anew, the race took the time
the page came back at (the maintainer, 2026-12-05).
"Start" on the settings page rides the ride or race the member's link names -- under way too, until they have
ridden it -- or the one they are in, from an hour before its start to moments after it, as "Go to the start" does.
Under the button that gathers, an organizer, on a site with a Discord bot, finds "Create a Discord room" (kept with the
settings and so with the account): the ride or race it gathers gets a voice channel on the club's server, named
after its start and route, under the category the site names, with an invitation that never runs out; its card links
it, and a refusal of Discord's keeps the race and is said in words -- a server or a category with no room for
another channel (500 on a server, 50 in a category) so named. A race of an invite-only event gets its room as any
other, its link only on the cards and the event's page that the people the event is open to see; the event's page
says to who may edit it "The Discord room is open to everyone on the club's server: the site only hides its link from
those the event is closed to". A room lasts the day of the start and the whole day
after it, counted at the place of the race's event, else in the site's time zone, and a cancelled race's goes at once: the nightly cron
(`scripts/close_discord_rooms.py` before the deploy, `render.yaml`) has the site delete its channel and take its line
out of the event's text, where its words are the link, and the event's page offers it as "Voice chat on Discord"
beside "Go to the virtual ride" -- twenty a night at most, in fifteen seconds, the rest the next night (`trainer/discord.py`,
`tests/test_discord_room.py`). At a date and time a box, "Add it to the calendar as an event" (as the member left it last time,
kept with the settings and so with the account), sends the gather button on: it gathers the ride or the race then (or takes the member's own of that kind on
that route at that minute) and sends the whole window to the event form filled from it -- with the line of its Discord room, when it has one --
([events](events.md), story 1.6): a ride's words or a race's in ru, kk and en round the route's own way and finish
(each route of a map carries them, `event`), the type "Virtual Ride" and the discipline "Coffee Ride" for a ride,
"Road Race" or "Individual Time Trial" for a race by its mode; the route's start as its venue in the virtual world
-- "Virtual world: start of the route ...", so that nobody comes there to meet -- the one so named within 100 m of it,
else one proposed then under the nearest public city (public for an organizer, awaiting review for anyone else); the
ride or race itself, which the event's page opens as "Go to the virtual ride" and its forms show as its link, set by the site
and never typed (`Competition.virtual_ride`; `virtual_ride_url` in the API); a race's words
telling its registered riders to press "Go to the start" there or keep the page open,
in the description, which names no start: the event's schedule gives its rides' starts, each linking to its ride
([events](events.md), Story 11); the route's track, attached as the event's track file when it is saved unless the member chose a
file of their own; the ride's picture for a chat's card, 1200 by 630 -- the route's view in the virtual world
(`maps/<map>/views/<route>.jpg`, rendered from its scene) under the logo of the skin `RIDE_PICTURE_SKIN` names, the
title, the route's length and climb and the start's day and time at the event's place, in the page's language and
that skin's type -- shown on the form and attached as the event's link preview image unless the member chose one, and
drawn again from the lines kept with the event (`picture_lines`) whenever the start moves (`calendar_app/ride_picture.py`; a
route without a view, or a skin without a logo and fonts, has none); and for a race -- an organizer's only, as only an
organizer's form registers riders; a member who is none reads so once a date and time are chosen, with a link to the
request for the role, a guest does not (the maintainer, 2026-12-26) --
registration on the site with the categories Men (bibs 100-999) and Women (1-99), born from 1900 on, three
laps each on a loop, each as many riders as its bibs and the race 999, a Strava link asked of each and listed, and the race itself, which
the event holds once saved. The form takes its draft's extras only with the key the draft gave it, so a draft left
over never lands on an event made by hand (`calendar_app/draft.py`, `tests/test_event_draft.py`). The page fills
in the route's name, length and climb, the wind and the word on the button that joins it, and for a race how it
starts and, on a loop, whose laps -- not the start's day or time, which the site gives at the event's place (issue
#614). The event's days are its rides' from then on, as are the line under its link, built from their start when
shown, and the picture's day and time; its forms show them fixed, and the admin shows a ride's start read-only --
another start is another ride -- its other changes followed by the event as the page's are (`calendar_app/schedule.py`,
`tests/test_virtual_event.py`).
An event's "Repeat" (issue #613, [events](events.md)) opens `/<lang>/virtual-ride/?repeat=<event>&ride=<ride>&start=<time>`,
which the site hands on to the trainer only for a member who may repeat that event: a line over the gathering names
the event, and once the account's settings are in, the form is filled as the event's ride was -- its route, a ride
or a race with its mode, gap, interval, drafting and ghosts, its wind, start, finish and checkpoints, each set as the
member sets it by hand -- at that date and time on the member's clock, the calendar box ticked
and the Discord box as the member left it, the line scrolled into view; the box's draft then names the event
repeated (`repeat`). A ride no longer on the site, or on a route the maps no longer have, leaves the form as it was
and the line says so, and for a race, whose event only an organizer adds here, the line tells anyone else to gather
a ride together for it (`tests/e2e/test_virtual_ride_repeat.py`). A member who leaves a race to come
hands it on if they are its host, to the rider who joined next, and only a host alone in it cancels it that way
("Cancel" cancels it for all). A host's account deleted leaves the rides and races they hosted: the author of an
event one is held in takes it on, and the rest keep no host -- their card says "A ride without a host" ("A race
...") and nobody but an admin runs them (`trainer/pairs.py`, specs/716-invite-only-virtual-rides). Each
race card has "Share", by the site's one rule for share buttons -- a touch screen's share sheet, a computer's
clipboard (issue #613) --, to `/<lang>/virtual-ride/?group=<id>`;
that address opens the trainer with the race marked on its card in words and colour and scrolled
into view, tells a guest to sign in and brings them back to it, and says when the race is over or
does not exist -- a cancelled one is nobody's and does not exist for anyone; one cancelled while a rider waits on its
line before the start is said to be cancelled. During a group race, or a free ride
on the same route, each page reports its position about once a second and draws the others it sees
(`trainer/live.py`; rows older than 15 s count as gone); whom it does not see it never drafts. Each report says when
its page read it, by the site's clock as the page reckons it from the quickest of its last 20 answers (those an
answer since shows were taken before the page's clock was set left out; a report sent before its page's first answer,
or from the menu, says nothing, and the site takes the moment it came), and a rider
is drawn where their report puts them now, its age running from that moment to the answer being read: their way
to the site and the answer's way back count, which left out drew them metres behind and jerking with every slow
answer. What a new report moves them by, from where the one before would have them at that moment, fades out, to a
third in half a second; more than 60 m, or a rider turning grey or back on the road, is put there at once: eased
towards it instead, a rider trailed a quarter of a second of their speed. A call the site has not answered in 3 s is
given up and made again at once, each one given up waiting twice as long for the next, up to 12 s: one never
answered held back every later call; an answer has the next waited for twice as long as it took, from 3 s to 12 s,
so that a slow site is not asked twice for every answer (one slower than 12 s is taken for a dead line and answers
none: waited for longer, a line that died would be found again that much later). A rider whose reports stop coming is carried on at their speed
for 2.5 s, then slows evenly to a stand 2 s later, not stood still at once
(tmp/tasks.txt task 7; `tests/test_virtual_ride_sample_time.py`,
`tests/e2e/test_virtual_ride_riders_smooth.py`). A ride together and
the free riders on its route see one another -- a closed one's riders (above) see their ride alone, and no free
rider sees them --; a race's riders see their race alone, and nobody else sees them; in a
race whose categories ride apart ("Categories ride together" unticked, its gap between them then 0 and not offered)
each category sees its own alone; a time trial's riders draft nobody, and see the others not at all or, as its host
chose ("Show the others as ghosts"), as see-through ghosts under the words "Time trial: the others are ghosts, no
drafting". Group results are the members' saved rides,
fastest first (a ride together names no winner, and no place: its results are not numbered, its rider is told
none, and its ride is kept with none); deleting one moves the others up. A ride in demo mode -- its power set by hand
-- is not among them and takes no place, the field still counting every member who joined (the maintainer,
2026-12-18: it counts among the others no more than in its rider's records; `trainer/records.py`). A race with protocols
(specs/495-virtual-race) is a race an event holds: made with its event from the trainer as above, or through the
API (`POST /api/v1/virtual-ride/groups` with `competition_id`, which links an event that links no race yet to it, as
the page's event does) by the event's organizer or an admin for any event published, not hidden and not over -- an invite-only one too
(specs/716-invite-only-virtual-rides) --, with the mode, gaps, interval and drafting rule the race keeps. Only riders registered for the
event ride it, and registering is joining: a registered member's card counts down, offers its start line -- which
takes them into the race -- and, in place of "Join", the list of the event's registered riders; anyone else's -- its host's
too, who rides it only once registered -- sends them to the event's registration (the card says which: `event.registered`, `register_url`, `participants_url`). A
race an event holds is the business of whoever may open the event, its host and its riders: no one else's lobby
lists it, a link to it opens nothing for them and they cannot join it. A ride or race has one event at most -- the
one it is raced for, else the one whose page opens it, as an event made from a ride gathered here does, linked once
-- and the two are one pair: deleting the event cancels its rides, cancelling its last ride still on deletes it (the
page asks first, naming it), a ride or race that has started is not cancelled, and a cancelled one is nobody's, its
link "missing" to all. It is closed when that event is invite-only or hidden: only its host, its riders and the people the event is open to find
it, and the lobby's list of who is on the page leaves its riders out for anybody else (`trainer/live.py`
`closed_rides`, `tests/test_closed_virtual_rides.py`). A refusal stays in the lobby's status line
for ten seconds. Each rides with a bib: the one the event gave their registration, else the first free one
in their category's range, kept across leaving and joining; the bib is drawn on every rider's back and named on
the race's card with the event, the rider's category, laps and own start. A rider rides their category's laps on a
loop, a route that is not one once; the control points are the start-finish line and the route's turns back, each
at its middle, where the way there and the way back come closest (`turnPoints`: Granfondo 2026's two, the smooth
one by Vostochka on Al-Farabi among them). The page reports each
crossing with its moment on the site's clock, the ones not taken yet with every call until one is answered --
from the menu too, so a rider gone back at once still sends their finish -- and the site writes the start list,
the categories' starts and the crossings into the event's timing streams as the device `virtual-race-<id>`, for
FinishProtocolGenerator's "Get data from site"; only while the event keeps its upload token, which never reaches a
rider's browser (`tests/test_virtual_race.py`, `tests/e2e/test_virtual_race.py`). On a phone (a coarse pointer)
the start's summary says a route with many houses, roads and trees (Granfondo 2026, the Medeu climb, the centre's
loop, every route whose surroundings are a file of their own) may run slowly. The settings page is separate from the ride and offers racing, a workout and free riding. It
includes rider height/mass -- from 70 cm and 10 kg, so a child rides too, the mass in tenths of a kilogram as
Training's weight log keeps it (FR-712-050: a changed weight is logged there, and a page with no settings of its own takes
the log's) -- and bicycle type/mass, with third-person view as the
default. A rider's bike is drawn as a bike is, on the web and at every graphics setting of the app (#803): its wheels go
round by the metres ridden, down a hill with the pedals still too, its chainring and chain are on the rider's right, and
its frame and fork clear the tyres of every type (`tests/e2e/test_virtual_ride_bike.py`). The rider's back is rounded a
little, as a rider's is, a race's number clear of it (#803). The rider wears UBT's orange kit unless they choose another (the maintainer, 2026-11-29): "Choose a kit" under
the preview -- or a tap on the preview -- opens a picture of each: the teams' first, in the maintainer's order
(2026-11-30) -- UBT's white and orange, Alatau Racing Team, RideBikes, Sundaybike, Dakam, then Almaty BroTeam
(2026-12-03: red under a darker red lace, "Almaty" over "BroTeam" down a dark front and high on the back) and Almaty's
own team (2026-12-31: graphite with yellow cuffs and hems, "Almaty" in the jersey's own letters across the chest, high on
the back and down the right leg, the city's arms on the chest, a yellow Kazakh ornament down the spine, the country's flag
on the outside of either sleeve; helmet and bike graphite) -- each as its riders' photos show it, with the team's name on the back above a race's number (UBT's orange's flag moved down to where the number hangs, its
name up where the flag was; the white kit carries the same flag there, the maintainer, 2026-12-04) and no sponsor's
logo, then each bot's twelve, named by their patterns, all different: a
profile that says a woman offers them on a woman's figure, one that says a man on a man's, and one that says neither --
a guest too -- both lists, the figure then chosen with the kit and sent to the others beside, who draw it. A kit is a
jersey, helmet, shoes and bike, and where a team's has them long sleeves, socks and words on the shorts; the rider's own
face and height stay; the choice goes with the settings, and the bot whose kit the rider wears stays off the start
(`tests/e2e/test_virtual_ride_kits.py`). The bike (its frame), the helmet and the glasses (the
maintainer, 2026-12-25), and the gloves (2026-12-30, #803), take a colour of their own: "Bike colour", "Helmet colour",
"Glasses colour" and "Gloves colour" under the kit open 31 colours, every bike's,
helmet's and lens's of the riders and kits among them, and what everyone has until they choose, "Same as the kit" and for
the glasses and the gloves, which no kit brings, "Plain dark"; the gloves are in it on the hands before the eyes in first
person as on the figure; the choice stays over any kit, goes with the settings and to the riders
beside, who see it -- in UBT's kit the others see a helmet in the member's own list colour until one is chosen (`tests/e2e/test_virtual_ride_colours.py`). A team's name on the back sits above a race's number. A bot's kit carries on
its back the team the member's profile names, as written (the maintainer, 2026-11-30), the others beside drawing it
too: in the site's text face, as large as it fits across the back down to the smallest size still read from behind,
and past that without its last words, or a single word's last letters, with no mark on the kit; a team's kit has its
own name alone. A member wearing a bot's kit whose profile names no team, or one too long to go on whole, is told under
the kit to write it -- a shorter one, Alatau Racing Team's ART -- in their profile on the site; the link opens it in
another tab, and the name goes on as they come back; a guest is told nothing
(`tests/test_virtual_ride_team_name.py`). The wheel is a tyre from
the list -- 700C from 23 to 40 mm, and 2.1 and 2.25 inches on 29, 27.5, 26, 24 and 20 inch rims -- or the rider's own: a
700C tyre's width, a tyre in inches (its rim and width), or the circumference itself (the maintainer, 2026-11-29). The
circumference, said under the menu, is Garmin's chart where it has the tyre (the Edge 830 manual's "Wheel Size and
Circumference"); between two of its rows, the line between them; past its last row, that row plus 2 pi a millimetre of
the tyre's height; on a rim it has no row for, pi times the rim's bead seat diameter plus twice the tyre's height. A
setting kept before, its circumference alone, opens on the tyre of the list it names, else as a circumference of the
rider's own; choosing a bike type changes neither the wheel nor the bike's weight -- it set both to its own, and a
rider's own were lost (the maintainer, 2026-12-15; `tests/e2e/test_virtual_ride_wheels.py`); its menu, opened, tells
the other types' usual weights, closed, the chosen one's name alone, which is all it has room for. A figure's pedals turn at its cadence; one riding with power and
no cadence -- a trainer or a power meter without it, a speed sensor alone, another member's who sends none -- turns
them at an even 85 rpm, drawn only: no cadence is recorded, shown or sent for it (`tests/e2e/test_virtual_ride.py`).
Each figure, bike and all, is drawn at its rider's height -- the model is a rider of 178 cm -- the member's own in the
menu's preview and on the road, as the settings they type or their account brings say, and another member beside them at that member's own height, which their page sends
with where they are, never at the height of the page drawing them (`tests/e2e/test_virtual_ride_female.py`).
A ride has four views (the maintainer, 2026-12-03 and 2026-12-14): first person, swaying as a rider's head does at the
pedals; first person held steady -- no bob, no lean to either side, no roll, the bars still but for the bike's lean; a near camera behind and
the far one; the HUD's button and V go round them in that order, and the setup page names its four; the one chosen last, in a ride or on
the setup page, is kept, and the next ride starts in it (the maintainer, 2026-12-04). The near camera is half as far
from the rider's middle (1.1 m up) as the far one -- 3.25 m back and 1.7 m up against 6.5 m and 2.3 m -- and
looks as far ahead. The camera is at the rider's own height too: the figure's eyes in first person, looking as far down the road; from
behind, at distances scaled as the figure is, so a child is framed as a grown-up is
(`tests/e2e/test_virtual_ride.py`). A press of the button flies the camera from where it is to the new view's place over
0.6 s, eased, the pose it left riding on with the rider so the world flows past as before; a camera behind trails its
place as one following the rider would, 1.25 m at 27 km/h (the speed in m/s over 6), and a new view starts so trailed -- put at its place
untrailed, it fell back after the cut, read as a jerk toward the rider and away (the maintainer, 2026-12-06). Within a
metre of the figure's eyes, scaled as the figure is, in first person and on the way into or out of it, the bars show in place of the figure; a
ride's start and the setup page put the camera at once (`tests/e2e/test_virtual_ride_views.py`).
A rider leans into a bend (issue #783; the maintainer, 2026-12-30), whoever they are, a bot and a ghost too: as the speed
squared times the bend's curve stands to their weight, worked out as they ride, no further than 27 degrees -- at 28 a road
bike's pedal, at its lowest, is on the road --, begun a little before the bend and over a little after it, so that it
comes and goes evenly; nobody is slowed down by it. In first person the world leans instead, by half the bike's
angle (the maintainer, 2026-12-31), the bars before the eyes by the other half, and the eyes go over to the bend's inside
with the rider's head; held steady, the camera does not lean at all, neither its world nor its place upright over the
wheels, and the bars alone do, as far as the bike (the maintainer, 2027-01-01). Another member's speed, told anew with each
answer of the site, is evened out for it (`tests/e2e/test_virtual_ride_lean.py`, `desktop/test/bikes.test.js`).
Where the route passes a place twice on one road, out and back, its rider may turn round there (issue #816): by the HUD's
button, or U. A press lights the button; the rider brakes to 10 km/h, goes round over the width of the road, leaning into
it, the camera coming round with them, and rides on along the road's other way. Where the two ways are apart -- a road's
two carriageways, the loop at the route's end, a wall between the lanes -- the button stays lit and the turn waits for the
first place that allows it; another press before the turn takes it back. The maps name no such places: two ways within 2 m
of each other, at one height and facing each other, are one road (`js/turn-round.js`). So a route round a loop has no
button, and no race has one, whose course is ridden as it is laid; a ride together has it. The metres ridden run on; the
map, the bar of the lap, its number and the sights go by where the rider is. A lap turned on gives no time on the route
and no try at a Strava segment under way, the next whole one does, and `route_times_from_tracks` counts no lap whose
track does not come round to its start. On the other members' pages the rider is put on the road's other side at once
(`tests/e2e/test_virtual_ride_turn_round.py`, `tests/test_route_times_from_tracks.py`).
Snapshots (the maintainer, 2026-12-16): the HUD's camera button and P take one at once, the ride going on, in every kind
of ride -- the screen as it is, the scene and everything over it in the ride: the profile, the map, the plates, the
Strava plate, the plan; no date stamp and no settings. A flash says one was taken, after it, and the button counts them,
thirty at most a ride. The ride's results show them, each with "Save as" and all of them with "Save all": the desktop
app asks for a folder in the system's window, Chrome and Edge let the member choose one, Safari and Firefox save them
one by one into the downloads. A file is named as the ride's own file is, with its number. Leaving a ride from the pause
without saving it, with snapshots unsaved, asks a second press, as leaving a race does. Strava takes no pictures from
apps but its partners': where the results say the ride goes to Strava, they say to add them there by hand. The desktop
app photographs its own window; a browser lets no page do that, so the web page draws itself into a picture with
html2canvas-pro (`vendor/`), loaded with a visit's first snapshot. They took the place of the photo mode, its camera
round the rider, its looks and its sliders (`tests/e2e/test_virtual_ride_shots.py`).
Where a mouse is (`(hover: hover) and (pointer: fine)`), and so a keyboard, each of the ride's controls has its key
written small in its corner, as the desktop app writes it (the maintainer, 2026-12-19; `js/keys.js`): V the view, U the turn
round, P a snapshot, Space -- its word in the page's language -- the pause, E on the power plate's padlock, - and + its steps, [
and ] the gears, W/S by the demo's power, the arrows left and right -- written as arrows -- a workout's steps back and
on (the maintainer, 2026-12-22: the arrows, not the angle brackets); `aria-keyshortcuts` tells a screen reader. A phone's or a tablet's finger has
no keys to press: there none is written (`tests/e2e/test_virtual_ride.py`).
A member whose profile says a woman rides as one: her section is "Gonshchitsa" in Russian (Kazakh and English
have one word for both), and her figure -- in the menu's preview and on the road, and on the other members' pages as she
rides beside them -- is a woman's, narrower in the shoulders, wider in the hips, slimmer in the arms and legs, with a
bust and a long ponytail; the women among the bots ride the same figure, and a race's results call a woman so
(`js/riders.js`, `tests/test_virtual_ride_female.py`, `tests/e2e/test_virtual_ride_female.py`). A ride together has no finish (the maintainer, 2026-12-05: "just ride as long as you like"), a finish its host gave
it included: its riders lap it as long as they like, each lap said as in a free ride and nothing ending it, and each
ends it from the pause menu ("Finish and save"), saved then with its whole distance. A race -- alone with bots,
gathered, or a race with protocols at its category's laps -- is over at its line, its result taken there (a protocol's
time is the line's), and its rider rides on to cool down (the maintainer, 2026-12-05: the results came at once on a
big card and went to Strava, the cool-down written nowhere): "Race finished!" and the result said large over the road,
then "Don't forget to cool down", "Race over - cool-down" staying on the screen; the pause saves the ride, its
cool-down in it -- the files Strava and intervals.icu get run as far as its track, the ride's own time and distance
staying the race's result -- and shows the results, where a race its event holds links its page for the results of
past races and the rest of it. Past the line the screen goes on (issue #810: it stood still, as if the ride were over):
the kilometres are the ride's own, the bar under them and the strip of the route a lap's, for the rider watched too. What
is ridden on there counts wherever a ride does -- the results' tile and the ride's row name its kilometres; the week, the
totals, the statistics, the power peaks, the top speed and pulse, a kids' map's stars (all on the results' card too) and
the services' files take it in -- but in the race's result: its time,
distance, climb, averages, place and timing marks (the maintainer, 2026-12-31; `trainer/cooldown.py` reads it off the
track, `js/ride.js` `coolDownOf` the same; `tests/test_virtual_ride_cooldown.py`). A group race the same: past the line nothing more is timed -- no turn, checkpoint or
line goes to its protocol (`tests/e2e/test_virtual_race.py`) --, and its results list a rider cooling down at their
time at the line until they save, and keep the members who saved theirs and left
(`tests/e2e/test_virtual_ride_cooldown.py`). A lap's
number is read before a sight by the line, which waits for it. The riders are drawn apart, the physics left as it was
-- every rider keeps their own lane and metres for the draft, the gaps, the times and the track (`js/pack.js`): on their
own half of the road (a one-way road's whole width), clear of its edge and middle, a shoulder (0.7 m) apart and a bike
and a hand (1.9 m) behind one another, a start's riders stand on a grid in rows, the first to come (the order they
joined) in front; one coming up on a slower rider is drawn moving out to pass on the left some 3 m before their wheel --
or 2 s before it, where that is farther, and sooner the more riders abreast there are to go round -- and back in once
clear, steering over along a curve, leaning into it and then
out of it (issue #783: they slid over bolt upright), never across another who rides beside them -- they wait behind,
drawn a little back from their own metres -- and forward past the one ahead only once they are over. With somebody ahead
on every lane they take the one whose rider they come up on last. Where no lane comes free, or not in time, they are let
through as their own metres come past the other's: those alone count. A lone rider keeps their own lane. Among a crowd the 120 nearest within 220 m are drawn and the eight
nearest named -- near where they stand, not along the route, so on a road ridden there and back a rider on the way
back meets the bots and members still on their way out (the maintainer, 2026-11-30); a thousand riders stand within a few hundred metres behind the line (`tests/e2e/test_virtual_ride_pack.py`).
The lobby lists a ride's members in the order they joined. Free rides can be finished from the pause menu, and lap the route as long as their riders like; a workout whose plan is done rides on as a free ride, the
trainer let go of its power, and nothing is saved or sent until the rider ends it there, the time after the plan in
it too. A workout counts no seconds down: it waits on the line, saying "start pedalling and the workout begins", and
starts with the first power, cadence or turn of the wheel its sensors report; a race, a free ride and a ride together
keep their countdown (`tests/e2e/test_virtual_ride.py`). During a ride the HUD shows, in one row on top, the speed,
the distance, the metres climbed and the time over a bar of the route (or the plan, or the lap) done; under it the
readings' plates -- the power, large, the cadence and, while a strap is connected, the heart rate (the zone's colour on
its heart, the figure white; a dash while the strap is silent or off the chest, the plate as wide and tall as it
was) -- and the ride's average power; in a cadence plan, from the wait on the line on, the step's target over the
plates (under them on a phone held upright), the cadence coloured by
how far it is from it, the step's average cadence and the list of steps on the left (none on a phone, nor from 641 to 723 px wide, where the
plates' column finds no room beside it); on the right the grade over the
minimap -- the ride's start and finish marked on it by a stick across the road each, green and white, one stick in
both colours where they are one line, with no word by them -- and under it the street ridden, named from OpenStreetMap in the page's language (a racetrack or a road
between two villages that no street runs along by the route's own name; nothing where the map names none) and,
when there are other riders, those nearby with the figures the rider chose in Appearance, "What the Nearby table shows"
(specs/714-board-fields: up to four of thirteen -- power, W/kg, time and distance gaps, height difference, speed,
vertical speed, cadence, heart rate, ridden, to the finish, place, bib --, each averaged figure now or over 3, 10 or 30
s; a rider who never chose sees the power now and the time gap), in columns under their units, the rider's own row
leaving the gaps empty, a dash where a rider has none of a figure, the narrow layout's first three; the gaps -- and the
seconds over each rider on the road (`js/tags.js`) -- a race's all along, its laps counted, and the rows in its order,
any other ride's -- one's own, a workout, a ride or a workout together -- the nearer way round the loop, the rows those
ahead on the road above (the maintainer, 2026-12-23: a rider 100 m ahead read +1692 s; `roadGap`); another member's
heart rate only to riders of the same event (`trainer.live.figures_for`) -- on a desktop (1200 px wide and 720 high, and up) in a table 360 px wide with two figures and 70 px wider with each more, up to 500 px -- never as far as the plates in the middle --, its rows' words 20 px with two figures and 2 px smaller with each more (3 px under 1280 px, where it shows the first three), the first figure bold, read
at a glance from the saddle (the maintainer, 2026-12-05), lying over none of the HUD's other panels -- a line said
over the road wraps beside it --, its heading 15 px
(`tests/e2e/test_virtual_ride_board.py`); a rider the site lets the member watch (`watchable` of `/presence`: an
event's author its ride's riders, a ride's host theirs, an admin anyone) is a button in the table, marked by an eye
said in words over it: pressed, the site is asked at once for that rider's HUD and, once it answers (3 s at most), the
camera rides with the rider the press began on, in the view chosen, and the HUD is
theirs -- their speed, power, cadence, distance, time and climbing, their pulse and its zone where the site gives the
pulse, their gear, their lock shut with the power it holds, the average under the power, a workout's target and list of
steps, the grade, the wind and the street where they are, what their page does not send a dash --, the table centred on
them; the watcher's own controls (the demo's power, the gears, the lock and its steps, a workout's steps, the device
search, the headlight, a kids' map's own stars) put away and their keys idle, V, P and Space working, the own lap and
sights not said, the own workout's cues said --, and under the figures a line "You are watching: Name" holds "Back to
me", the watcher's own row a way back too;
the watched rider's state not come for 6 s, or them grey or gone, the camera comes back saying "Name: no connection",
and silently once the site no longer names them watchable or the member's own race is over at its line, its result
then said in their own view; a time trial's ghost watched is drawn whole
(specs/715-watching-riders, `tests/e2e/test_virtual_ride_watch.py`); hints read as a large line over
the road -- on a phone held upright over the map card, as tall as the card is when the line is said and kept there while read, a street's name that may yet come under the map counted in, a line said during the countdown kept under its digits; held sideways left of the column at the bottom right (the demo's power, the gears), beside a segment's window between the two (under 760 px wide, with no room between them, right of the window over that column), a workout's list of steps ending above four lines of it (the maintainer, 2026-12-08). Beside the table of riders nearby it keeps clear of the room the page measures the table takes -- the figures and a workout's target, the windows, a workout's list and the map card coming first, the table last -- and narrower than 960 px and 600 to 719 px tall, in a race or a ride, goes above a segment's window while the table shows (specs/714-board-fields FR-714-012). The smallest screens leave the line no room clear of the figures, as measured: a workout at 568 by 320 held sideways, a segment's window at 360 by 740 held upright, and a phone held upright 500 px tall or less. A phone held upright gets one column, a tablet keeps the blocks apart, and nothing animates for a reader
who asked for less motion (issue #434). Record labels keep the date and demo marker distinct. Tests:
`tests/test_virtual_ride.py`, `tests/test_virtual_ride_api.py`, `tests/test_static_storage.py`,
`tests/e2e/test_virtual_ride.py`.

**Maps.** A map is a city or a region, in a folder of its own: `maps/<id>/map.js`, one `addMap({...})` with the
map's data, in JSON, and nothing else (`js/maps.js`) -- its id, the folder's name; its name; its origin, a point
among its routes the scene is laid out from in metres east and south, so a map anywhere keeps its
distances and a rider's track its coordinates; its mountains, when it has a range rising to the south
(how far south of the origin its foot lies at the nearest; a map without them gets none) -- a route far from
its map's others, as a region's lie tens of kilometres apart, carries its own origin and mountains; its routes,
each a key, a name and a description, the points (latitude, longitude, height in metres), whether it
is a loop, the road's width and lanes (one lane, a racetrack's, has no centre line), the scenery drawn along it
(`city`, `gorge`, `steppe`, or `racetrack`: the steppe with no tree along its edges), its own buildings and
trees when it has them (footprints with a height; rows and woods instead of trees scattered at random -- in a
gorge only when its woods carry their leaves,
spruces, broadleaved or mixed, the others spruces in the spruce belt, no poplar over 1600 m -- all as OpenStreetMap maps them, none in a
river or a lake, those within 150 m of the route planted first, up to 60 % of them; and the Cosmostation's spruce
forest from where its steep climb begins past the small descent, 19.75 km on, up to the Alpen Rose, as the maintainer
knows it), its traffic
lights (always green for its riders), a mountain road's guardrails from one place to another (black and white, where
the land falls 5 m within 20 m of the road, none across a road meeting it, or where a film shows them, told by
stretches) with chevrons at its hairpins, red and white as on every route, whatever a film shows (the maintainer,
2026-12-28), signs 1.34.1 and 1.34.2 as GOST R
52289-2019 places them (5.2.36, 5.1.5, 5.1.7; the maintainer, 2026-12-03): for the riders coming each way, on the
half of the curve's outside their lane runs on into, at least four, at most 20 m apart, 1.5 to 2.0 m up, their
nearest edge 0.5 to 2.5 m off the road, their fronts to those riders and their arrows the way they turn -- two on one
post, each turned to its riders, stood as a cross (`tests/e2e/test_virtual_ride_surroundings.py`) --, and the way
and the finish
an event on it is written round (`event`); and the
sights along them, each the object it is built from, a name, a place and the room it takes -- a route
passes its own map's sights only. Every name is in ru, kk and en. The page lists each map's file, a
line each, in the order the menu shows the cities, so a new map is its folder and that line; every
map has routes -- a city with none is not in the menu (the maintainer, 2026-12-14: Astana and Shymkent stood there as
"coming soon" with nothing to ride, and left it until they have routes). A map's button lists its routes, in the order the map has them -- in Almaty the climbs, the Granfondo's laps and the
Industrial Zone before the rest, in its region Sokol first (the maintainer, 2026-12-28) -- and picks the first of them;
a first visit, or a remembered route no map has any more, starts on the route its map marks `first`, the Central loop. A
route's key is its own across every map and stays as it is: the members' saved rides and group races
keep it. The objects the sights are built from are shared by every map, a file each in `objects/`,
named after the object it adds (`addObject('<type>', build)`, `js/landmarks.js`), and listed by the
page too; a new kind of sight is its object's file and that line. A sight on a road ridden there and back, told on each pass, is built once, as its first pass turns it -- a checkpoint's arm on that way's side (the maintainer, 2026-12-08: the Royal Tulip stood twice, a checkpoint had a booth on each side). A place's sign by the road is read on every pass, never in a mirror: its words are on both its faces, or it stands along the road, its face to it, as the kumis board on the way up to Ushkonyr (the maintainer, 2026-12-26; `tests/e2e/test_virtual_ride_sights.py`); the ride's own, a U-turn's, is for those coming to it. A building sight stands as one block or as its
OpenStreetMap parts, each its own height and colours (the Almaty Museum of Arts by Granfondo 2026's start). Every route's road stands on banks
(the maintainer, 2026-12-01: on every route a rider looked under the road, its land laid 1.2 m under it): where the land
beside it lies under it, a shelf runs from the road's edge as wide as its shoulder or pavement may be, 10 cm under the
shoulder's or pavement's height, under the one drawn on it -- this way's, or the first way's on a road ridden again: 2 cm under, it
crossed them where the road tilts across and lay in them, white sheets over the snow line (the maintainer, 2026-12-19;
`tests/e2e/test_virtual_ride_surroundings.py`) -- and itself the shoulder where none is drawn -- a road meeting it or running beside it lies over it, the street beside the
Central loop too --, then a slope down to the land -- or, toward another stretch of a serpentine, down to that one's bank,
ending clear of its road and shoulder and steeper where it must, never ending in the air --, coloured as the land beside the road, a gorge's as its slopes, earthier at the
road's edge; none on a bridge, by a road passing under the route or on a sight that is the land up to the road; the
road going on past a turn has the route's own shoulders, no wider than half the strip to another road going on and cut
back to the route's road's edge, and its banks from their edge, or the asphalt's where none is drawn, and a turning circle a bank under its edge (the
Cosmostation's top), and its pavement a kerb where the route's has one, on from the end of the route's own; a street
comes up onto it as onto the route's own road, no pavement or bank over its mouth; at a road's mouth, where a road meets
the route, no shelf and no shoulder: the bank starts at the
road's edge, under the road meeting it -- the shelf hid the first metres of every such road, gaps in Medeu's shoulders
(the maintainer, 2026-12-04); a road round the route keeps the slope across it, raised only where a fold of the land rises
over it; nothing beside the road lies on it -- a shoulder, a bank, a median, or a road meeting it, which lies under it by
its whole band at the route's height between its samples -- nor on a road going on past a turn, and the route's shoulder
is no wider than half the land to any stretch's road or road going on straight out from its edge, round a tight turn's
inside too, nor any bank over a road going on past a turn
(the maintainer, 2026-12-21: Granfondo's frontage road and far U-turn, Medeu's grey wedge;
`tests/e2e/test_virtual_ride_surroundings.py`); the land under a road going on past a turn lies under it as under the route's road, cut into a hill and filled
under it -- up Medeu's serpentine the hillside ran over it (the maintainer, 2026-12-04); the road going on is at the
route's own height round the turn, the rider on its asphalt, then goes to the land no steeper than 12%; it keeps its
OpenStreetMap way where the turn lies on it, and where it does not it begins on the route's middle and runs straight
along it under the whole turn before it joins its way, which at Kyrbaltabay's start runs 2.8 m off the route's line;
a street's own pieces along it are not drawn; a turn on the road beside a lane keeps its own rider's line; a few points
inside a turn that a road on past it still leaves uncovered keep the route's own road there and over the stretch
either side of them, so its rider rides on asphalt; a road
ridden out and back keeps its shoulders (`tests/e2e/test_virtual_ride_surroundings.py`); a tree planted where a bank lies
over the land stands on the bank, as trees grow on a fill -- on the land under it, it was buried in it, up to 26 m on
the Cosmostation's serpentines (the maintainer, 2026-12-03; `tests/e2e/test_virtual_ride.py`) --, one by the road's rock
on the rock's top, and none inside it (`tests/e2e/test_virtual_ride_surroundings.py`). A rider stands on the road as
drawn, 6 cm over the route's heights and a centimetre more over each stretch under it: on the route's line their tyres
sank 7.6 cm into the asphalt; a turning circle lies a centimetre over the road round it. A gorge's land is grass, stone from 2600 to 2800 m and snow from 3000 m, white from
3200 m. A route may say where its own snow begins and where it lies whole (`land.snow`): whole on a gentle slope there,
down the gullies first on a steep one, its ribs bare, lower on the sides that look north; the app draws the far
mountains so too (the maintainer's films of the Big Almaty Lake, 2026-12-26; `tests/e2e/test_virtual_ride_land.py`,
`desktop/test/soil.test.js`). By the road itself it may begin higher, in patches over the road's own ground, and lie
whole only at its whole height: on the way to the Cosmostation from 3000 m, up the slopes round it from 2750 m.
**The kids' map.** (the maintainer, 2026-12-06) Fairyland, a tab of its own after the region's, carries six routes for
children -- Dragon Volcano, Flowers and Kitties and Thumbelina, as they were asked for, and two of the site's own,
(Around the World in twelve lands, the Candy Kingdom in nine, a new one every 1 to 1.4 km)
Around the World and Candy Kingdom --, and the Sea of Monsters, told of below; the five are each an imaginary loop of 10 to 15 km laid in the empty steppe of Betpak-Dala,
where OpenStreetMap has no road, track or place, so a ride's track lands there on Strava, each in a shape of its own on
the mini-map -- a volcano, a cat's head, a lily pad, two hemispheres, a heart; its heights are SRTM's at its origin with
gentle hills of its own, and its loops and signs are laid by `scripts/virtual_ride/fairyland.py`. Round it the land
rises into hills, ridges and hollows of its own (`hills`), the road running along their slopes in places and its
heights unchanged, each hilly biome's somewhere along a slope; a flat biome's land -- a savanna, the steppe of home, a
river's -- stays flat 180 m to each side of its road, a pond's round its shore, and the slopes are drawn a shade darker the steeper they are; Dragon Volcano's land rises into
mountains, its road a small path along their slopes, stony and snowy up high (`look.peaks`). A route
there is a run of biomes (`biomes`, `js/maps.js`): each from `m` metres on, with a name, its ground's colours, the plants
that grow in it -- how many to 100 m of road, how near and how far off it, how much bigger than their usual size --, the
animals that may live there -- how many, the chance each is there, the ways it may move --, little signs by the road, a
river -- one may cross the road -- and ponds -- a biome's own, its water lilies (or a lemonade pond's ice and lemon
slices) anew each day, no sight of their own --, humpbacked bridges, the road arched over a puddle or a river: seen
and ridden over, but left out of the grade a trainer is given and of the ride's climb --, and tea geysers; Dragon Volcano's lands hold knights' tents and banners, ruined towers, smoking vents, a dragon's
bones in the fire fields and by its lair, and boulders up the Stony Valley's slopes; every route starts and finishes under an old abandoned portal of mossy stone, its words carved in
runes on its lintel, faintly glowing; every route has
clouds over its land, as fits it -- the Candy Kingdom's of cotton candy, low ones too, clear of the land under them, grey ones over Dragon Volcano's
mountains --, and none overhead along a biome of a clear sky (a desert), seen far off over the next lands. Its road, heights and biomes never change; where each plant grows, which animals are there today and which way
each moves are drawn anew every day at midnight UTC, from the route's id and the day, and they move by the real time of
that day: one world that day for every rider anywhere, alone or together, one dragon in one place on every screen -- a
ride keeps the day it started in, a ride together the day of its start (the maintainer, 2026-12-07; `js/fairy.js`) --,
and a route of any other map is built as before whatever the seed. In Dragon Volcano's lair a dozen eggs lie among its
plant eggs, looking as they do, and every 4 s of the day's time, somewhere on the map, one hatches: it
rocks, its cap flies off, its baby looks round, hops out towards the road and burrows, the shell going down with it,
and as it hides an egg rises out of the ground where none lies -- three in their turns at a time, some five met a lap
on average and one at the least (one every 12 s was one or two a lap, hardly ever seen: the maintainer, 2026-12-13;
`tests/e2e/test_virtual_ride_fairyland.py`). Each biome's sign
(`signpost`) names it and is a point a ride may start, finish or be timed at; the biome's name shows under the
mini-map. Animals stand, sleep, walk, hop, circle, swim (on a pond), fly (a volcano's dragons round its crater, a giant leader over them breathing fire now and then) or
flutter -- a butterfly or a bee from flower to flower, over the tops of what grows there and near enough to them to be
seen, sitting a moment on each (the maintainer, issue #845: about one spot a metre up, Thumbelina's were hidden in its
grass) --, and keep off the road and its shoulder; on the site's own two routes they also heed the rider -- stop to watch
them, wave, run off or take off and come down short of the road, or cross the road ahead from where they stand --, and
go on from where they ended up. Every route there carries stars over the road, about one to 100 m, taken as the rider
rides through them -- counted by the ride's steps, a hidden page's too, none for a start further on -- and shown under
the map -- on a phone held sideways under the grade, the demo power panel lying over the card's foot -- and on the
ride's results, and rainbows at new places each day. A plant keeps its spread on the ground off the shoulder --
Thumbelina's giant grass and flowers may lean over the road high above it --; houses face the road, each at its door's ground on a plinth reaching the land behind it. Plants are drawn within their kind's distance of the camera, animals within theirs. Tests:
`tests/test_virtual_ride_maps.py`, `tests/e2e/test_virtual_ride_fairyland.py`.
**The Sea of Monsters.** (the maintainer, issue #814) The kids' sixth route, a loop of 13.4 km either way round on an
empty shore of Alakol, no village or road within 8 km, its heights and its sea's floor made up
(`scripts/virtual_ride/sea_of_monsters.py`). It goes one way over the water and back under it, through five lands: a
beach with palms, huts and boats, down which the road runs gently into the sea; a suspension bridge, its deck 14 to 42 m
over the water, over a rift 180 m deep; the waste of the land's eater, with the town it wrecked -- a fairy tale's, towers
and small houses --; rocks, down which a serpentine goes through four tunnels, their lamps lit day and night, a parapet of
stones where it has a drop beside it; and the sea's floor, 3.3 km in a tunnel of clear glass, a tube with the road in it
where that crosses the rift. Where the road hangs -- the bridge, the tube -- the land under it keeps its own height
(`hung`). Under the water the air is the sea's: its colour, closer fog, light from above, and the surface seen from
below; out of the tunnel the ride's own light is back at once (`fairy/sea.js`). In a tunnel, of glass or of rock, no arch
has room: the words of a start or a finish there hang on a board under its crown. Gulls fly round the bridge, dolphins,
flying fish and whales come up by it, puffins, goats and bats live in the rocks, and shoals, rays, sharks, jellyfish and
deep whales swim round the glass, never through it; on no day does one of them go through the giant, a rock, a tower or
another that stands still.
Two monsters live there, each 30 m high in the body (`fairy/monsters.js`; models of the site's own,
`scripts/virtual_ride/build_monsters.py`, finer in the desktop app). The sea's swims mostly under the water, leaps over
the bridge every 120 s and swims back beneath it. The land's crawls, digs itself in, tunnels under ground that heaves over
it, leaps out over the road every 70 s and crawls on; it never touches water. Both go by the site's time alone, so whoever
rides together sees one of each in one place. Alone, a leap comes 60 to 160 m ahead of the page's own rider; in a ride
together, in a race, as another's ride is watched, and while the rider stands or is elsewhere, at places drawn from the
time and the route. They never touch a rider, and the signs say they do not bite. By night the spots on their sides and
the slits of their gills glow, as things on the kids' maps do; that stays (the maintainer, 2027-01-02). Tests:
`desktop/test/monsters.test.js`, `tests/test_virtual_ride_maps.py`, `tests/e2e/test_virtual_ride_fairyland.py`,
`tests/e2e/test_virtual_ride_sounds.py`.
A ring that may be ridden either way round is offered both ways (the maintainer, 2026-12-27; `js/reverse.js`,
`tests/e2e/test_virtual_ride_both_ways.py`): a loop whose map says `both_ways` -- the kids' six, Polis and Sokol, every
road of them open both ways and every crossing passed the same going back -- has a choice of its direction over its start
and its finish, forward or reverse, the line under it saying whether that is clockwise. The way back has no data of its
own: the page works it out of the ring's -- its points from the last to the first, from the same start line; its streets,
marks, widths, shoulders, bridges, rails, plants, lamps and sounds, and a kids' map's lands with their ponds and rivers,
at the same places with left and right changed over, a land's sign where the rider comes into it. It is laid, ridden,
gathered and kept as any route: its key is the ring's with `-reverse` after it, its name the ring's with "(reverse)", its
description and its event's words those of `other_way` where the ring's own tell an order. Each way has its own records,
kilometre and last end, and riders going opposite ways, on two routes, do not see each other. One card stands for both in
the list, as the way last chosen on that ring, kept with the settings, or, after a ride together, the way that one went; the
records name the way back once it is ridden. In a ride together the direction is its host's, as its start and finish are,
said beside them and not to be changed there.
The site names its rides by the page's own words, and an event made from it has the ring's venue and picture.
A racetrack is drawn as the circuit is (the maintainer, 2026-12-27 and 2026-12-28, of Sokol, by a film of a race there, its
photos and the satellite; `js/racetrack.js`, `tests/e2e/test_virtual_ride_racetrack.py`): its line laid as a circuit is
built -- true straights, and between two of them arcs of one radius that pass evenly into each other --, its borders, the
pits' wall, the barriers and the painted bands parallel to it (the straights waved until 2026-12-28); its land levelled
round the road, the run-off flush with it; its asphalt even, with the marks of tyres where cars take its corners; on the land its
`grounds` -- the links' asphalt, the paddock's paving, the smooth run-offs past its kerbs, the pebbles inside its barriers,
asphalt painted green and blue --; kerbs in slabs of two colours at its corners and painted bands on its shoulders; rails
of three beams, tyres piled before them, a catch fence of wires leaning in, each where it stands and none across a link;
and its `track`: a covered stand and an open one, their rows of seats in sections of two colours, the pit building's
blocks, the arch over the start on a tower at either side of the road, marshals' posts, braking boards read by who comes to
the corner, floodlight masts, a long heap of earth. No race's banners and no sponsor's name are drawn.
The route block chooses where a ride starts along the route (`js/start-at.js`, `tests/e2e/test_virtual_ride_start_at.py`;
the maintainer, 2026-11-29): from its start, from a kilometre the member types, or where they finished last time on
that route, each route's end kept with the settings (and so with the account) as the ride finishes, goes back to the
menu or its page is closed -- a ride left on its start line before riding keeps the last ridden one's. The route chosen
is kept with the settings too, so a device opening on the account's settings opens on that route and, with "where you
finished", takes the ride on from there with nothing changed on it. Each route keeps its own kilometre, and the field
takes none past the route's limit: one typed further becomes the limit, and one kept from before starts there too, 100 m short of its line,
and the line under it says why there is no further; the one kilometre
every route once shared goes to the route chosen when the page first opens on it. A line under it says where the start
is. The start's arch is moved to where the ride starts, none left at the route's own start -- across the road at its
middle where the route turns round on it, as at Kyrbaltabay's U-turn, and over its own lane on a carriageway, as
at Medeu's rink, its posts pushed out past the other way's lane where the two touch or part (2026-12-04) --: the
one arch of both goes with it. A ride or race together starts every rider at its
host's start, the route block saying so while it is linked, its card naming the kilometre. A route's time is the
whole of it ridden once from its own start line, in a wind of up to 10 m/s, whatever the ride is (the maintainer,
2026-12-13: a route ridden in free rides alone read "not ridden yet"), and a ride's time on its route is the best of
the whole laps it rode (the maintainer, 2026-12-14: three laps begun at a sight 12 m past the line had no time, and a
ride's later laps counted for nothing): a race's own time when it is one lap from the line, else the fastest lap of a
free ride, a workout, a ride together or a race of several laps -- the page times each lap from the moment the
route's own line is passed (the ride's own start, when it starts there) to the moment the ride has covered the
route's length to where a race on it finishes (`world.onceFromM`, `world.onceLenM`, `me.stats.routeT`), and sends the
best with the ride (`route_time_s`). A ride begun further on rides to the route's line first, and that way is no lap's.
Every lap really ridden counts (the maintainer, 2026-12-14): a race ends at its laps' own line, its last lap timed
there, and the laps of its cool-down count as any other -- its time on its route is read when it is saved, the rest
of its result as it stood at the line, and may be longer than the race where the race rode no whole lap (a finish of
its own); a lap with a second of demo mode in it counts for nothing (`me.stats.routeDemo`).
No time on its route for a ride with no whole lap, one in a wind over 10 m/s, or one in demo mode.
One come late to a ride or a race together counts from its own start -- a race's
result still runs from its gun; one whose page came back
past the route's end, or that another browser began, has no time on it -- there is no moment the line was passed
at. A ride whose page says no time has one only as a whole race, its own
(`tests/test_virtual_ride_kinds.py`, `tests/e2e/test_virtual_ride_kinds.py`). The rides saved before the page
timed every lap get the best whole lap of their tracks -- only a lap the track shows ridden without a break, a race's
cool-down laps with the others, the last lap of a race saved at its line timed to the line its track ends a point
before, a first lap only from a track that begins at the ride's start; a track does not say which seconds were demo
mode's, so a lap the page refused for them is a lap to the recount --, a ride that has a
time keeping it unless such a lap was faster by more than two seconds, and a ride that names no laps getting them,
how many such laps its track holds when more than one -- a ride whose page counted its laps keeps that count, and one saved by an app from before laps were counted counts for one until the recount is run again -- (`manage.py route_times_from_tracks`, `tests/test_route_times_from_tracks.py`). A route's
attempts are the whole laps ridden on it, not the rides (the maintainer, 2026-12-14: two laps in one ride read as one
attempt): the page counts each lap it times (`me.stats.routeLaps`) and sends their number with the ride
(`route_laps`), and its own records add them up as the site does.
A route's points are the sights it passes (the maintainer, 2026-11-30; the maps' `points`, written by
`scripts/virtual_ride/route_points.py` where the road comes closest to each sight within 250 m, on a road ridden there
and back once each way, "there" and "back"; `tests/e2e/test_virtual_ride_points.py` finds them where the maps keep
them). Their names want more than a field's 170 px: on a page to 960 px -- nearly every phone, on its side
too, most tablets upright, the site's frame in a window under 1200 px -- their lists take a line of their own under their
labels, as wide as their card; on a wider page a list stands on one line with the choice of the start or of the finish
before it, the two rows lined up, whatever is chosen (issue #815), and in a window of 1200 px and more no name is cut. A
kilometre's field stands beside its choice from 821 px on, and under it on a narrower page, whose fields take a line each.
A sight marked `"point": false` is drawn and told of but is no point (the mobile phone mast by Kyrbaltabay's
line); one with `"routes"` is a sight of those routes alone, and one with `"way": "there"` a point of its first pass
alone: the Al-Farabi sprint, a route of its own until the maintainer took it off (2026-12-05), is two of Granfondo
2026's points on its way west, "the sprint start" and "the sprint finish" 3.87 km on, which its way back passes on the
avenue's other side -- each offered and told of once. A road ridden there and back has a point at its far turn
-- the way back beside the way there 500 m either side, not a mountain road's hairpin -- within 100 m: a sight there,
else a sign of the route's own, "U-turn" in the page's language (Kyrbaltabay -- Tuganbay, Granfondo on Al-Farabi, the
Cosmostation's top); a loop's turn at its own line is where its way back crosses the line, a race's finish there
(`lineBack`). The climb to Medeu passes the turn to Butakovka (OpenStreetMap's Aset Beyseuov street, the road its
look) and the mosaic panel of 1975 (OpenStreetMap node 10120531179, drawn from the maintainer's photo; its sizes a
guess); the way to the Cosmostation, the Ayusai visitor centre -- its own houses of dark timber under single-pitch roofs, its deck and the carved bears
by it, built from the maintainer's photographs (`objects/visitorcentre.js`; sizes read off the photographs) -- and
Kommunalnik by its bridges over the river and over the road -- places known by name, their look drawn already
(`objects/place.js`). A board by the road -- a hotel's or a river's name, a warning, a welcome, a canopy -- is drawn in
the page's language whatever language it has in life (the maintainer, 2026-12-31, issue #804), a logo as the place
writes it; the arch of Almaty's thousand years keeps its Kazakh wing for everyone (`tests/test_virtual_ride_maps.py`,
`tests/e2e/test_virtual_ride_sights.py`). A sight on the road itself is told as "Ahead", not on a side (Kommunalnik, the gates of the
Alma-Arasan eco-post and of the border guards' checkpoint), and so is a U-turn's sign ("told": "ahead"): the turn -- and a kids' route's sign of the land the road goes into. A ride starts at one of them too, and finishes at its line, at a kilometre or at a point -- one the
route has none of offers no point, and a select's line names the point in full. A race finishes there, at
its laps' last pass of it -- one at the start's own place, within 30 m either way, a whole lap under the one arch of
both -- under the finish's arch moved there, the start keeping an arch of its own; a kilometre past the lap is its
line, the line under it saying so; a free ride
rides on past its finish's arch, which only its rider sees; a workout has none, what was chosen standing shut in its
place -- its rows gone, the page slid as the mode changed and hid its top (the maintainer, 2027-01-02). Under the
mode "Race" (a race together is hosted from it) the mode's section (#786; the route's until 2027-01-02) ticks up to ten
of the route's points as checkpoints, in two columns on a computer, a line saying ten is the most where more are
offered (`tests/e2e/test_virtual_ride_setup_places.py`) -- a free ride, a ride together and a workout time nobody and offer none (the maintainer,
2026-11-30) --, kept for each route: those the ride
passes alone -- none at the start's or the finish's place, and none past its finish, where nobody is timed (the
maintainer, 2026-12-24) -- offered again as either changes; a race gathered for the calendar offers those past its
finish too: its event starts with categories of three laps, which pass them on every lap but their last -- one of a
single lap, as a repeated event may bring or the organizer may set, never passes them. A small arch stands over each,
"CHECKPOINT", where the rider is told their time from their start -- in a race started together, a race with bots
too, their place there, one more than the riders already past it -- and in an event's race the crossing goes to its
timing as a point after the route's turns. A ride or race together finishes every rider at its host's finish and a
race times them at its host's checkpoints, the mode's section listing them, and no other, while it is linked. The list
changes its length over the sections under it, and the route's lines theirs over the mode's: what a reader presses there
-- a mode's button, the way round -- keeps its place, and so, as the start's time or the calendar's box changes and as
a race is gathered, linked or gone, does the last of the two sections' headings on the screen or past it -- with that
of group rides in sight, the mode's own controls over the list move as a race comes or goes by itself (review) --; a
race's link opens on its card. A ride to a finish of its own sets no time on its route, and an event's words name the
host's finish and checkpoints in each language.
A route may come back onto road it rode -- out to a turn and back along one road, round a loop of a turn: that
road is drawn once, each way in its own lane, and a route that ends where it starts finishes on its start's line,
under one arch for both (moved with the start, below); turned round on its road at its start as at its far end -- from edge to edge, its
curvature easing in and out, the road going on past each turn as OpenStreetMap has it and drawn as the route's
own -- it is a loop ridden lap after lap, a race finishing on its way back past its line, before the turn at its
start, as the setup page says under the finish -- "under the start's arch on the way back, before the turn there"; of
several laps, that each takes both turns and the last ends so; begun further on, that it is a whole lap with both turns,
of several laps that the last one ends where the race started
(the maintainer, 2026-12-24) -- (Kyrbaltabay-Tuganbay, and the climb to Medeu at its start since 2026-12-03, the maintainer's word: up and back
as the Cosmostation; `scripts/virtual_ride/turn_on_road.py`, then `densify.py` for a route whose points lay hundreds of
metres apart, its samples 4 m apart again). Where its road ends, it turns round a circle
of asphalt instead, bearing right into it and round it to the left, no road going on past it (the Cosmostation's
top; `tests/test_virtual_ride_maps.py`). Where OpenStreetMap draws its road as two one-way carriageways, a route out
and back comes back down the other one, as traffic goes, and turns round where traffic does: the climb to Medeu
comes down its own carriageways below the mosaic, below the cable car and round the island at the rink, and turns
round where its carriageways come together at the island's tip by the serpentine's gate and the road goes on as one,
a lane each way: on that road, from edge to edge as at Kyrbaltabay, laid along the serpentine's bends, the two ways
meeting at the tip in its right lane, the serpentine going on past the turn (the maintainer, 2026-12-03 and
2026-12-04: a circle round the junction read as a pedestal;
`scripts/virtual_ride/carriageways.py`). Each carriageway is
one lane of the road, half its width: where the road parts, its two lanes go on, touching at its middle and keeping
to its edges, and part as the carriageways do, at one height side by side, with no barrier between them (the
maintainer, 2026-12-04: one lane each way, a neat fork; a `narrow` stretch of one lane). At its start Medeu turns round
on Dostyk Avenue, which goes on 1.5 km past the turn (`roads_ahead.py`). A dual carriageway the route turns back on goes on ahead past the turn,
each half drawn as the route's own road -- down a cutting between walls where it goes under the route, the land open
over it (Granfondo 2026's Al-Farabi; `scripts/virtual_ride/roads_ahead.py`); so does one a route turns off -- the
Eastern Bypass at Shirokaya Shchel's turn up to the mountains, Al-Farabi where the Central loop joins it and leaves it --,
into the distance, with its median, rails, trees and lamps, on a deck between parapets over a cutting it crosses (the
maintainer, 2026-12-26). A street two routes of a map ride is one street, its road, houses, trees, ground and sights the
same on both (the maintainer, 2026-12-26; `scripts/virtual_ride/same_places.py`, `tests/test_virtual_ride_same_places.py`,
`tests/e2e/test_virtual_ride_same_places.py`). A house right by the road is drawn unless it stands on the road or well
onto its shoulder, as wide as they are there (`tests/e2e/test_virtual_ride_roadside.py`); a stretch of the route on a narrower road
is drawn as wide as that road, marked for its lanes, its riders by its edge (Granfondo's frontage roads at its
near turn; `scripts/virtual_ride/narrow.py`), its edges easing from one width to the next, its lines without a kink there, and is
as wide when it is ridden again: a group keeps to its asphalt both ways (`tests/e2e/test_virtual_ride_surroundings.py`). The
road a route turns back on at its top goes on past the turn as the
route's own: Medeu's serpentine on to Shymbulak. Every route is a loop,
ridden round or out and back along its road (the maintainer, 2026-12-05): no route from one place to another is added,
and the page knows no other kind (`tests/test_virtual_ride_maps.py`). The maintainer's own roads (issue #741,
2026-12-25) are built to look as the place does: in the Almaty region the climb to Ushkonyr, its own road alone from past
the crossroads up to a dacha's checkpoint -- a gate, a guard's booth and a devil by it -- and back; in Almaty the ring
through Shirokaya Shchel, past the restaurant on its ridge -- a blank wall with its name at the bend, a glazed floor and a
balcony over it --, on to Al-Farabi as cars are led and not under its bridge, and the Small Ring round the city,
on one half of its dual roads, past the filling station where cyclists meet; on a map of its own, Cyprus, the
climb to Olympus and back, and the ring from Polis, closed along its own road. In Almaty too, the Industrial Zone's lap of the
city's races (the maintainer, 2026-12-27): up 2nd Line, down wide Momyshuly Street along a steppe hill, round among the
warehouses past the roundabout and back up Momyshuly, one road ridden both ways, as the maintainer's film of a race
there and the satellite show it, the newer of the two where they differ (`tests/test_virtual_ride_maps.py`). In Almaty
too, the big lap of the race Granfondo 2026 is ridden once, its small lap being the route of that name (the maintainer,
2026-12-27): Al-Farabi, down the Eastern Bypass, off it before its flyover, round under it and back up beside it, and
Al-Farabi to the far turn and back -- the streets its neighbours ride drawn as theirs are, the turn as the film of the
race and the satellite show it: the flyover coming up from the land on a bank between walls to a deck the riders pass
under (`tests/test_virtual_ride_maps.py`, `tests/e2e/test_virtual_ride_surroundings.py`). Such a route keeps its heavy
surroundings -- buildings, roads, woods, water, a relief of its own with the ground along its road every few tens of
metres -- in a file beside its map's, fetched as a ride on it starts; where the file does not come within 20 s the ride
goes on without them, and the next start asks again (`tests/e2e/test_virtual_ride_apart.py`). Its land takes the place's
own colours by stretches, under its woods and on its fields, bare rock where it is steep, and goes down under a sea with
surf along the shore (`tests/e2e/test_virtual_ride_land.py`). What runs along its road and grows there goes by stretches
too: how the road is marked -- its right edge line in from the kerb where it stands so, 1.8 m on the Small Ring's
flyover (the maintainer's photo, 2026-12-26), each edge line of its own colour or none -- and what colour its asphalt is,
how wide its shoulders are, rails, rock cut for the road and leaning back as it does there, walls and hedges closed at their ends, fences, posts,
a pipe beside the road or over it, a bend's chevrons -- along its outside, or a board that faces the riders of its one way,
its arrows to the road and its back grey, over the barrier --, a path, over a town's pavement where it lies on one, a lawn level
behind its kerb as far as it goes or to the first road, a lay-by level with the road, round which its shoulder, its plants
and the one rail on that side go out (issue #809; `test_a_lay_by_lies_level_with_its_road_and_nothing_comes_up_through_it`),
two rails that meet on one line (`test_rails_that_meet_come_to_one_line_and_a_lay_by_has_one_round_it`), and pines, black pines, elms, cypresses, olives, citrus, palms, vines,
bushes, boulders, and stones set half into the face of an earth bank or a scree, where no boulder lies
(`js/roadside.js`, `tests/e2e/test_virtual_ride_roadside.py`). A road's steel rails are black and white on every route, as
the traffic rules mark them (GOST R 51256-2018, 2.5: two metres of white to one of black, the white no grey on the side
away from the sun), whatever a film shows: paint worn, in glare or yellowed there is drawn as if it had never faded (the
maintainer, 2026-12-31), for black fades to yellow and white does not. Concrete blocks are as the film shows them: yellow
between black ends by the mudflow dam on the way to the Cosmostation, in four short rows more of that road and by the
footbridges over the Eastern Bypass, white between black ends, or whitewashed whole (the maintainer, 2027-01-01). Steel and concrete with no paint on them
stay bare, and the railing red and white in life, on Olympus, is so here, a metre of each
(`tests/test_virtual_ride_maps.py`). A rock face is part of the slope it is
cut from (the maintainer, 2026-12-26: Ushkonyr's first crags stood apart from their mountain, the river running into
them): where the slope behind comes up as high its top runs on to it, turned the colour its land has there, and its ends turn into it, by a
valley both ends go down under the ground, the road's level ground goes on under its foot, so that no slope comes out through it, and no
river or road runs under it; below the next stretch of the road it keeps a metre and a half off that
one's asphalt, no higher than it; nothing grows and no stone lies in its foot (`tests/e2e/test_virtual_ride_surroundings.py`). An unpaved road
beside any real route has its place's colour of bare ground, two ruts and no lines, one colour on every route that draws
it (`tests/test_virtual_ride_maps.py`); an old dusty asphalt has its own colour, its lines worn off
(`desktop/test/sideroads.test.js`); a route's trees may have the leaves of its season (`leaves`). The
way to the Cosmostation is drawn as the maintainer's films of a ride up to the Big Almaty Lake and down from it show it
in early October (2026-12-26): its lines, shoulders, barriers, rock, pipes, houses and trees by stretches, the lower
mudflow dam the road goes through by two openings, a lane to each, no rider in the wall between them, the new dam below
Ayusai -- the land's own shape, its stepped spillway open between two bands of boxes and two stairs with turquoise railings,
the viewing terrace level with the road over it, the house, the pylons and the river's intake behind (issue #802;
`test_the_new_dam_is_whole_with_its_spillway_stairs_and_terrace`) --, above Kommunalnik the river's far bank in two tiers of concrete,
a wall over a slab of plates, three sills across the river at its foot
(`test_the_rivers_far_bank_above_kommunalnik_stands_whole_in_concrete`), the two avalanche walls after it each whole and of one
height (`test_the_avalanche_walls_above_kommunalnik_are_whole_and_of_one_height`), the lake under its mountains, its two viewpoints
with their lay-bys -- after Kommunalnik's climb one of asphalt, over the lake one of gravel with the slab, the handrail and the
gazebos by the path down (issue #809; `test_the_viewpoint_over_the_lake_lies_level_with_its_road_and_clear_of_it`) --, the gorge's
houses of one storey under pitched roofs and its round yurts (`test_the_gorge_s_houses_are_low_and_its_yurts_round`), the small
things by its road -- the eco-post's canopy on timber columns, the nature park's checkpoint with an arm over each half of the road,
shelters for waste bins, gazebos, lattice pylons, the visitor centre's gravel car park and its crossing, a white stair on the slope
past the lake, the border guards' boom between two walls in camouflage, their stair and hut on its bank (issue #802;
`test_the_small_things_by_the_cosmostation_s_road_stand_on_their_land_with_no_tree_in_them`) --, its road where
the picture from above has it (`test_the_cosmostation_s_road_lies_where_the_picture_from_above_has_it`); from the
border guards' checkpoint to within half a kilometre of the station as their film of a ride down from it shows it
(2026-12-28) -- its barriers, stony banks and screes, poles, bushes, grass up to 3000 m --, in the same autumn, the top
white as the maintainer likes it; the last half kilometre, where no film goes, by the map and the relief. Its first six kilometres, Dulati
Street, are drawn as the maintainer's film of a ride down it shows them (2026-12-27): its lawns, paths and kerbs, elms, orchards,
rails, private houses under pitched roofs, bus stops; and so is the piece of Al-Farabi Avenue that film goes on by, on the
Granfondo and, across the median, on the Small Ring, the loop from the street under it among them. The two Cyprus
routes, of which there is no film, are drawn as street photos, the satellite and open building footprints show the place
(the maintainer, 2027-01-01, issue #812: "a great many villages and houses, farms and gardens, and yours has none"): the
plain by the sea with its villages of low plain houses, some of stone blocks, each floor's windows whole, greenhouses in bays
of film, an abandoned village by the walls left of it (`js/homes.js`,
`test_a_village_s_house_has_whole_windows_floor_by_floor_and_a_greenhouse_none`,
`test_a_ruin_has_walls_and_no_roof_a_stone_house_its_blocks_and_bows_no_film`), no house in a ruin or on a side road, nor its
porch (`test_no_village_house_of_cyprus_stands_in_a_ruin_or_on_a_side_road`, `test_a_house_s_porch_keeps_off_the_lane_before_it`),
orchards in rows, the farther the fewer and
larger their trees (`test_an_orchard_is_thinner_behind_its_first_rows_and_a_wood_stands_in_none`), nothing growing in the sea;
its wires on wooden poles by its street, however narrow (`test_a_village_s_wires_hang_on_their_poles_by_a_street_narrower_than_the_route`),
a village's lamps hung on them in the desktop app (`desktop/test/lamps.test.js`); a promenade's
kerb of black and white and its red posts, a hump's teeth and its yellow boards, each to its own riders
(`tests/e2e/test_virtual_ride_roadside.py`); its churches, springs and walls where they stand
(`test_what_a_rider_passes_on_cyprus_stands_where_its_photos_show_it`); and away from the road the land in the colour of what
covers it, a wood, scrub, an orchard, dry grass, in the app under crowns of its own where trees close over it
(`test_a_far_slope_has_the_colour_of_what_covers_it_and_the_verge_its_stretch_s`, `desktop/test/soil.test.js`). No car
stands or drives on a route (the maintainer, 2026-12-27). No street lamp shines outside a settlement (the maintainer, 2026-12-25: none
on Olympus, the Polis ring and in Shirokaya Shchel between the villages, none on Ushkonyr but at the checkpoint): its
`lit` stretches say where they do. A building is whole from every side (the maintainer, 2026-12-27: one looked up under the
roof of a mosque on the way up to the Cosmostation): a sight's domes stand within its walls
(`test_a_mosque_s_domes_stand_within_its_walls`, `test_a_great_mosque_is_whole_from_every_side`), and a house's pitched
roof lies over its own footprint, not over the rectangle round it, its walls -- a gable's, a notch's -- going up to it
(`test_a_pitched_roof_lies_over_its_house_s_walls_alone_and_they_go_up_to_it`).
A sight may be drawn and told nobody of, `quiet`: a billboard, a bridge by a greater
sight (`tests/e2e/test_virtual_ride_sights.py`, `tests/e2e/test_virtual_ride_cyprus_sights.py`). What moves over and
over in life moves on every route (the maintainer, 2026-12-26 and 2026-12-27), by the site's time, so that every rider sees
it in the same place: a cable car's cabins go round its two cables at the lift's own speed and turn inside its stations, a
Ferris wheel turns with its cabins upright, a power station's chimneys smoke with the wind
(`test_a_chimney_s_smoke_rises_and_goes_off_with_the_wind`), in the desktop app's own puffs on high, the Orites wind farm's 41
rotors turn over the road to Olympus, seen from its second kilometre to its nineteenth, fountains play by the city's
streets, flags wave, the wings over Ushkonyr's landing field circle and its windsock swings, a spring's water runs from its
pipe (`tests/e2e/test_virtual_ride_moving.py`); the Zeus chair lift, a ski lift out of its season, stands. A map's relief -- SRTM heights on a grid round its routes -- draws the land beyond the
scenery's own ground as it is: the real ranges, hills and valleys, lowered by the Earth's curve as a rider sees
them, and not drawn over that ground; within 400 m of that ground's edge the ground comes to
the relief's own surface, on the triangles the relief is drawn as, so they meet there within a metre. A map without one raises a range instead, which runs 150 km either
way from the origin, so it never ends in view. A range or relief farther
than 9.5 km from the route's origin rises to its foot from the plain and
shows through a quarter of the haze beyond 9.5 km; a nearer one keeps the scene's haze. Trees, houses, OpenStreetMap's
buildings (down to the lowest land along their walls) and sights stand on the ground as drawn -- flat between the terrain's vertices -- and reach into it at its lowest under them,
their tops where they were; a sight that spreads over the land, a cable car or ski jumps, stands on each of its
pylons, stations and legs; one that lies flat on it, a rink, has the ground under it and round it laid at its
level -- Medeu's ice, its oval, stands and floodlights, in a bowl of the valley's floor; a dam lies on the land
it crosses, Medeu's along its crest as OpenStreetMap draws it, only what the relief misses of it over the land, its stair climbing the
face towards the route. A river beside a road may be told to run under it (`below`, a route's `water`), falling as evenly as the road
climbs. A crossing is its stripes, its signs and, where it has lights, one for each way on its riders' right past their stop line
(`signals`, the edge `zebra`; issue #802, `test_each_way_s_traffic_light_stands_alone_before_its_own_crossing`). The scenery's own ground lies a little under the road beside it and rises, from 80 m off
it over the next 500 m, to the land SRTM has there -- a city's slopes and hills, Kok-Tobe and the Sunkar hill on
finer grids of their own (Kok-Tobe's top on one 30 m fine, its wheel on the summit SRTM has), each giving way to the map's grid over its outer three cells; a gorge's walls rise to it
from a few metres off its road, the Medeu gorge's on a grid a
thousandth of a degree fine over its whole scenery, and only a gorge on a map without a relief has its walls drawn.
Almaty's map and its region's have a sky of their own (`sky`, `js/clouds.js`; the maintainer, 2026-12-06): cumulus
with flat bases at the July air's condensation level, 2.40-3.16 km over the sea, more over the range than over the
plain and a few towering over it; altocumulus in patches of small cloudlets at 4.2-6 km; cirrus in thin streaks at
8-10.5 km -- of the kinds Almaty's climate table has most in summer, cumulonimbus, as common as cumulus, only as the
towers it grows from, and no grey sheets of an overcast or rainy day: a fair summer afternoon's sky, at the levels
WMO's Cloud Atlas gives them --,
drawn anew each day as a kids' map's world is (the maintainer, 2026-12-08: `js/fairy.js` `rideSeed`, the day by the
site's time, a ride together the day of its start) -- one sky that day on every page --, none within 800 m of its road,
a rider 3 m over it, or of a sight as built, nor within 100 m of the rider's line of sight down the road up to 2 km
ahead, which leaves the road's own zone across a serpentine's bend, and the Cosmostation road among their bases near
its top, ridden past (`tests/e2e/test_virtual_ride_clouds.py`).
Outside a tunnel's cutting the ground as drawn keeps 10 cm under the road and what lies beside it: where a plane of
it leaning on a wall would rise over them, its vertices go down as far. What a route carries from OpenStreetMap
stands round it: the
buildings with their heights and, where known, colours -- a warehouse's or a works' hall in plain metal sheets, with none of
a house's windows (`test_a_hall_stands_in_plain_sheets_with_none_of_a_house_s_windows`); the roads it meets and passes, on the ground -- never under
a fold of it between their points -- and rising onto its road where they meet it (not down a tunnel's ramp, nor to
the valley drawn on past a finish), under it where they cross; footbridges and road bridges over it, clear of its road on
piers beside it and every 30 m along a deck over land, the roads onto a road bridge climbing onto its deck up ramps
between retaining walls, however far from the route the bridge ends: none ends in the air; roads
under it down a cutting between walls, with a parapet over the asphalt where one runs along right by the road, a street sunk below a flyover as deep as its points say, those on the land
crossing it on decks and the flyover's shoulders whole over both (Zhansugurov by the Small Ring;
`test_a_street_sunk_under_a_flyover_lies_between_walls_as_deep_as_its_data_says`); a dual road's two halves going down one
cutting open to each other, a low block between them and piers under its roofs, not a wall
(`test_two_halves_go_down_one_cutting_with_piers_between_them_and_no_wall`); parapets along its own bridges -- past the
path one carries beside the road, none where its rails stand alone --, ending before the mouth of a road that comes in by one; its tunnels, the road
down a ramp between walls under a roof the crossing street runs over, closed at each portal by its face and the
street's parapet, the land at the ground line up to the walls and
none inside them; power lines on towers or poles, their wires sagging high over the road, and railways and rivers,
as far as a rider sees them -- in a gorge a river runs down its bed, never rising, the land cut to its fall under it,
beside the road no lower than the road's own bank goes, so that its water shows
(`test_a_gorge_s_river_beside_the_road_is_seen_over_its_land`), its edges never over the land beside it, a point every
2 m (no underside of its water to be seen: `test_no_river_s_edge_hangs_over_its_land`), and by the route's bridge,
where the land kept for the road would hide it, in a channel between walls as a city's
(`test_a_river_under_the_route_s_bridge_is_seen_beside_it`) on to where no bank stands over it, coming down to it
evenly (`test_a_gorge_s_river_comes_down_to_the_route_s_bridge_evenly`), in a pipe under it right up to
the road's shoulder on both sides; the penstock from the Big Almaty Lake straight from one anchor block to the next, level
or falling, on rings with feet, in a trench where the land is higher than it and in a concrete box under the road where the
two cross (issue #806; `test_the_pipe_from_the_lake_lies_in_no_land_and_no_road_and_hangs_nowhere`); a river
the map cuts in pieces runs as one
(`test_a_river_in_pieces_on_the_map_runs_as_one`), a river crosses the route's road under a bridge, nowhere on its
level (the maintainer, 2026-12-27; `test_a_river_crosses_a_route_s_road_under_a_bridge`), a mountain stream is as
narrow as its water is in life, 0.6 m unless a source tells it wider, its bank of pebbles in the desktop app as small
as it is (the maintainer, 2026-12-30, issue #807;
`test_a_stream_is_as_narrow_as_it_is_in_life_unless_a_source_tells_it_wider`), goes over its land's humps up to half a
metre, where one would hide the whole of it (`test_a_brook_is_not_cut_in_dashes_by_its_land`), and runs on the floor of
its bridge's opening, 2.5 m wide at the least
(`test_a_brook_under_a_bridge_runs_on_the_floor_of_an_opening_wider_than_itself`), and a river's
water that falls down a slope is drawn by its line, not as a flat sheet --; canals and ponds; trees in rows, woods,
parks and alone.
Every route carries them, the
ones made before the tools too (`scripts/virtual_ride/`, the `virtual-ride-routes` skill). Between a dual
carriageway's two halves lies their median, measured from each half's own edges -- a pavement each way where it is
wide, a concrete barrier down one under 4 m -- and one road ridden twice has one height, the barometer's lag up and down a slope evened out. A rider
with nobody by keeps along the edge of the carriageway on their own side, on every route (the maintainer, 2026-12-28:
they rode by the edge of Medeu's second lane): 1.5 m in from its asphalt's edge, or half a metre from the edge line of a
paved strip, straight on past a bus bay or a crossing's mouth, farther in where the road narrows and round a tight bend
to that side. Only where a route's points say so do they leave it -- a corner the source track took by its apex, over to
it and back along a curve (issue #783), a turn on the road --, and a bunch spreads from it towards the road's middle, the camera on it, always on the road
(`tests/e2e/test_virtual_ride_surroundings.py`). On a map whose
traffic keeps left (its `"drive": "left"`: Cyprus; the maintainer, 2026-12-26) all of it is the other way round: the
riders on the left half, out and back alike, a turn on the road bearing left into its circle and round it to the right. A sight
shows on a route within its own reach, else 14 km for one seen from afar, else 1.3 km, and a rider is told of it some 25
seconds of riding before its nearest point, 220 m at most -- 220 m at any speed, a climb's came up a minute or two after
its words (issue #805) --, "ahead on the left" or the right: the side it stands on as the road comes to it, on a hairpin
the side it is on past the bend (the Alpen Rose, on the left of the climb to the Cosmostation) -- on a road ridden there
and back, each way, the way back at the route's "back" point (the maintainer, 2026-12-03), one nearer the start than it
is told ahead on the way back alone (the Cosmostation's Flow Park), on a ring a lap on; one marked as on the mountains'
side ("told": "mountains") told so where the road runs across their way, as Granfondo's Flow Park --, 1.2 times as far
ahead as it stands off the road where that is more, so that it is in view, and before a tunnel's cutting that would hide
it; one the ride begins by, or a rider comes back to a race by, is told a lap on. A sight's words, 4.5 seconds of them,
wait until no other words are on the ride's screen -- a race's reminder to cool down waits so too, and goes before them
--, and are not said right before a race's finish or a lap's line, whose own words would take their place. A sight passed
meanwhile is told a lap on; none is told of over another rider's ride watched, to a hidden page, in a pause the ride
stands in or over the results. A
Ferris wheel's rim is as thick as a rider sees it from the route, thicker the further it stands off (Kok-Tobe's from
Granfondo); a building OpenStreetMap
outlines may be one, drawn to its outline and height with its name lit on its roof and, where it has one, a round
tower under a dome at its corner (the Royal Tulip hotel by Medeu's way). Tests:
`tests/test_virtual_ride_maps.py`, `tests/e2e/test_virtual_ride.py`, `tests/e2e/test_virtual_ride_surroundings.py`,
`tests/e2e/test_virtual_ride_points.py`. A lake drawn from its outline (`objects/lake.js`) is
flat at the lowest of the land round its shore, and the land meets it along the outline: within a cell and a half of
the land's grid it rises through the water's level by its distance from the outline (`sinkUnderPad`), where it lay
level under the water before and its 40 m cells cut the shore into squares (the maintainer, 2026-12-18).

## User Scenarios

### Story 1 -- Read in my language (P1)

1. **Given** a visitor opens the bare address, **Then** they are redirected to the language their
   browser asks for (Russian by default), and that redirect is never cached.
2. **Given** a reader presses a language button (RU, KK, EN), **Then** the same page opens in that
   language -- from a page in any language, whatever the reader chose before, as when a Russian link
   from a chat opens on an English phone -- and the choice holds across pages and when the bare
   address is opened again; a member's
   choice is written to their profile and outranks the cookie. Each button shows the language's code
   as its address writes it -- KK, not the country's KZ -- and names the language in that language,
   for a screen reader and as a pointer's hint (#388).
3. **Given** an address that names its language, **Then** it stays in that language.

### Story 2 -- The home page (P2)

1. **Given** the home page, **Then** it shows the owner's cards in their order, each a heading and a
   rich text per language (a language without its own words falls back as every data field does).
   Every skin draws them as tiles, as many to a row as fit and one to a row on a phone -- the site's
   own skins as cards in their colours, UBT Almaty and Dark UBT in their own style --, the first
   spanning the row when it has no heading or repeats the page's title.
2. **Given** the owner, **Then** they edit the site content -- the navbar title and the tab title per
   language -- in three language tabs, and below it add, change, move up or down and delete cards,
   each in a form of its own with three language tabs; a card with no heading and no text in any
   language is refused. Nobody else sees the edit button; on these pages a guest is sent to sign in
   and any other member gets a 403. The cards are the owner's through the API too
   (`/api/v1/home/cards/`, [API](api.md)).

### Story 2a -- The partners at the foot of every page (P3, the maintainer, 2026-12-10)

1. **Given** partners, **Then** the footer of every page, in every skin, begins with "Partners" and their
   logos in the owner's order, each opening the partner's own site in a new tab -- one with no link
   opens nothing --; a phone shows as many to
   a row as fit. The logos stand still: no carousel and no banner, which readers pass over and which move the
   page. Each is on a light plate, so that a dark logo shows on a dark skin.
2. **Given** no partners, **Then** no page shows anything of them: the footer is as it was.
3. **Given** the owner, **Then** below the cards on `/home/edit/` they add a partner -- a logo, a link (not required) and a
   name in at least one language --, change it, move it up or down and remove it, on every page at once. Nobody
   else may (`roles.MANAGE_PARTNERS`): a guest is sent to sign in, any other member gets a 403. The API does the
   same (`/api/v1/home/partners/`, [API](api.md)).

### Story 3 -- Setup hints (P2, issue #319)

1. **Given** a signed-out reader, **Then** every page except the account pages (sign-in, sign-up,
   the "continue with a service" steps), the pages that hand over to an app (2) and a missing page asks them to
   sign in and brings them back afterwards; it cannot be closed and is not quoted by search engines. On the virtual
   ride's page it speaks of the rides kept and of Training, elsewhere of the calendar (the maintainer, 2026-12-26).
2. **Given** a member, **Then** one hint at a time names the next thing to set up, in this order: an
   unconfirmed e-mail first (cannot be closed), then an entry an organizer refused (no setup but news, 4;
   [registrations](registrations.md)), then calendar preferences (only on the calendar,
   list and map), then intervals.icu where it is not connected (only in their own Training: the
   workouts planned there can be brought into the plan, and the rides there count in the progress and the records; the
   maintainer, 2026-12-26), then the data a race entry needs, then a second way to sign in, then Strava;
   nothing once everything is set; members get none on the account pages (profile, sign-in methods
   and the like), on the race entry form, which says itself what is missing, or on a page that hands
   them over to an app of the site (the tracker's sign-in and its link's page, the desktop app's "Allow") or sends them back
   to the tab with their virtual ride.
3. **Given** a member turns a hint off (after confirming), **Then** the next one appears; an unknown
   hint is not stored and a foreign return address is not followed.
4. **Given** a refused entry of theirs or of a person without an account they added, **Then** the line names the event,
   a link where its page opens to them, and the organizer's reason, and stands on every page with hints until its
   "Got it"; the newest refusal first (the maintainer, 2026-12-24; `tests/test_refused_entry.py`).

### Story 4 -- Share a page (P3, issues #327, #613)

1. **Given** a public page -- the calendar, list and map (with their filters), news, a news article,
   search, the legal pages, a public event's participant list -- **Then** a share button beside the
   heading hands over its address, by one rule for every button (the maintainer, 2026-12-07): on a
   touch screen -- a phone or a tablet, whose pointer the browser calls coarse -- to the system share
   sheet; on a computer it copies the address and says "Link copied" for a moment, even where its
   browser has a share sheet, and so does a touch screen whose browser has none. The word shows
   beside the icon on a narrow screen too.
2. **Given** an event page, **Then** a public event shares its address; an invite-only one shares its
   invitation link, and only with the people who may edit it; invitees, hidden events and events
   awaiting review get no button; personal pages have none.
3. **Given** an event page's button, **Then** it hands over one text for a chat, made by the site in
   the page's language (`calendar_app/share.py`), a line each, a line with nothing to say left out:
   the first day as the calendar's list of days heads it, and for an event over several days an en
   dash and the day it ends, as that list writes it (the start time is to follow the day with #614);
   the place -- the venue's and the city's own names, each where it has one (a hidden stand-in has
   none) and a venue called as its city named once, else the nearest place above with a name of its
   own; the title; the link of scenario 2. A touch screen's share sheet gets the text alone, its link
   inside, so the chat gets the message as the site wrote it; a computer copies it and says "Text
   copied" (`tests/test_share_text.py`, `tests/test_share_button.py`;
   `tests/e2e/test_share_button.py`, which first checks that the suite's phones report a coarse
   pointer and its computers do not).

### Story 5 -- Search (P3)

1. **Given** a query, **Then** it finds published pages in the reader's language, approved events,
   news, knowledge articles written in the reader's language, and locations; hidden and deleted ones
   are not found, nor a place awaiting review but by its proposer and its moderators (FR-LOC-003);
   a bad or out-of-range page number does not fail. Every word of the query is to be there, found by
   its beginning -- one of fewer than three letters, or a number, whole -- and "e" also finds "yo", the
   letter people type without its dots (`cycling_site/search_backend.py`; maintainer, 2026-12-24).
   Everything found opens: a place opens on the map, but one that awaits review and is not there yet.

### Edge Cases

- Times are shown in the reader's zone, and the server's "today" is theirs: the page's script keeps
  the browser's zone in a `tz` cookie and `ReaderTimezoneMiddleware` activates it. Until the
  browser has reported one (the first page, a crawler, a feed reader), or when the cookie is not a
  zone, the site's `TIME_ZONE` setting is used (issue #344).
- A missing page answers 404 with the site's template in every language, offering a link home that
  names a language; an address without a language is sent to one first. So does a page the reader may not
  open, with 403; signed out, they are asked to sign in and brought back to it.
- Django request errors and Gunicorn errors (including worker timeouts after application
  initialization, with `--preload` on the host) are mailed to the admins when not in debug.
  Warnings and expected HTTP 503 availability responses are logged without email; an actual
  exception attached to a 503 still notifies admins. This keeps storage retries from flooding
  the mailbox or occupying the web threads with SMTP. A service outside that does not answer, or answers
  with a failure or a page of its own -- Strava, intervals.icu -- is no failure of the site's: an operation of
  the API that reads from it or writes a workout there answers such a 503, and the log's line ends with why
  (`tests/test_service_refusals.py`); a ride sent there waits or is refused, and is tried again
  (`tests/test_services_sending.py`). SMTP operations have a five-second timeout by default
  (`EMAIL_TIMEOUT`), so reporting an error cannot wait indefinitely. An unavailable server or
  a proxy-generated 502 without an application/server log still needs external monitoring.
  Media is served in production and a missing file is a 404.
- Every page declares a canonical address, a title without stray whitespace, a translated fallback
  description and a social image with its size; an event page's title and description name the
  event, its date and place.

## Functional Requirements

- **FR-SHL-001**: Three languages (ru default, kk, en); the language buttons read RU, KK, EN (#388). The trainer's and
  the tracker's pages write Kazakh days and figures themselves: Chrome has none ("M12 24, Thu"). The trainer's Kazakh
  headings stand in the text's face, whole, its arches' words too: the headings' own has none of the Kazakh letters.
  A string a package ships no Kazakh for -- django-allauth's pages and mails, Django's password
  rules and form errors -- would fall back to Russian, the default language; its
  Kazakh is kept in `cycling_site/locale_third_party/`, with the Russian of a Django string its own
  Russian lacks (`tests/test_kazakh_account_pages.py`,
  `registrations/tests.py::FormLabelsInThePageLanguageTests`).
- **FR-SHL-002**: The privacy policy and the terms of use live at stable addresses, are public and
  translated, linked from every footer; the privacy policy states what Strava data is used, that a
  member's settings on the virtual ride page -- height, weight, maximum heart rate, bike -- are kept with
  their profile, what Training reads from a connected intervals.icu and keeps of it, what Training
  itself keeps and who sees it, what the others on the virtual road see of a rider and that the ride's
  host, its event's author and the admins may watch them untold (`specs/715-watching-riders`), that a
  tracker's positions and calls are kept until the account goes and who may see them on the event's map
  ([tracking](tracking.md)), that start lists give the year of birth, what a
  member allowed to manage one's registrations, photos and training sees and may do ([accounts](accounts.md)),
  how a guest's region is found from the network provider's location and that the location is not
  stored ([calendar](calendar.md)), how the site counts its own visits -- daily sums only, no cookie,
  address or identifier, the team's pages per member ([statistics](statistics.md)) --, that every
  new member agrees with it on the sign-up form or at a provider's first sign-in, and that a member
  who adds people without accounts answers for having their consent, who sees those people's data
  and what deleting them takes away ([accounts](accounts.md), issue #438), how a member deletes their own
  account, what goes with it and what stays ([accounts](accounts.md), FR-ACC-023) -- and links to the
  contact form.
- **FR-SHL-003**: All rich text (home cards, articles, descriptions) goes through one sanitiser:
  scripts and dangerous links dropped, and every comment, CDATA section, doctype and processing
  instruction, which a browser may end sooner than the sanitiser's parser does, on any Python; a
  link to another page opens in a new tab while one to a part of the same page (`#...`) stays on
  it, a limited set of formatting, image size/float and text colour kept, in time in proportion to
  the text however a colour is written, however deep its tags nest and however many images without
  a safe source it drops, and a text whose tags nest too deep to be written back comes back as plain
  text, escaped
  (`cycling_site/tests.py::SanitizeRichHtmlTests`, `tests/e2e/test_article_contents.py`). Rich text
  stored before the sanitiser dropped them is cleaned once, by `calendar_app` migration 0044: a
  text holding `<!` or `<?` goes through the sanitiser again, and every other keeps its bytes
  (`calendar_app/tests.py::StoredRichTextCommentsMigrationTests`). The deploy runs it while the
  previous release still saves text; what that release saves in between is cleaned only when the
  migration's cleaning runs once more after the deploy, from the shell -- never by unapplying it,
  which unapplies whatever has come to depend on it.
- **FR-SHL-004**: The navbar stays on top with a solid background while scrolling. Its open menu
  wraps whole links and tool groups when needed instead of widening the page, in every locale
  and skin (`tests/e2e/test_interface_rules.py::test_no_tab_scrolls_sideways`).
  A page's heading beside its share button breaks a word too long for the room the button leaves,
  as an event's does, rather than pushing the button off a phone
  (`tests/e2e/test_page_heading_fits.py`). So does an event's description, as an article's body
  does: a chat's name written with commas and no spaces never scrolls a phone sideways
  (`tests/e2e/test_description_fits.py`).
- **FR-SHL-005**: Templates use no multi-line `{# #}` comments (they leak into pages).
- **FR-SHL-006**: Reader-facing names, titles, captions and descriptions are localized data fields
  by default, edited per ru / kk / en in forms and administration. Existing text survives their
  introduction. A document such as a knowledge article may instead belong to one locale and be
  listed only in it. IDs, dates, numbers and URLs are not translated; other exceptions are explicit
  in the area's specification.
- **FR-SHL-007**: A partner's logo is PNG, JPG or WebP, at least 80 pixels on its longer side and 5 MB at most; it is
  kept re-encoded, without metadata, at 600 pixels at most, and leaves the disk with the partner or with the logo that
  replaces it. The link is http or https, and carries `rel="sponsored"`: search engines ask it of links placed under an
  agreement. Every page asks for the partners, so they are read once in `CACHE_SECONDS`; a change is seen at once.
- **FR-SHL-008**: A form refused for its token -- opened before the reader signed in again in another tab, or sent by a
  browser that keeps no cookies -- is answered with a page of the site that says which, and leads back to the page the
  form stood on, opened anew (`cycling_site/csrf.py`; the maintainer, 2026-12-25; `tests/test_form_refused.py`).

## Key Entities

- **SiteContent**: singleton with the navbar title and the home page's tab title per language.
- **HomeCard**: a card of the home page: a heading and a rich text per language, and its position.
- **User.dismissed_hints**: the setup hints a member turned off.

## Local assumptions

Where the code still assumes a place, a brand or a sport (constitution, principle VI):

- **Accepted** (maintainer, 2026-10-21: the three languages are deliberate and a fourth is not planned -- it would mean translating every event and article, beside which naming the three in code costs nothing). The default language is Russian (`LANGUAGE_CODE`). The offered languages are a setting, but the
  three of them are also written into the code one by one: the forms, templates and API schemas
  name each `*_ru` / `*_kk` / `*_en` field (`calendar_app/forms.py`, `news/forms.py`,
  `home/forms.py`, `locations/forms.py`, `api/schemas.py` and their templates), and helpers loop over
  a literal `("ru", "kk", "en")` (`api/endpoints/content.py`, `locations/models.py`,
  `cycling_site/skins.py`). A fourth language would need changes in each.
- The virtual ride page carries its own maps (`trainer/static/trainer/virtual-ride/maps/`, a folder per
  city or region; Almaty and the Almaty Region have routes so far) and the kits its rider may wear, UBT's the default
  (`data/`). A new map comes with a new revision of the page -- its folder and a line in it; the site
  stores only the route key and name the page sends.
- The fallback page description names countries and sports ("cycling, running, cross-country skiing
  -- in Kazakhstan, Kyrgyzstan, Russia and beyond", `base.html`), and the navbar falls back to
  "Cycling" when the site content has no title.

## API gaps

- The navbar title and the tab title (site content) have no API: the owner edits them on the site only.

## Open Questions

- None known.
