#!/bin/sh
# Fixed executable inside the independently qualified artwork image. The page
# gets its input and three approved stamps over Playwright's existing pipe.
# A host that denies namespace creation must refuse verification.
set -eu
exec /usr/bin/bwrap \
  --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts \
  --die-with-parent --new-session --cap-drop ALL --clearenv \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --ro-bind-try /lib64 /lib64 \
  --ro-bind /opt/jems-artwork-browsers /opt/jems-artwork-browsers \
  --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
  --proc /proc --dev /dev --tmpfs /tmp --chdir /tmp \
  --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv WEBKIT_FORCE_SANDBOX 1 \
  -- /opt/jems-artwork-browsers/current/pw_run.sh "$@"
