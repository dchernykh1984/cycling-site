"""What the site offers the virtual ride's desktop app beyond the trainer page's own (issue #618).

The app is released when a change merges and the site deploys at night, so for hours an app may be newer than its site.
It reads these in ``/me`` and hides what its site does not take yet, with a line saying so (FR-DSK-026).
"""

# a gather form the app hands over to the site's page, filled there as typed (trainer/views.py, js/group-ride.js)
GATHER = "gather"

APP_FEATURES = (GATHER,)
