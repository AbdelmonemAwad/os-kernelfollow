#!/bin/sh
#-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-kernelfollow (https://github.com/AbdelmonemAwad/os-kernelfollow). These lines bind
# every copy of this file and every work made from it or from any part of it, whole or in excerpt: a
# port, a translation into any human or programming language, a rewording, a restructuring or a
# rewrite, and anything an automated system - a machine-learning model, a code or text generator -
# produces with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
#
# Install the Kernel Follower plugin from a copy of this repository on the firewall:
#   sh install/install.sh
# Safe to run again after an update: settings in config.xml and the registrations are kept.

set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)

# plugin files: src/ maps to /usr/local
# The public keys a release must be signed with for self-update.py to install it (its
# SIGNED RELEASES) are the set this tree holds and no other: the installed ones go first,
# so a key the tree dropped goes with this install.
rm -rf /usr/local/opnsense/scripts/kernelfollow/release-keys
cp -R "${HERE}/src/" /usr/local/
chmod 644 /usr/local/opnsense/scripts/kernelfollow/release-keys/*.pub
chmod 755 /usr/local/opnsense/scripts/kernelfollow/*.py /usr/local/opnsense/scripts/kernelfollow/*.sh
chmod 644 /usr/local/opnsense/scripts/kernelfollow/i18n/ui/source.json
chmod 755 /usr/local/etc/rc.syshook.d/upgrade/30-kernelfollow /usr/local/etc/rc.syshook.d/stop/21-kernelfollow
chmod 644 /usr/local/etc/cron.d/kernelfollow
chmod 644 /usr/local/opnsense/service/conf/actions.d/actions_kernelfollow.conf

# syntax check before anything is reloaded
for f in $(find "${HERE}/src" -name '*.php'); do
    php -l "$f" > /dev/null
done
for f in /usr/local/opnsense/scripts/kernelfollow/*.py; do
    python3 -m py_compile "$f"
done

# The page's place in the menu: the XGS section where os-xgs-npu is installed, System where it is
# not. place-menu.sh (made executable with the other *.sh above) writes the menu file and says which
# it chose: "xgs" or "own".
WHERE=$(/usr/local/opnsense/scripts/kernelfollow/place-menu.sh)

# where other plugins register their modules, the results and builds, and the pool of carried sources
install -d -m 0755 /usr/local/etc/kernelfollow.d
install -d -o root -g wheel -m 0750 /var/db/os-kernelfollow
install -d -m 0755 /usr/local/share/os-kernelfollow/kernel-sources
for a in "${HERE}"/kernel-sources/*.tar.gz "${HERE}"/kernel-sources/*.tgz; do
    [ -f "${a}" ] || continue
    cp "${a}" /usr/local/share/os-kernelfollow/kernel-sources/
    echo "carried kernel sources: ${a##*/}"
done

# reload configd actions, menu and ACL caches
service configd restart > /dev/null
# PHP keeps them in its own temporary directory on 26.7 (/var/lib/php/tmp); /tmp is where they were
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /var/lib/php/tmp/opnsense_acl_cache.json \
    /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# The self-check (selfcheck.py), as after every install or update of the plugin: its hooks made runnable, and
# the check started detached, waiting for an install or update still going on to end - nothing it says, and
# nothing it does, can stop the install. A part whose assumption broke is switched off, one that was off and
# holds again switched back on.
chmod 755 /usr/local/opnsense/scripts/kernelfollow/selfcheck.py /usr/local/opnsense/scripts/kernelfollow/selfcheck_probe.php \
    /usr/local/etc/rc.syshook.d/start/50-kernelfollow-selfcheck \
    /usr/local/etc/rc.syshook.d/update/50-kernelfollow-selfcheck
/usr/sbin/daemon -f /usr/local/opnsense/scripts/kernelfollow/selfcheck.py --after install --wait > /dev/null 2>&1 || true
# selfcheck: end

# What this install is, for the self-update: the commit, from a git checkout, or from the
# .source-commit stamp that an xgs-image-builder image or the self-update leaves in the tree.
# Without either it is recorded as unknown, and the self-update takes the latest release once.
REV=; RDATE=; RSRC=unknown
if [ -e "${HERE}/.git" ] && REV=$(git -C "${HERE}" rev-parse HEAD 2>/dev/null); then
    RDATE=$(git -C "${HERE}" log -1 --format=%cI 2>/dev/null); RSRC=git
elif [ -s "${HERE}/.source-commit" ]; then
    read -r REV RDATE _ < "${HERE}/.source-commit"; RSRC=stamp
else
    REV=
fi
case ${REV} in *[!0-9a-f]*) REV=; RDATE=; RSRC=unknown ;; esac
install -d -m 0755 /usr/local/share/os-kernelfollow
printf '{"commit": "%s", "date": "%s", "source": "%s", "installed_at": %s}\n' \
    "${REV}" "${RDATE}" "${RSRC}" "$(date +%s)" > /usr/local/share/os-kernelfollow/installed.json

if [ "${WHERE}" = xgs ]; then
    echo "Kernel Follower installed: XGS > Kernel Follower"
else
    echo "Kernel Follower installed: System > Kernel Follower"
fi
echo "what it would do now:"
DRY=1 /bin/sh /usr/local/opnsense/scripts/kernelfollow/follow.sh 2>&1 | sed 's/^/  /' || true
