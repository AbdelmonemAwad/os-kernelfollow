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
# Run by pkg(8) after the files of os-kernelfollow are in place, on install and on upgrade alike.
# tools/make-package.sh inlines it into the package manifest. The first block and the registration
# are what every OPNsense plugin runs; the chmod lines and syntax checks of install/install.sh are
# not repeated, for the reasons os-netreport's post-install gives.

# configd reads actions_kernelfollow.conf once, at start.
if [ -f /usr/local/etc/rc.d/configd ]; then
	/usr/local/etc/rc.d/configd restart
fi

install -d -m 0755 /usr/local/etc/kernelfollow.d
install -d -o root -g wheel -m 0750 /var/db/os-kernelfollow
install -d -m 0755 /usr/local/share/os-kernelfollow/kernel-sources

if [ -f /usr/local/opnsense/mvc/script/run_migrations.php ]; then
	/usr/local/opnsense/mvc/script/run_migrations.php OPNsense/KernelFollow
fi

if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then
	/usr/local/opnsense/scripts/firmware/register.php install os-kernelfollow > /dev/null 2>&1 || true
fi

if [ -f /usr/local/etc/rc.configure_plugins ]; then
	echo "Reloading plugin configuration"
	/usr/local/etc/rc.configure_plugins POST_INSTALL
fi

# The page's place in the menu: the XGS section where os-xgs-npu is installed, System where it is
# not. The menu file is not one of the package's files; place-menu.sh writes it and says which it
# chose.
WHERE=
if [ -x /usr/local/opnsense/scripts/kernelfollow/place-menu.sh ]; then
	WHERE=$(/usr/local/opnsense/scripts/kernelfollow/place-menu.sh) || WHERE=
fi
case "${WHERE}" in
xgs)	echo "Kernel Follower installed: the page is at XGS > Kernel Follower" ;;
own)	echo "Kernel Follower installed: the page is at System > Kernel Follower" ;;
*)	echo "Kernel Follower installed; its menu file was not written: run /usr/local/opnsense/scripts/kernelfollow/place-menu.sh" ;;
esac

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# pkg keeps a file it finds in the place of one of its own as <name>.pkgsave, and cron and OPNsense's hooks run
# whatever lies in their folders: such a copy of a file of the plugin's is taken away.
rm -f /usr/local/etc/cron.d/kernelfollow.pkgsave \
    /usr/local/etc/cron.d/kernelfollow-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/start/50-kernelfollow-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/stop/21-kernelfollow.pkgsave \
    /usr/local/etc/rc.syshook.d/update/50-kernelfollow-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/upgrade/30-kernelfollow.pkgsave
# The self-check (selfcheck.py), as after every install or update of the plugin. pkg is still in its
# transaction here, so it is started detached and waits (--wait) until pkg and OPNsense's firmware run have
# ended. install/install.sh runs the same.
if [ -x /usr/local/opnsense/scripts/kernelfollow/selfcheck.py ]; then
	/usr/sbin/daemon -f /usr/local/opnsense/scripts/kernelfollow/selfcheck.py --after install --wait > /dev/null 2>&1 || true
fi
# selfcheck: end
