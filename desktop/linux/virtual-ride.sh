#!/bin/sh
# The Virtual Ride app on Linux (issue #618, FR-DSK-065). Ubuntu 24.04 and later stop the sandbox of an app unpacked by
# its user before the app's own code runs (AppArmor restricts unprivileged user namespaces). This launcher checks for
# that and for the app's own AppArmor profile -- bound to this folder, so a copy unpacked elsewhere is offered one
# again --, offers to install the profile through pkexec or prints the steps, then starts the app. Its words are in
# messages.txt beside it (UTF-8), in the system's language: ru, kk or en.
#   VIRTUAL_RIDE_DRY=1 prints what it would do; VIRTUAL_RIDE_USERNS_FILE reads the restriction from another file (tests).
here=$(cd "$(dirname "$0")" && pwd -P) # the real path: AppArmor attaches a profile by it, not by a link to it
app="$here/virtual-ride"
lang=${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}
lang=${lang%%_*}
lang=${lang%%.*}
case "$lang" in ru|kk|en) ;; *) lang=en ;; esac

say() {
  line=$(grep "^$lang\.$1=" "$here/messages.txt" 2>/dev/null | head -n 1 | cut -d= -f2-)
  [ -n "$line" ] || line=$(grep "^en\.$1=" "$here/messages.txt" 2>/dev/null | head -n 1 | cut -d= -f2-)
  printf '%s\n' "$line" | sed "s|{profile}|$profile|g; s|{app}|$app|g"
}

userns=${VIRTUAL_RIDE_USERNS_FILE:-/proc/sys/kernel/apparmor_restrict_unprivileged_userns}
name="virtual-ride-$(printf '%s' "$app" | cksum | cut -d' ' -f1)"
profile="/etc/apparmor.d/$name"

if [ "$(cat "$userns" 2>/dev/null)" = "1" ] && [ ! -f "$profile" ]; then
  say needs
  if [ -n "$VIRTUAL_RIDE_DRY" ]; then
    say steps
    echo "dry: would offer $profile"
    exit 0
  fi
  if command -v pkexec >/dev/null 2>&1; then
    say asking
    rules=$(mktemp)
    printf 'abi <abi/4.0>,\ninclude <tunables/global>\n\nprofile %s "%s" flags=(unconfined) {\n  userns,\n}\n' "$name" "$app" > "$rules"
    # the paths go to the root shell as its arguments, never inside its command
    if pkexec sh -c 'install -m 644 "$1" "$2" && apparmor_parser -r "$2"' sh "$rules" "$profile"; then say done; else say steps; fi
    rm -f "$rules"
  else
    say steps
  fi
elif [ -n "$VIRTUAL_RIDE_DRY" ]; then
  echo "dry: would start $app"
  exit 0
fi
exec "$app" "$@"
