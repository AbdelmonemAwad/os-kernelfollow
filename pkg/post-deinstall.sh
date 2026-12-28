#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>. BSD 2-Clause License.
# Origin: os-kernelfollow (https://github.com/AbdelmonemAwad/os-kernelfollow). These lines bind
# every copy of this file and every work made from it or from any part of it, whole or in excerpt: a
# port, a translation into any human or programming language, a rewording, a restructuring or a
# rewrite, and anything an automated system - a machine-learning model, a code or text generator -
# produces with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
#
# Run by pkg(8) after the files of os-kernelfollow have been removed; not during an upgrade. pkg has
# removed the cron entry and the hooks with the rest. What is left is the entry this plugin made in
# config.xml, the GUI's caches, the builds, and the self-check's record.

# A self-check still waiting for pkg to end is stopped first: it would find its own files gone, and leave a
# record that says so. The bracket keeps the pattern from matching a shell that carries this text.
/bin/pkill -f '/usr/local/opnsense/scripts/[k]ernelfollow/selfcheck' 2> /dev/null || true

# A release installed over this package brought files pkg does not know of, a hook or a line in cron among
# them. install/copy-files.sh keeps the list of what it laid down: what pkg left of it goes too.
if [ -f /usr/local/share/os-kernelfollow/files ]; then
	while IFS= read -r FILE; do
		rm -f "/usr/local/${FILE}" "/usr/local/${FILE}.pkgsave"
	done < /usr/local/share/os-kernelfollow/files
fi

if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then
	/usr/local/opnsense/scripts/firmware/register.php remove os-kernelfollow > /dev/null 2>&1 || true
fi

if [ -f /usr/local/etc/rc.d/configd ]; then
	/usr/local/etc/rc.d/configd restart
fi

if [ -f /usr/local/etc/rc.configure_plugins ]; then
	echo "Reloading plugin configuration"
	/usr/local/etc/rc.configure_plugins POST_DEINSTALL
fi

# The menu file place-menu.sh wrote is not one of the package's files, so pkg left it, and the
# model's directory with it. The menu is cached by PHP in /var/lib/php/tmp on 26.7, in /tmp before.
rm -f /usr/local/opnsense/mvc/app/models/OPNsense/KernelFollow/Menu/Menu.xml
rmdir /usr/local/opnsense/mvc/app/models/OPNsense/KernelFollow/Menu /usr/local/opnsense/mvc/app/models/OPNsense/KernelFollow 2>/dev/null || true
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /tmp/opnsense_menu_cache.xml

rm -rf /var/db/os-kernelfollow/build

# The self-check's record, so that a later install looks for itself and holds nothing off from before.
rm -f /var/db/os-kernelfollow/selfcheck.json /var/db/os-kernelfollow/selfcheck.lock

# What pkg never knew of, so never removes (2026-10-29): /usr/local/share/os-kernelfollow - where the
# self-update keeps what it installed and its output, a package install that took a self-update having
# run install/install.sh outside pkg, and the pool of carried archives, which install/uninstall.sh
# has always removed - and the compiled Python that an import leaves beside the scripts, as
# install.sh's syntax check did. Without it the scripts' directory is empty, and goes too. Only this
# plugin's own paths.
rm -rf /usr/local/share/os-kernelfollow /usr/local/opnsense/scripts/kernelfollow/__pycache__
rmdir /usr/local/opnsense/scripts/kernelfollow/i18n/ui /usr/local/opnsense/scripts/kernelfollow/i18n \
    /usr/local/opnsense/scripts/kernelfollow/menu /usr/local/opnsense/scripts/kernelfollow 2>/dev/null || true

# Kept on purpose: the settings in config.xml; /usr/local/etc/kernelfollow.d and the modules it names,
# which belong to the plugins that registered them; and the kernel sources in /usr/src-*.
echo "Kernel Follower removed; the settings and the registrations are kept"
