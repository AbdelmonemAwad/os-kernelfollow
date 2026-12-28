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
# Remove the Kernel Follower plugin files. Kept: the settings in config.xml; the registrations in
# /usr/local/etc/kernelfollow.d, which belong to the plugins that made them; the modules and their
# stamps, which belong to those plugins too; and the kernel sources in /usr/src-*. The builds go.

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# The self-check (selfcheck.py): a run still going stopped, and its hooks, its hourly look and its line in
# OPNsense's status removed by their own names. The bracket keeps the pattern from matching a shell that
# carries this text.
/bin/pkill -f '/usr/local/opnsense/scripts/[k]ernelfollow/selfcheck' 2> /dev/null || true
rm -f /usr/local/etc/rc.syshook.d/start/50-kernelfollow-selfcheck \
    /usr/local/etc/rc.syshook.d/update/50-kernelfollow-selfcheck \
    /usr/local/etc/cron.d/kernelfollow-selfcheck \
    /usr/local/opnsense/mvc/app/library/OPNsense/System/Status/KernelFollowSelfCheckStatus.php
# pkg keeps a file it finds in the place of one of its own as <name>.pkgsave, and cron and OPNsense's hooks run
# whatever lies in their folders: such a copy of a file of the plugin's is taken away.
rm -f /usr/local/etc/cron.d/kernelfollow.pkgsave \
    /usr/local/etc/cron.d/kernelfollow-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/start/50-kernelfollow-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/stop/21-kernelfollow.pkgsave \
    /usr/local/etc/rc.syshook.d/update/50-kernelfollow-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/upgrade/30-kernelfollow.pkgsave
# selfcheck: end

# the cron entry first, so no tick starts while the rest goes
rm -f /usr/local/etc/cron.d/kernelfollow
rm -f /usr/local/etc/rc.syshook.d/upgrade/30-kernelfollow
rm -f /usr/local/etc/rc.syshook.d/stop/21-kernelfollow
rm -f /usr/local/opnsense/service/conf/actions.d/actions_kernelfollow.conf
rm -rf /usr/local/opnsense/scripts/kernelfollow
# the menu file place-menu.sh wrote, which is not one of src/'s files
rm -f /usr/local/opnsense/mvc/app/models/OPNsense/KernelFollow/Menu/Menu.xml
rmdir /usr/local/opnsense/mvc/app/models/OPNsense/KernelFollow/Menu 2>/dev/null || true
rm -rf /usr/local/opnsense/mvc/app/models/OPNsense/KernelFollow
rm -rf /usr/local/opnsense/mvc/app/controllers/OPNsense/KernelFollow
rm -rf /usr/local/opnsense/mvc/app/views/OPNsense/KernelFollow
rm -rf /usr/local/share/os-kernelfollow
rm -rf /var/db/os-kernelfollow/build
# the self-check's record too, so that a later install looks for itself and holds nothing off from before
rm -f /var/db/os-kernelfollow/selfcheck.json /var/db/os-kernelfollow/selfcheck.lock
service configd restart > /dev/null
# PHP keeps them in its own temporary directory on 26.7 (/var/lib/php/tmp); /tmp is where they were
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /var/lib/php/tmp/opnsense_acl_cache.json \
    /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json
echo "Kernel Follower removed"
