"""What riders on different versions must agree on, and what the site offers the desktop app (issue #618).

The protocol (FR-DSK-014): the presence and group schemas a ride together and a race run on. Each side speaks a range
[OLDEST, CURRENT]; an app and a site ride together when their ranges overlap, so an app released during the day still
rides before the night's deploy. The web's page and its site are one deploy and always agree. A change to those schemas
moves CURRENT, and the pinned hash with it (tests/test_virtual_ride_protocol.py); the page's own copy of the range is
js/protocol.js. The race rules' own files join the pin when they move into files of their own (T058).

The app is released when a change merges and the site deploys at night, so for hours an app may be newer than its site.
It reads APP_FEATURES in ``/me`` and hides what its site does not take yet, with a line saying so (FR-DSK-026). The
deploy does not wait for that release (scripts/deploy_if_behind.py NOT_THE_SITE), so a change that raises OLDEST must
not reach the site before the app that speaks it is out: see its release green before the night's deploy (run it
again if red), or every older app is told to update with nothing newer to get.
"""

# 2: a workout together, a group's third kind (specs/723-group-workouts); an app on 1 is not given one
# 3: the presence carries a rider's W/kg, heart rate and metres ridden for the riders table, and no cadence where the
# page reads none (specs/714-board-fields) -- optional both ways, so a page or an app of 1 or 2 still rides with 3
# 4: whether the member may watch a rider beside them (RiderOut.watchable), and the rider's HUD given to one who may
# (PresenceIn.watch, RiderOut.watch; specs/715-watching-riders) -- optional both ways: an app on 3 or older never
# watches, and its riders are watched with what the table shows of them
# 5: the colours a rider chose for the bike, the helmet and the glasses (PresenceIn and RiderOut bike_colour,
# helmet_colour, glasses_colour) -- optional both ways: on 4 or older a rider is seen in the kit's and with dark glasses
# 6: the gloves' colour with them (PresenceIn and RiderOut gloves_colour, #803) -- optional both ways: on 5 or older a
# rider is seen in dark ones
CURRENT = 6
OLDEST = 1
# the first protocol that knows a workout together: the groups' lists leave it out for a page on an older one
WORKOUTS_TOGETHER = 2
# the first protocol whose presence carries the riders table's figures and a drag area of the weight to an even kilogram
# (specs/714-board-fields): an older app's drag area, of the exact weight, is not kept
BOARD_FIGURES = 3

# the schemas a ride together and a race run on, and the SHA-256 of their OpenAPI JSON with every schema they refer to
# (keys sorted) at CURRENT
SCHEMAS = (
    "CrossingIn",
    "EnterIn",
    "GroupIn",
    "GroupMemberOut",
    "GroupOut",
    "GroupResultOut",
    "GroupResultsOut",
    "GroupWindIn",
    "OnlineOut",
    "PresenceIn",
    "PresenceOut",
    "RiderOut",
)
PINNED_SCHEMAS = "2c05880666c934308614ebe0ab11042037f8d2629bd8aa1239142b8afb7a3303"

# a gather form the app hands over to the site's page, filled there as typed (trainer/views.py, js/group-ride.js)
GATHER = "gather"
# a link the app opens as its member, checked against the browser's session first (trainer/app_views.py app_open)
OPEN = "open"
# Training's reads under /virtual-ride/training/ (issue #712): the site's workouts on the plan screen, kept for offline
TRAINING = "training"

# a workout together, a group's kind an app newer than its site cannot gather there until the site's next update
# (specs/723-group-workouts): its page offers it only once its site names it
WORKOUT_TOGETHER = "workout_together"

# the riders table's figures of others -- W/kg, heart rate, metres ridden (specs/714-board-fields): an app newer than
# its site shows dashes for them until the site's next update, and its setup says so
NEARBY_FIGURES = "nearby_figures"

APP_FEATURES = (GATHER, OPEN, TRAINING, WORKOUT_TOGETHER, NEARBY_FIGURES)
