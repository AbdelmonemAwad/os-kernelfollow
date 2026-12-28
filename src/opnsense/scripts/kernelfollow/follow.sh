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
# Make every out-of-tree kernel module registered here follow the kernel, in the one window where that
# is possible: after an update has put a new kernel on disk and before the host boots it.
#
#	sh follow.sh                  follow the kernel the next boot will use
#	DRY=1 sh follow.sh            say what it would do and change nothing
#	FORCE=1 sh follow.sh          build even when a stamp matches, or when no module is installed yet -
#	                              where the kernel names its commit
#	ONLY=<name> sh follow.sh      one registration, by the name of its file
#	NOFETCH=1 ...                 never download kernel sources; build only from what is here
#	ANYWAY=1 ...                  run although the setting is off - the page's "Follow now"
#	TICK=1 ...                    the five-minute cron run: after a failed fetch, an hour before the
#	                              same sources are fetched again
#	PINONLY=1 sh follow.sh        only send the next boot to kernel.old, for a module the network
#	                              needs that is built for it and not for /boot/kernel - or, where
#	                              none needs it, or kernel.old matches none of them any more, cancel
#	                              the one this plugin set; no lock, no fetch, no build - the stop
#	                              hook runs this first
#
# WHY. A FreeBSD module declares its kernel dependency as a range - from the __FreeBSD_version it was
# compiled with to the end of the branch - so within 15.x `kldload` loads a module built against a
# different 15.x kernel instead of refusing it, and any structure that moved is read at the wrong
# offset. Nothing says so. So a module that is not part of OPNsense has to be rebuilt for every kernel
# an update brings, against that kernel's own sources, and the rebuild has to happen before the boot
# that loads it. Between the update installing the kernel and the reboot, everything needed is there
# at once: the old kernel still running, so the network that fetches the sources is up, and the new
# kernel on disk, naming the commit of its sources. This is that moment, made automatic: it is run by
# the upgrade hook, by the stop hook of every orderly reboot (bounded), and by cron every five minutes.
#
# WHAT IT FOLLOWS. Each file in /usr/local/etc/kernelfollow.d/<name>.conf registers one module,
# KEY=value a line (docs/registering.md):
#
#	MODULE=/boot/modules/<name>.ko        where the module is installed (required)
#	SOURCES=/usr/local/share/<pkg>/<dir>  its Makefile, *.c and *.h, never built in (required)
#	ATTACHED=dev.<driver>.0.%desc         a sysctl that exists once the driver is attached (optional)
#	OWNER=os-<plugin>                     who registered it, for the page (optional)
#	CRITICAL=yes                          the network needs it: when it cannot be built, the next
#	                                      boot is sent to the old kernel it matches (default no)
#
# Beside each module it keeps <module>.kernel, the kernel it was built for, and when it replaces one
# built for another kernel, <module>.prev with its own .prev.kernel - so whatever loads the module can
# refuse a mismatch and fall back to the previous build when the old kernel is booted again.
#
# BESIDE os-xgs-npu. This came from os-xgs-npu's install/kernel-follow.sh on 2026-10-22. That
# follower still runs where os-xgs-npu is installed, for its own two modules (octep.ko, npuep.ko), and
# os-xgs-npu has not been changed. So while it is installed this one leaves those two modules to it,
# sets nextboot only to kernel.old, for a module the network needs, clears it only where it set it itself,
# and leaves the extracted kernel sources in /usr/src-* for it to prune. Two followers building one module
# into one place would be worse than either alone.
#
# WHAT IT WILL NOT DO. It never replaces a working module with one that failed to build, never stamps
# a module it did not just compile, and never fails an update or a reboot: a failure leaves what is
# installed where it was and says so in the log, under kernelfollow.

set -u

# One at a time: cron and a hook can start this in the same minute. A second run waits up to fifteen
# minutes for the first, then finds the stamps right and does nothing.
#
# A DRY run waits for nothing (2026-10-29): it is the page's Check and the installer's last look, it
# changes nothing, and fifteen minutes behind a fetch is longer than the page waits for an answer, so
# the page was left with nothing to show while the Check went on waiting. It says that a run is under
# way - which the page shows too - and ends.
#
# PINONLY=1 takes no lock at all (2026-11-06): it has to arm the fall-back to kernel.old while another
# run holds this one, and it writes no module ("the fall-back alone, at a reboot", below).
: ${LOCK:=/var/run/kernelfollow.lock}
: ${PINONLY:=0}
if [ -z "${KF_LOCKED:-}" ] && [ "${PINONLY}" != 1 ]; then
	KF_LOCKED=1; export KF_LOCKED
	if [ "${DRY:-0}" = 1 ]; then
		/usr/bin/lockf -s -t 0 -k "${LOCK}" /bin/sh "$0" "$@"
		rc=$?
		# 75 is lockf's own EX_TEMPFAIL: somebody holds the lock
		if [ "${rc}" = 75 ]; then
			echo "a run is under way; check again when it has finished"
			exit 0
		fi
		exit "${rc}"
	fi
	exec /usr/bin/lockf -t 900 -k "${LOCK}" /bin/sh "$0" "$@"
fi

: ${PREFIX:=/usr/local}
: ${CONFD:=${PREFIX}/etc/kernelfollow.d}
: ${STATE:=/var/db/os-kernelfollow}
: ${FETCH:=${PREFIX}/opnsense/scripts/kernelfollow/fetch-sources.sh}
: ${SRCPOOL:=${PREFIX}/share/os-kernelfollow/kernel-sources}
: ${SRCROOT:=/usr}
: ${KERNEL:=/boot/kernel/kernel}
: ${KERNEL_OLD:=/boot/kernel.old/kernel}
: ${NEXTBOOT:=/sbin/nextboot}
# where nextboot(8) writes what the next boot takes
: ${NEXTCONF:=/boot/nextboot.conf}
# The fall-back armed ahead of a rebuild, with the kernel it was armed for and the boot it was armed
# in (/var/run is emptied at boot as well; the boot is kept so that this does not depend on it)
: ${ARMED:=/var/run/kernelfollow.armed}
: ${WORKPREFIX:=/var/cache/opnsense-update}
: ${PENDINGDIR:=${WORKPREFIX}/.sets.pending}
: ${PENDING_KERNEL:=${WORKPREFIX}/.kernel.pending}
: ${CONF:=/conf/config.xml}
: ${PROJECT:=${PREFIX}/opnsense/scripts/octep/kernel-follow.sh}
# os-xgs-npu's own mark of a fall-back it has set in this boot and not let go since: its follower's, and
# its guard's of the XGS 87's system disk
: ${PROJECT_ARMED:=/var/run/octep-follow.armed}
: ${SYSCTL:=/sbin/sysctl}
: ${UNAME:=/usr/bin/uname}
: ${DRY:=0}
: ${FORCE:=0}
: ${NOFETCH:=0}
: ${ONLY:=}
: ${ANYWAY:=0}
: ${TICK:=0}

log() {
	echo "$*"
	/usr/bin/logger -t kernelfollow -p daemon.notice "$*" 2>/dev/null || true
}
warn() {
	echo "$*" >&2
	/usr/bin/logger -t kernelfollow -p daemon.err "$*" 2>/dev/null || true
}

# The plugin's settings, by element name, out of its section of config.xml; the model's defaults when
# the page was never saved.
#
# OPNsense saves config.xml in place: Config::save() empties it, builds the new text and then writes it. A
# file read in between has no section, and a run would follow, fetch and remove sources by the defaults,
# whatever the settings say. So the section is taken once, in one pass, and read again for five seconds at
# most while the file has no end; one that is not there is not waited for.
section() {
	n=0
	while :; do
		s=$(/usr/bin/awk '/<KernelFollow[ >]/ { ours = 1 }
		    ours { print }
		    /<\/KernelFollow>/ { ours = 0 }
		    /<\/opnsense>/ { whole = 1 }
		    END { exit !whole }' "${CONF}" 2>/dev/null) && break
		[ -e "${CONF}" ] && [ ${n} -lt 50 ] || break
		sleep 0.1
		n=$((n + 1))
	done
	echo "${s}"
}
SECTION=$(section)
setting() {
	v=$(echo "${SECTION}" | /usr/bin/sed -n "s:.*<$1>\([0-9]*\)</$1>.*:\1:p" | /usr/bin/head -1)
	echo "${v:-$2}"
}
: ${ENABLED:=$(setting enabled 1)}
: ${ALLOWFETCH:=$(setting fetch 1)}
: ${PRUNE:=$(setting prune 1)}
: ${SETTLE:=$(( $(setting settle_hours 24) * 3600 ))}

# One value out of a registration, read as status.py reads it (2026-10-29: the two read a file
# differently, and the page could say "to rebuild" of a file in which this found no MODULE):
# KEY=value, spaces around either side and a carriage return ignored, one pair of quotes around the
# value taken off, a line starting with # skipped, the last line for a key winning.
val() {
	/usr/bin/tr -d '\r' < "$2" |
	    /usr/bin/sed -n -e '/^[[:space:]]*#/d' -e "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" |
	    /usr/bin/tail -1 |
	    /usr/bin/sed -e 's/[[:space:]]*$//' -e "s/^\([\"']\)\(.*\)\1\$/\2/"
}

# Nothing registered is the usual state of a machine this plugin was only installed on: no kernel is
# read, nothing is logged, and cron's tick costs one directory listing. PINONLY=1 answers 3 then,
# nothing needs the fall-back: its 0 would say that it armed it ("the fall-back alone", below).
#
# A DRY RUN GOES ON (2026-11-30). It is the page's Check, and until then it ended here too, with no
# output at all: on an XGS 3300 whose octep.ko os-xgs-npu's own follower follows, right after the
# update to OPNsense 26.7.10, Check showed nothing while the page's status listed octep.ko as matching
# the new kernel. A DRY run with nothing registered reads the kernel to follow, says that nothing is
# registered here and what follows each of os-xgs-npu's modules (project_said, below), and logs none
# of it: it is an answer to whoever asked, not an event.
#
# A FALL-BACK LEFT BY A MODULE NO LONGER REGISTERED (2026-12-26). The module the network needs could not be
# rebuilt, the next boot was sent to kernel.old, and then the last registration was taken away. A run ended
# here all the same: the next boot took kernel.old with nothing here that needs it, and the page went on
# saying that a module could not be rebuilt for as long as nothing was registered. So a run goes on where
# one of this plugin's marks is there, to let that fall-back go (unpin_old_kernel, below) and no more -
# the stop hook's PINONLY=1 as well, and with the plugin switched off in its settings too.
set -- "${CONFD}"/*.conf
NONE=0
if [ ! -f "$1" ]; then
	NONE=1
	if [ "${DRY}" != 1 ] && [ ! -f "${STATE}/pinned" ] && [ ! -f "${ARMED}" ]; then
		[ "${PINONLY}" = 1 ] && exit 3
		exit 0
	fi
fi

# NOTHING TO DO IS SAID ONCE, as os-xgs-npu's follower has said it since 2026-10-28. The cron entry
# runs this every five minutes, and with one module registered and matching it logged five Notices
# each time - 1440 in a day - that the module already matched, and one a tick that the plugin was
# switched off. Those lines go to the log once for each boot, and again whenever what they say
# changes - a kernel staged, a module rebuilt, a registration added - and to the screen of whoever
# runs this by hand every time. Anything that is not "nothing to do" is logged as it always was
# (2026-10-29).
: ${SAID:=${STATE}/said}
BOOTED=$(${SYSCTL} -n kern.boottime 2>/dev/null | /usr/bin/sed -n 's/^{ sec = \([0-9]*\),.*/\1/p')
SAYING=
quiet=0
# PINONLY=1 logs what it arms, or why it cannot, and no more: the run after it says the rest, once
[ "${PINONLY}" = 1 ] && quiet=1
note() { if [ "${quiet}" = 1 ]; then echo "$*"; else log "$*"; fi; }
notew() { if [ "${quiet}" = 1 ]; then echo "$*" >&2; else warn "$*"; fi; }
# What the fall-back says ahead of a rebuild goes the same way: where nothing is built for a kernel (WHYNOT,
# below) and kernel.old is no help either, every tick would say it again. PINONLY=1 says nothing else, and
# logs it each time.
fbnote() { if [ "${PINONLY}" = 1 ]; then log "$*"; else note "$*"; fi; }
fbwarn() { if [ "${PINONLY}" = 1 ]; then warn "$*"; else notew "$*"; fi; }
said() {
	[ "${DRY}" = 1 ] || [ "$(/bin/cat "${SAID}" 2>/dev/null)" = "${SAYING}" ] ||
	    { /bin/mkdir -p "${SAID%/*}" && echo "${SAYING}" > "${SAID}"; } 2>/dev/null
}

if [ "${NONE}" = 0 ] && [ "${ENABLED}" != 1 ] && [ "${ANYWAY}" != 1 ] && [ "${DRY}" != 1 ]; then
	SAYING="${BOOTED}|switched off"
	[ "$(/bin/cat "${SAID}" 2>/dev/null)" = "${SAYING}" ] && quiet=1
	note "switched off in the settings; nothing followed"
	# Nor armed: PINONLY=1 answers 1, not a 0 that would say it was, and leaves said() alone,
	# which would keep a line it did not log from the run after it.
	[ "${PINONLY}" = 1 ] && exit 1
	said
	exit 0
fi
[ "${ALLOWFETCH}" = 1 ] || NOFETCH=1

# ---------------------------------------------------------------- the kernel to follow

# The kernel the next boot will use, read out of the binary without booting it. At the upgrade hook it
# is still a set waiting in the pending directory (opnsense-update applies it after the hook), so the
# staged set is read first and /boot/kernel second.
#
# A KERNEL THAT NAMES NO stable/ BRANCH IS READ AS WELL (2026-12-24), by the first line that says a
# FreeBSD release, "FreeBSD 15.1-RELEASE-p9 releng/26.7-n284400-0123456789ab SMP". Until then such a
# kernel gave no version, a run ended there with nothing said of any module, and the next boot took it
# with a module the network needs still built for the kernel before. No sources can be named for it,
# so nothing is built for it (WHYNOT, below): every module but one stamped for that very line is behind,
# and one the network needs has the next boot sent to kernel.old, as after a rebuild that failed.
ANYLINE='^FreeBSD [0-9]+[.][0-9]+-[A-Z]'
version_of_kernel_file() {
	[ -r "$1" ] || return 1
	/usr/bin/strings -a "$1" 2>/dev/null | /usr/bin/grep -m1 -E '^FreeBSD [0-9].*stable/[^ ]+' ||
	    /usr/bin/strings -a "$1" 2>/dev/null | /usr/bin/grep -m1 -E "${ANYLINE}" || return 1
}

# The release a kernel's version names, and its major number: 15.1-RELEASE-p6 and 15 in
# "FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6 SMP".
release_of() {
	printf '%s\n' "$1" | /usr/bin/sed -n 's/^FreeBSD \([^ ]*\).*/\1/p'
}
major_of() {
	printf '%s\n' "$1" | /usr/bin/sed -n 's/^FreeBSD \([0-9][0-9]*\).*/\1/p'
}

version_in_set() {
	/usr/bin/tar -xOf "$1" boot/kernel/kernel 2>/dev/null | /usr/bin/strings -a 2>/dev/null |
	    /usr/bin/grep -m1 -E "$2"
}
kernel_staged() {
	[ -f "${PENDING_KERNEL}" ] || return 1
	for set in "${PENDINGDIR}"/kernel-*.txz; do
		[ -r "${set}" ] || continue
		v=$(version_in_set "${set}" '^FreeBSD [0-9].*stable/[^ ]+' || version_in_set "${set}" "${ANYLINE}")
		if [ -n "${v}" ]; then
			echo "${v}"
			return 0
		fi
	done
	return 1
}

TARGET=$(kernel_staged || true)
if [ -n "${TARGET}" ]; then
	WHERE="staged, waiting to be applied"
else
	TARGET=$(version_of_kernel_file "${KERNEL}" || true)
	WHERE="${KERNEL}"
fi
if [ -z "${TARGET}" ]; then
	if [ "${NONE}" = 1 ]; then
		echo "cannot read a kernel version from a staged set or from ${KERNEL}; nothing to follow" >&2
	else
		warn "cannot read a kernel version from a staged set or from ${KERNEL}; nothing to follow"
	fi
	[ "${PINONLY}" = 1 ] && exit 1
	exit 0
fi
RUNNING=$(${UNAME} -v)
# The commit of the kernel to follow's sources, as fetch-sources.sh reads it and names its tree after it: the
# last field of the word that names the branch, and only where it is a commit. "stable/26.7-n284176-c962f76493b6"
# names one, and so does "stable/26.7-c962f76493b6", which a kernel built from a shallow clone says;
# "stable/26.7", and one built from a changed tree, "...-c962f76493b6-dirty", do not.
commit_of() {
	printf '%s\n' "$1" | /usr/bin/tr ' ' '\n' |
	    /usr/bin/sed -n 's:^stable/[^ ]*-\([0-9a-f]\{7,\}\)$:\1:p' | /usr/bin/head -1
}
# THE SOURCES OF A KERNEL THAT NAMES NO COMMIT, where its owner keeps them on this host (2026-12-26). One built
# from a changed tree has them nowhere else, and fetch-sources.sh finds them by the last field of the same word,
# "dirty": the tree, or an archive in a pool. It is followed by them, and nothing is fetched. LOOK=1 asks only
# whether they are there.
kept_as() {
	kf=$(printf '%s\n' "$1" | /usr/bin/tr ' ' '\n' |
	    /usr/bin/sed -n 's:^stable/[^ ]*-\([^ -]\{1,\}\)$:\1:p' | /usr/bin/head -1)
	[ -n "${kf}" ] && [ -f "${FETCH}" ] || return 1
	LOOK=1 SRCPOOL="${SRCPOOL}" /bin/sh "${FETCH}" "$1" > /dev/null 2>&1 || return 1
	printf '%s\n' "${kf}"
}
# What the sources of a kernel go by here: its commit, or that field; empty where there is neither.
sources_of() {
	so=$(commit_of "$1")
	[ -n "${so}" ] || so=$(kept_as "$1")
	printf '%s\n' "${so}"
}
TSHA=$(sources_of "${TARGET}")

# WHY NOTHING IS BUILT FOR THIS KERNEL, where that is so (2026-12-24): its version names no stable/ branch,
# or no commit, with no sources of it kept here. Then nothing is fetched, built or installed, and each module
# that does not match is handled
# as a rebuild that failed, the next boot sent to kernel.old for one the network needs. The fall-back ahead
# of the rebuilds and its letting go stay as they are, and PINONLY=1 does not ask. Until then a version with
# a branch and no commit had fetch-sources.sh ask for the branch itself, whose sources go on after the
# kernel's, and a module built from them was installed and stamped as matching it.
#
# Read here, from the kernel to follow, and nowhere else. The self-check (selfcheck.py) reads the same of the
# kernel in /boot and says it in OPNsense's status, but its record holds nothing back here: that record is of
# the kernel it looked at. The next one is staged, or put in /boot, before the self-check runs again, and
# this is what rebuilds the modules for it before the reboot.
WHYNOT=
case "${TARGET}" in
*stable/*) [ -n "${TSHA}" ] ||
	WHYNOT="the kernel to follow names no commit of its sources in the form this reads" ;;
*) WHYNOT="the kernel to follow names no stable/ branch" ;;
esac

# Each installed module the network needs that does not match the kernel to follow, one a line, and whether
# there is none - read from the stamps as they are now, whatever this run built, failed, or was told to
# leave alone with ONLY=. The fall-back is let go on these alone (2026-10-30, found in review): it waited
# for the whole run to succeed, so a module the network does not need, failing, held the host one kernel
# behind, and a run for ONLY one module let go of the fall-back another still needed.
#
# A registration with no SOURCES is passed over, here and where the fall-back is armed, as the loop
# passes it over: it can never be rebuilt, so a fall-back armed for it would never be let go, and the
# host would take kernel.old at every boot with nothing on the page to say why (found in review).
critical_behind() {
	for cc in "${CONFD}"/*.conf; do
		[ -f "${cc}" ] && [ "$(val CRITICAL "${cc}")" = yes ] || continue
		cm=$(val MODULE "${cc}")
		[ -n "${cm}" ] && [ -f "${cm}" ] && [ -n "$(val SOURCES "${cc}")" ] || continue
		case "${cm##*/}" in
		octep.ko|npuep.ko) [ -f "${PROJECT}" ] && continue ;;
		esac
		[ "$(/bin/cat "${cm}.kernel" 2>/dev/null)" = "${TARGET}" ] || printf '%s\n' "${cm}"
	done
}
critical_match() { [ -z "$(critical_behind)" ]; }

# A STAGED KERNEL NOTHING IS BUILT FOR, OVER ONE A MODULE IS STILL BEHIND. Once the set is applied, the
# kernel in /boot now is kernel.old: the only one left that a boot can fall back to with its module. So
# where a module the network needs does not match that one, and its sources are to be had, it is the one this
# run follows. Given up, the set leaves that kernel in /boot, and the module is built for it all the same.
PASSED=
if [ -n "${WHYNOT}" ] && [ "${WHERE}" != "${KERNEL}" ]; then
	STAGED=${TARGET}
	TARGET=$(version_of_kernel_file "${KERNEL}" || true)
	TSHA=$(sources_of "${TARGET}")
	if [ -n "${TSHA}" ] && ! critical_match; then
		PASSED="${STAGED} (${WHERE}): ${WHYNOT#the kernel to follow }"
		WHERE=${KERNEL} WHYNOT=
	else
		TARGET=${STAGED} TSHA=
	fi
fi

# What this run will say, and whether anything is left to do: a module installed and stamped for
# another kernel, or anything at all with FORCE=1. A registration that names no module or no sources
# is said once too - it stays as it is until somebody edits it, and every tick would say the same. So
# is a module that does not match where nothing is built (WHYNOT, above): it stays so until the next
# kernel.
SAYING="${BOOTED}|${TARGET}|${WHERE}|${RUNNING}${WHYNOT:+|${WHYNOT}}"
WORK=0
for conf in "${CONFD}"/*.conf; do
	[ -f "${conf}" ] || continue
	name=$(/usr/bin/basename "${conf}" .conf)
	module=$(val MODULE "${conf}")
	src=$(val SOURCES "${conf}")
	stamp=
	[ -z "${module}" ] || stamp=$(/bin/cat "${module}.kernel" 2>/dev/null || true)
	installed=0
	[ -n "${module}" ] && [ -f "${module}" ] && installed=1
	SAYING="${SAYING}|${name}=${module}:${installed}:${stamp}"
	[ -z "${ONLY}" ] || [ "${ONLY}" = "${name}" ] || continue
	[ -n "${module}" ] && [ -n "${src}" ] || continue
	case "$(/usr/bin/basename "${module}")" in
	octep.ko|npuep.ko) [ -f "${PROJECT}" ] && continue ;;
	esac
	[ "${installed}" = 0 ] && [ "${FORCE}" != 1 ] && continue
	[ "${stamp}" = "${TARGET}" ] && [ "${FORCE}" != 1 ] && continue
	[ -n "${WHYNOT}" ] && [ "${FORCE}" != 1 ] && continue
	WORK=1
done
if [ "${FORCE}" != 1 ] && [ "${WORK}" = 0 ] && [ "$(/bin/cat "${SAID}" 2>/dev/null)" = "${SAYING}" ]; then
	quiet=1
fi
[ "${NONE}" = 1 ] && quiet=1

[ -z "${PASSED}" ] || note "kernel no module is built for: ${PASSED}; the one in /boot is followed"
note "kernel to follow: ${TARGET} (${WHERE})"
note "kernel running  : ${RUNNING}"

[ "${DRY}" = 1 ] || /bin/mkdir -p "${STATE}/results" "${STATE}/build" 2>/dev/null

# What happened to one module, for the page: KEY=value lines, rewritten at every run.
#
# AND WHEN IT WAS LAST BUILT (2026-11-17): built_at, the time of the run that built and installed it,
# carried from each record to the next while the module is installed. "at" is the time of the last run,
# and until then the next five-minute run's "ok" replaced the record that said "built", its time with
# it. A record of a module that is not installed, or of a registration that names none, carries none.
# status.py reads both.
#
# AND OF WHICH MODULE: module, the one the registration names, and built_at carried only from a record
# of that same module, as os-xgs-npu's follower carries its own. A registration whose MODULE was changed
# to another file would otherwise have been said to be built when the file it named before was.
record() {
	[ "${DRY}" = 1 ] && return 0
	rec_at=$(/bin/date +%s)
	rec_built=
	if [ "$2" = built ]; then
		rec_built=${rec_at}
	elif [ -n "${module:-}" ] && [ -f "${module}" ] && [ -f "${STATE}/results/$1" ] &&
	    [ "$(val module "${STATE}/results/$1")" = "${module}" ]; then
		rec_built=$(val built_at "${STATE}/results/$1")
	fi
	{
		echo "name=$1"
		echo "module=${module:-}"
		echo "result=$2"
		echo "message=$3"
		echo "target=${TARGET}"
		echo "at=${rec_at}"
		echo "built_at=${rec_built}"
	} > "${STATE}/results/$1.new" && /bin/mv "${STATE}/results/$1.new" "${STATE}/results/$1"
}

# ---------------------------------------------------------------- the fall-back for a critical module

# When a module the network needs does not match the new kernel, the next boot is sent to
# /boot/kernel.old - the kernel the installed module was built for - with nextboot(8), which is one
# shot: consumed by the boot it steers. The appliance comes up whole, one kernel behind, and the next
# tick has the network to fetch and build.
#
# HELD UNTIL THE MODULE MATCHES (2026-10-30). Until then it was armed only once a fetch or a build had
# failed, and spent by the boot it steered. os-xgs-npu's follower, which this one came from, did the
# same, and on an XGS 107w (os-xgs-npu issue 890) a reboot while the sources were still downloading
# took the new kernel with the old module: no ports, and no network to repair it from. So it is also
# armed BEFORE the rebuilds start - `pin_old_kernel <stamp> ahead`, before the loop over the modules -
# and again by the first run of every boot until every module the network needs matches;
# unpin_old_kernel() lets go then. And since 2026-11-06 at every orderly reboot, by the stop hook,
# first and without the lock ("the fall-back alone, at a reboot", below). Armed ahead, its lines are
# notices, not errors - an ordinary kernel update is not a failure - and its mark is ${ARMED}, so the
# page's warning, which reads ${STATE}/pinned, still means that something failed. Either mark is this
# plugin's own, so this never clears a fall-back somebody else set.
#
# THE BUILD KEPT BESIDE THE MODULE COUNTS TOO, as os-xgs-npu's follower counts it: what loads the module
# takes .prev on the kernel its stamp names (docs/registering.md). A host held on kernel.old, whose module
# is rebuilt for a kernel still staged and whose update is then given up, has the build for kernel.old in
# .prev and none for the kernel in /boot.
#
# built_for <kernel> <the module's stamp>: whether either of them is for it, and which, in ${ITS}
built_for() {
	[ -n "$1" ] || return 1
	ITS="this module"
	[ "$1" = "$2" ] && return 0
	ITS="the build kept as ${module##*/}.prev"
	[ -f "${module}.prev" ] && [ "$(/bin/cat "${module}.prev.kernel" 2>/dev/null)" = "$1" ]
}
pin_old_kernel() {
	say=notew mark="${STATE}/pinned" what="${TARGET}"
	if [ "${2:-}" = ahead ]; then
		say=fbnote mark="${ARMED}" what="${TARGET}|${BOOTED}"
	fi
	# the page's Check says what a run would do, and is no error of its own
	[ "${DRY}" = 1 ] && say=log
	# the kernel in /boot now: the one to follow, or with a set still staged the one it replaces
	BOOTV=${TARGET}
	[ "${WHERE}" = "${KERNEL}" ] || BOOTV=$(version_of_kernel_file "${KERNEL}" || true)
	# A KERNEL STILL STAGED is applied before the reboot that follows, and from then on the
	# kernel in /boot now is kernel.old: that is the one a boot can fall back to, and the stop
	# hook arms it at that reboot (PINONLY=1, below). Nothing is armed here, where kernel.old is
	# still the one before. Until 2026-11-06 this judged that one - two kernels back from the
	# staged one - and a rebuild that failed at the upgrade hook said that falling back would not
	# help and that the next boot would load a module built for another kernel, where the stop
	# hook sends that boot to kernel.old, which the module is built for. A module built for
	# neither is judged as before, as os-xgs-npu's follower judges it since the same day. Nor is
	# the stop hook said to send it there across a major release, which it does not (below).
	if [ "${WHERE}" != "${KERNEL}" ] && built_for "${BOOTV}" "$1"; then
		across_major "once the staged kernel is applied, /boot/kernel.old" "${BOOTV}" "${TARGET}" && return 1
		if [ ! -x "${NEXTBOOT}" ]; then
			${say} "  no ${NEXTBOOT}, so the next boot cannot be steered"
			return 1
		fi
		${say} "  once the staged kernel is applied, /boot/kernel.old is the one ${ITS} is built for"
		${say} "  and the stop hook sends the next boot to it at the reboot that follows"
		return 0
	fi
	OLDV=$(version_of_kernel_file "${KERNEL_OLD}" || true)
	if ! built_for "${OLDV}" "$1"; then
		${say} "  the module does not match /boot/kernel.old either; falling back would not help"
		return 1
	fi
	across_major /boot/kernel.old "${OLDV}" "${BOOTV}" "${TARGET}" && return 1
	# NOT OVER THE KERNEL os-xgs-npu HAS CHOSEN FOR THE SYSTEM DISK. On an XGS 87 whose system disk is its
	# eMMC, a kernel with no fchemmc.ko built for it has no disk to boot from. Where kernel.old has none,
	# os-xgs-npu's follower, or the guard it leaves in /boot, sends the next boot to kernel.emmc-good, which
	# keeps its own; sent to kernel.old instead, the host would not come up at all. Its mark says that this
	# is of the boot now: on ZFS the file nextboot(8) writes stays there after the boot it steered.
	was=$(/usr/bin/sed -n 's/^kernel="\(.*\)"$/\1/p' "${NEXTCONF}" 2>/dev/null | /usr/bin/tail -1)
	if [ "${was}" = kernel.emmc-good ] && [ -f "${PROJECT_ARMED}" ]; then
		${say} "  os-xgs-npu has sent the next boot to ${was}, for the driver of the system disk; it is left there"
		return 1
	fi
	if [ ! -x "${NEXTBOOT}" ]; then
		NOTSET=1
		${say} "  no ${NEXTBOOT}, so the next boot cannot be steered"
		return 1
	fi
	if [ "${DRY}" = 1 ]; then
		log "  DRY=1 - would send the next boot to kernel.old"
		return 0
	fi
	if "${NEXTBOOT}" -k kernel.old > /dev/null 2>&1; then
		echo "${what}" > "${mark}"
		if [ "${WHERE}" = "${KERNEL}" ]; then
			${say} "  the next boot will take /boot/kernel.old, which ${ITS} matches"
		else
			# built for the kernel.old of now alone, which is gone once the set is applied
			${say} "  while the staged kernel is not applied, the next boot takes /boot/kernel.old, which ${ITS} matches"
			${say} "  once it is, /boot/kernel.old is the kernel in /boot now, which the module does not match:" \
			    "the next boot will load a module built for another kernel, or none"
		fi
		case "${was}" in
		''|kernel.old) ;;
		*) ${say} "  in place of ${was}, which ${NEXTCONF} named before" ;;
		esac
		[ "${say}" = fbnote ] && fbnote "  until the module matches the kernel to follow, which cancels it"
		return 0
	fi
	NOTSET=1
	fbwarn "  ${NEXTBOOT} -k kernel.old failed"
	return 1
}

# NOT ACROSS A MAJOR RELEASE (2026-11-06). A major upgrade of OPNsense is one of FreeBSD as well -
# 26.1 to 26.7 is 14.3 to 15.1 - and after it /boot/kernel.old is the old release's kernel, while
# /boot/kernel and the userland the upgrade installs are the new one's. FreeBSD supports an older
# userland on a newer kernel, not a newer userland on an older one, so a boot sent to kernel.old
# then trades the module the network needs for a system it does not support. Until 2026-11-06
# nothing here compared the two: 1.0.2 armed it wherever a run reached the fall-back with the module
# still built for the old release, and the stop hook's first look, new that day, would have armed it
# at every orderly reboot of the upgrade. So pin_old_kernel() arms it only where the kernel it would
# boot is of the same major release as the one in /boot and, with a set still staged, as the kernel
# to follow, and otherwise says why not and answers as where falling back would not help.
# os-xgs-npu's follower sets the same fall-back for its own two modules by its own judgement, and
# this one leaves that to it (ONE FALL-BACK FOR THE WHOLE HOST, below).
#
# across_major <the name of the kernel a fall-back would boot> <its version> <version>...: true, and
# said, where one of the versions after it is of another major release; one that cannot be read is
# passed over.
across_major() {
	aw=$1 av=$2
	shift 2
	for v in "$@"; do
		[ -z "${v}" ] || [ "$(major_of "${v}")" = "$(major_of "${av}")" ] && continue
		${say} "  ${aw} is FreeBSD $(release_of "${av}"), of another major release than FreeBSD" \
		    "$(release_of "${v}"); the next boot is not sent to it"
		return 0
	done
	return 1
}

# WHAT A BOOT OF kernel.old STILL GIVES. The marks outlast the kernels they were set for: one more kernel
# installed, and kernel.old is the one before it, which nothing kept here may be built for. old_helps says
# whether a module, or the build kept beside it, is built for the kernel.old of now, and that this is no
# kernel of another major release, as pin_old_kernel() asks before it arms; old_needed, whether any module
# the network needs that is behind the kernel to follow is one of those.
old_helps() (
	module=$1 say=:
	oldv=$(version_of_kernel_file "${KERNEL_OLD}" || true)
	built_for "${oldv}" "$(/bin/cat "${module}.kernel" 2>/dev/null)" &&
	    ! across_major /boot/kernel.old "${oldv}" "${TARGET}"
)
old_needed() {
	[ -n "$(critical_behind | while read -r cb; do old_helps "${cb}" && echo "${cb}"; done)" ]
}

# ONE FALL-BACK FOR THE WHOLE HOST (2026-10-29). nextboot holds one, and os-xgs-npu's follower sets the
# same - `nextboot -k kernel.old` - for octep.ko and npuep.ko. Clearing it because this plugin's own
# module was rebuilt clears os-xgs-npu's too: at a reboot its stop hook (20) runs before this one (21),
# so an octep.ko it could not rebuild, and sent to kernel.old, would meet the new kernel, and an XGS
# come up with no front ports. While either module is installed, stamped for a kernel other than
# the one to follow and helped by a boot of kernel.old, only this plugin's own mark goes, and the
# fall-back stays. One stamped for a kernel that is not kernel.old either is no reason to stay: that boot
# would take a kernel older than the one installed and find the module as little built for it.
#
# It stays as well while os-xgs-npu's own mark says that it has set one in this boot, as os-xgs-npu's removal
# leaves one this plugin has marked. That mark is what tells of fchemmc.ko, the driver of the XGS 87's
# system disk where that is its eMMC: os-xgs-npu alone knows whether the boot needs it, and with its
# fall-back cleared the next boot could find no system disk.
#
# AND NONE BUT THIS ONE. The marks are kept over reboots, and the next boot may have been set to another
# kernel by hand since - nextboot -k with the name of a kernel kept aside, which the module matches. So
# where nextboot(8)'s own file names another than kernel.old, only the marks go.
#
# The other way round is not covered (found in review, 2026-10-30): os-xgs-npu's follower clears
# nextboot when it has rebuilt its own module, whoever armed it. Where a module registered here with
# CRITICAL=yes is still being rebuilt at that moment, its fall-back goes with it, and the mark here
# still says armed, so it is armed again only at the next boot - or, since 2026-11-06, at an orderly
# reboot before it, where the stop hook's PINONLY=1 arms it whatever the mark says, after os-xgs-npu's
# stop hook has run. No published plugin registers such a module beside os-xgs-npu.
: ${PROJECT_MODULES:=/boot/modules/octep.ko /boot/modules/npuep.ko}
unpin_old_kernel() {
	[ -f "${STATE}/pinned" ] || [ -f "${ARMED}" ] || return 0
	for m in ${PROJECT_MODULES}; do
		[ -f "${m}" ] || continue
		s=$(/bin/cat "${m}.kernel" 2>/dev/null || true)
		[ "${s}" = "${TARGET}" ] && continue
		# one with no stamp may be built for kernel.old
		[ -z "${s}" ] || old_helps "${m}" || continue
		if [ "${DRY}" = 1 ]; then
			note "DRY=1 - would leave the fall-back to kernel.old for ${m##*/}, built for ${s:-no kernel}"
			return 0
		fi
		/bin/rm -f "${STATE}/pinned" "${ARMED}"
		log "this plugin needs the fall-back to kernel.old no longer; it stays for ${m##*/}," \
		    "built for ${s:-no kernel}"
		return 0
	done
	if [ -f "${NEXTCONF}" ] && ! /usr/bin/grep -q '^kernel="kernel[.]old"' "${NEXTCONF}"; then
		if [ "${DRY}" = 1 ]; then
			note "DRY=1 - would leave the next boot as somebody else has set it since"
			return 0
		fi
		/bin/rm -f "${STATE}/pinned" "${ARMED}"
		log "the next boot is set to another kernel than kernel.old since this plugin set it; left as it is"
		return 0
	fi
	if [ -f "${PROJECT_ARMED}" ]; then
		if [ "${DRY}" = 1 ]; then
			note "DRY=1 - would leave the fall-back to kernel.old, which os-xgs-npu has set as well"
			return 0
		fi
		/bin/rm -f "${STATE}/pinned" "${ARMED}"
		log "this plugin needs the fall-back to kernel.old no longer; it stays, as os-xgs-npu has set it as well"
		return 0
	fi
	[ "${DRY}" = 1 ] && { note "DRY=1 - would cancel the fall-back to kernel.old this plugin set"; return 0; }
	"${NEXTBOOT}" -D > /dev/null 2>&1 || true
	# nextboot(8) answers 0 for a file it could not remove as well (sbin/reboot/reboot.c), so the file is
	# asked and not the answer. The marks stay with it: the next run tries again.
	if [ -e "${NEXTCONF}" ]; then
		fbwarn "${NEXTBOOT} -D did not remove ${NEXTCONF}, so the next boot still takes /boot/kernel.old"
		return 0
	fi
	/bin/rm -f "${STATE}/pinned" "${ARMED}"
	log "the fall-back to kernel.old this plugin set is cleared; the next boot takes /boot/kernel"
}

# Whether the kernel to follow is the one in /boot: read from there, or from a staged set that the
# update has applied since this run read it. Until 2026-11-06 only the first counted, and a run that
# began while a major upgrade's kernel was still a staged set - a five-minute run's - and rebuilt the
# module the network needs after the set was applied never let the fall-back go, which the stop hook
# arms at the reboot, without the lock, while that run goes on: the next boot would take kernel.old
# with the module rebuilt for /boot/kernel.
in_boot() {
	[ "${WHERE}" = "${KERNEL}" ] || [ "$(version_of_kernel_file "${KERNEL}" || true)" = "${TARGET}" ]
}

# The fall-back for the modules the network needs, chosen as critical_match() chooses them: armed
# once, by the first of them that is built for another kernel than ${TARGET} and that kernel.old
# matches. The loop that armed it ahead of the rebuilds until 2026-11-06 (below), shared since with
# PINONLY=1, whose answer its status is: 0 armed, 3 none of them needs it, 1 one does and it could
# not be armed.
fall_back() {
	fb=3
	for conf in "${CONFD}"/*.conf; do
		[ -f "${conf}" ] && [ "$(val CRITICAL "${conf}")" = yes ] || continue
		module=$(val MODULE "${conf}")
		[ -n "${module}" ] && [ -f "${module}" ] && [ -n "$(val SOURCES "${conf}")" ] || continue
		case "${module##*/}" in
		octep.ko|npuep.ko) [ -f "${PROJECT}" ] && continue ;;
		esac
		stamp=$(/bin/cat "${module}.kernel" 2>/dev/null || true)
		[ "${stamp}" = "${TARGET}" ] && continue
		fbnote "$(/usr/bin/basename "${conf}" .conf): the network needs it, and it is built for another kernel"
		pin_old_kernel "${stamp}" ahead && return 0
		fb=1
	done
	return "${fb}"
}

# ---------------------------------------------------------------- the fall-back alone, at a reboot

# PINONLY=1 arms the fall-back, or lets go of the one this plugin set where nothing needs it, or where
# kernel.old is no help any more, and does nothing else: no lock, no sources, no build, no record for the
# page. The stop hook runs it at every orderly reboot, before a whole run and after one cut off, and says
# what it answers.
#
# Until 2026-11-06 only the run holding the lock could arm it, and only one that found the kernel to
# follow already in /boot ("the fall-back, ahead of the rebuilds", below). A major upgrade over a slow
# line fell between the two: a run that started while the kernel was still a staged set - a
# five-minute run's, in the middle of the upgrade - arms nothing, and it could still be fetching
# sources at the reboot. The stop hook's run waited for its lock until the time limit cut it off,
# before it reached the fall-back, and the next boot took the new kernel with a module built for the
# old one.
#
# No lock, because nothing here needs one: it writes no module, and what it changes - nextboot and
# ${ARMED} - pin_old_kernel() changes only for a module built for kernel.old, itself or the build kept
# beside it, and unpin_old_kernel() only where kernel.old is that of none of them, or where every module
# the network needs is built for /boot/kernel, the finding on which a run holding the lock lets it go
# too. If that run installs a rebuilt module and lets the fall-back go just as this arms it, the next
# boot takes kernel.old with the module rebuilt for /boot/kernel, and the one it replaced kept beside it
# as .prev, with its stamp, for whatever loads the module to take instead (docs/registering.md): one
# kernel behind, as the fall-back always is.
#
# Where modules are registered and none of them needs it, a fall-back this plugin set goes
# (2026-11-06), as unpin_old_kernel() lets it go - never os-xgs-npu's. Until then it stayed where the
# module had been rebuilt by a run that did not let it go, or just as this armed it, and the stop
# hook could say that every module the network needs was built for /boot/kernel of a next boot that
# took kernel.old.
#
# And where one of them needs it and kernel.old is no help (2026-12-24): what this plugin set was for the
# kernel.old of before. A host kept on kernel.old through one kernel its module was not rebuilt for, and then
# given a second, has the first in kernel.old, which no module matches; it stayed armed, and the next boot took
# that one instead of the kernel just installed - after a major upgrade the old release's. It is left only
# where nextboot(8) itself failed, or is not there - that says nothing of what is armed - and where
# os-xgs-npu needs it (ONE FALL-BACK FOR THE WHOLE HOST, above).
#
# /boot/kernel and not a staged set, because the question is what the loader boots: with a kernel
# still staged, /boot/kernel is the one running and kernel.old the one before it. And armed whatever
# ${ARMED} says: os-xgs-npu's stop hook (20) runs before this one (21), and its follower clears
# nextboot once it has rebuilt its own module, whoever armed it (ONE FALL-BACK FOR THE WHOLE HOST).
#
# The answer is the exit status, so that the stop hook says only what is so: 0 the next boot is sent
# to kernel.old; 3 nothing needs it - every module the network needs that this plugin follows is
# built for /boot/kernel, or none is registered; 1 one is not, and the next boot could not be sent to
# kernel.old, for the reason in the lines before - or /boot/kernel cannot be read, or the plugin is
# switched off in its settings. 3 and not 2 since 2026-11-06: sh exits with 2 on an error of its
# own - a variable that is not set, under set -u, or a syntax error - and the stop hook read such an
# error as every module the network needs built for /boot/kernel.
if [ "${PINONLY}" = 1 ]; then
	TARGET=$(version_of_kernel_file "${KERNEL}" || true)
	WHERE="${KERNEL}"
	if [ -z "${TARGET}" ]; then
		warn "cannot read a kernel version from ${KERNEL}, so the next boot is left as it is"
		exit 1
	fi
	NOTSET=
	fall_back
	fb=$?
	[ "${fb}" = 0 ] || [ -n "${NOTSET}" ] || unpin_old_kernel
	exit "${fb}"
fi

# Nothing is registered any more: the run came this far for the fall-back alone. One it could not let go
# is said once a boot, and tried again by each run.
if [ "${NONE}" = 1 ] && [ "${DRY}" != 1 ]; then
	[ "$(/bin/cat "${SAID}" 2>/dev/null)" = "${SAYING}" ] || quiet=0
	unpin_old_kernel
	said
	exit 0
fi

# ---------------------------------------------------------------- the sources, once a run

# AN HOUR BETWEEN FETCHES THAT FAIL, for the five-minute tick (2026-10-29). When a fetch failed - a
# full disk, a download cut short, sources that were not what was expected - the next tick fetched
# the whole tree again, about 350 MB, and so on every five minutes for as long as the cause stayed.
# A failed fetch is kept in ${STATE}/fetch-failed with the commit and the boot it was for, and a tick
# in the same boot, for the same commit, within the hour, builds only from sources already on the
# machine. The upgrade and stop hooks and Follow now always fetch - they are the moments that count -
# and a reboot lets the next tick fetch at once: a host that came up on kernel.old has its network.
FAILED_AT=
held() {
	[ "${TICK}" = 1 ] && [ -f "${STATE}/fetch-failed" ] || return 1
	read -r fsha fat fboot < "${STATE}/fetch-failed" || [ -n "${fsha:-}" ] || return 1
	case "${fat:-}" in ''|*[!0-9]*) return 1 ;; esac
	[ "${fsha}" = "$1" ] && [ "${fboot:-}" = "${BOOTED}" ] &&
	    [ $(( $(/bin/date +%s) - fat )) -lt 3600 ] || return 1
	FAILED_AT=$(/bin/date -r "${fat}" '+%H:%M' 2>/dev/null)
	return 0
}

SYSDIR=
sources() {
	[ -n "${SYSDIR}" ] && return 0
	if [ ! -f "${FETCH}" ]; then
		warn "  no ${FETCH}, so no kernel sources"
		return 1
	fi
	nonet=${NOFETCH}
	if [ "${nonet}" != 1 ] && held "${TSHA}"; then
		nonet=1
		warn "  the sources of ${TSHA} could not be fetched at ${FAILED_AT:-the last try};" \
		    "the five-minute run fetches them again an hour after that - the hooks and Follow now at once"
	fi
	if [ "${nonet}" = 1 ]; then
		FETCHLOG=$(NONET=1 SRCPOOL="${SRCPOOL}" /bin/sh "${FETCH}" "${TARGET}" 2>&1)
	else
		FETCHLOG=$(SRCPOOL="${SRCPOOL}" /bin/sh "${FETCH}" "${TARGET}" 2>&1)
	fi
	SYSDIR=$(echo "${FETCHLOG}" | /usr/bin/sed -n 's/^[[:space:]]*SYSDIR=\([^[:space:]]*\).*/\1/p' | /usr/bin/tail -1)
	if [ -z "${SYSDIR}" ] || [ ! -f "${SYSDIR}/sys/param.h" ]; then
		SYSDIR=
		# kept only where this run was let fetch: one that was held, or told not to, tried nothing new
		[ "${nonet}" = 1 ] || echo "${TSHA} $(/bin/date +%s) ${BOOTED}" > "${STATE}/fetch-failed"
		warn "  could not get kernel sources for ${TARGET}"
		echo "${FETCHLOG}" | /usr/bin/tail -6 | while read -r l; do warn "    ${l}"; done
		return 1
	fi
	/bin/rm -f "${STATE}/fetch-failed"
	log "  building against ${SYSDIR}"
}

# ---------------------------------------------------------------- one module

# From nothing, every time: the build directory is emptied and refilled from the pristine sources, so
# nothing a build for another kernel left behind - kmod.mk's machine link above all, which it never
# re-points - can reach this one. And the build is checked to have compiled every source file, with its
# machine headers from this kernel's tree, because "make exited 0" is not enough (os-xgs-npu learned
# this on 2026-10-02: a module stamped for one kernel, built on another's machine headers).
build() {
	name=$1 module=$2 src=$3
	kmod=$(/usr/bin/basename "${module}" .ko)
	root="${STATE}/build/${name}"
	blog="${STATE}/${name}.build.log"
	if [ ! -f "${src}/Makefile" ]; then
		warn "  no Makefile in ${src}"
		return 1
	fi
	/bin/rm -rf "${root}" && /bin/mkdir -p "${root}" || return 1
	/bin/cp "${src}"/Makefile "${root}/" && /bin/cp "${src}"/*.c "${root}/" 2>/dev/null
	/bin/cp "${src}"/*.h "${root}/" 2>/dev/null
	if ! ( cd "${root}" && /usr/bin/make SYSDIR="${SYSDIR}" ) > "${blog}" 2>&1; then
		warn "  the build failed; the whole log is ${blog}"
		/usr/bin/grep -E ' error:|Error [0-9]' "${blog}" | /usr/bin/head -5 | while read -r l; do warn "    ${l}"; done
		return 1
	fi
	if [ ! -f "${root}/${kmod}.ko" ]; then
		warn "  the build reported success but produced no ${kmod}.ko"
		return 1
	fi
	nsrc=$(/bin/ls "${root}"/*.c | /usr/bin/wc -l | /usr/bin/tr -d ' ')
	nobj=$(/bin/ls "${root}"/*.o 2>/dev/null | /usr/bin/wc -l | /usr/bin/tr -d ' ')
	if [ "${nobj}" -lt "${nsrc}" ]; then
		warn "  only ${nobj} of ${nsrc} sources were compiled; a partial build is not installed"
		return 1
	fi
	mlink=$(/usr/bin/readlink "${root}/machine" 2>/dev/null || true)
	case "${mlink}" in
	"${SYSDIR}"/*) ;;
	*)
		warn "  the machine headers came from ${mlink:-nowhere}, not from ${SYSDIR}; not installed"
		return 1
		;;
	esac
	log "  built $(/usr/bin/stat -f%z "${root}/${kmod}.ko") bytes from ${nsrc} sources"
	return 0
}

# NO MODULE UNDER ANOTHER KERNEL'S STAMP. A module and its stamp are two files, and no rename moves two. What
# loads the module goes by the stamp, so one that names the kernel before, beside the build for the next,
# has that build loaded on the wrong kernel. So the new stamp is written first and read back; then the stamp
# in place, where it is another kernel's, gives way to VOID, which is no kernel's; then the module moves, and
# its own stamp last. Cut off between two of these - by the stop hook's time limit, a power cut - what is
# there is refused on every kernel, and .prev is taken on its own (docs/registering.md). os-xgs-npu's
# follower does the same for its own modules.
VOID="none: another build was being put in place"

# One line into a file, read back: on a full disk the file is there, cut short or empty
put_line() {
	{ printf '%s\n' "$2" > "$1"; } 2>/dev/null && [ "$(/bin/cat "$1" 2>/dev/null)" = "$2" ]
}

# Whether the build kept as .prev is worth more than the one with this stamp: it is for a kernel this host
# has, in /boot or running, and that one is for none, as after an update given up once the module was built
# for its kernel.
prev_first() {
	pv=$(/bin/cat "${module}.prev.kernel" 2>/dev/null)
	[ -n "${pv}" ] && [ -f "${module}.prev" ] || return 1
	has=$(version_of_kernel_file "${KERNEL}"; version_of_kernel_file "${KERNEL_OLD}"; printf '%s\n' "${RUNNING}")
	printf '%s\n' "${has}" | /usr/bin/grep -qxF -e "${pv}" &&
	    ! printf '%s\n' "${has}" | /usr/bin/grep -qxF -e "$1"
}

void_stamp() {
	[ -f "${module}" ] && [ "${stamp}" != "${TARGET}" ] || return 0
	put_line "${module}.kernel.void" "${VOID}" && /bin/mv "${module}.kernel.void" "${module}.kernel"
}

# 0 where the new build is in place with its stamp, 1 where the one before is still there, and 2 where the
# new one is there and its stamp is not
install_module() {
	name=$1 module=$2 stamp=$3
	kmod=$(/usr/bin/basename "${module}" .ko)
	# The module being replaced is kept, with its stamp, when it is for another kernel: a host that
	# boots the old kernel again needs it. A rebuild for the same kernel leaves .prev alone. It is copied
	# beside the one kept before and moved over it, so a full disk leaves that one whole.
	if [ -n "${stamp}" ] && [ "${stamp}" != "${TARGET}" ] && [ "${stamp}" != "${VOID}" ] && [ -f "${module}" ]; then
		if prev_first "${stamp}"; then
			log "  ${module}.prev stays as it is, built for ${pv}: the module replaced is built for no kernel here"
		elif /bin/cp -p "${module}" "${module}.prev.new" 2>/dev/null && /bin/rm -f "${module}.prev.kernel" &&
		    /bin/mv "${module}.prev.new" "${module}.prev" && put_line "${module}.prev.kernel" "${stamp}"; then
			log "  kept the previous module as ${module}.prev, stamped ${stamp}"
		else
			/bin/rm -f "${module}.prev.new"
			warn "  could not keep the previous module as ${module}.prev"
		fi
	fi
	/bin/mkdir -p "$(/usr/bin/dirname "${module}")"
	if ! /bin/cp "${STATE}/build/${name}/${kmod}.ko" "${module}.new"; then
		/bin/rm -f "${module}.new"
		warn "  could not write ${module}.new; ${module} is untouched"
		return 1
	fi
	if ! put_line "${module}.kernel.new" "${TARGET}" || ! void_stamp; then
		/bin/rm -f "${module}.new" "${module}.kernel.new" "${module}.kernel.void"
		warn "  could not write the stamp of the new build; ${module} is untouched"
		return 1
	fi
	if ! /bin/mv "${module}.new" "${module}"; then
		/bin/rm -f "${module}.new"
		if [ -z "${stamp}" ]; then
			/bin/rm -f "${module}.kernel" "${module}.kernel.new"
		elif put_line "${module}.kernel.new" "${stamp}"; then
			/bin/mv "${module}.kernel.new" "${module}.kernel"
		fi
		warn "  could not move ${module}.new into place; ${module} is untouched"
		return 1
	fi
	if ! /bin/mv "${module}.kernel.new" "${module}.kernel" && [ "${stamp}" != "${TARGET}" ]; then
		warn "  ${module} is the build for the kernel to follow, and its stamp could not be put beside it"
		return 2
	fi
	/bin/chmod 0555 "${module}" 2>/dev/null || true
	/bin/chmod 0444 "${module}.kernel" 2>/dev/null || true
	log "  installed ${module}, stamped for the kernel the next boot will use"
}

# ---------------------------------------------------------------- the fall-back, ahead of the rebuilds

# Before the loop, because the sources are fetched once a run, for whichever module needs them first
# (2026-10-30, found in review: armed inside the loop, a module the network needs that sorted after
# one it does not was armed only after that one's fetch). Every module the network needs counts, ONLY=
# or not: one that does not match the kernel on disk wants the fall-back whatever this run was asked
# to build. Installed modules only - a first build has no kernel to fall back to - and only once the
# kernel to follow is in /boot: while it is a set still staged, kernel.old is the kernel before the
# one running. Once a boot, for the kernel to follow; never on a DRY run. A run that started while
# the kernel was still staged never arms it here, and it can still hold the lock at the reboot, so the
# stop hook arms it first, without the lock ("the fall-back alone, at a reboot", above). fall_back()
# is the loop that was here.
if [ "${DRY}" != 1 ] && [ "${WHERE}" = "${KERNEL}" ] &&
    [ "$(/bin/cat "${ARMED}" 2>/dev/null)" != "${TARGET}|${BOOTED}" ]; then
	fall_back || true
fi

FAILED=0
ALLMATCH=1
DETACHED=0
for conf in "${CONFD}"/*.conf; do
	[ -f "${conf}" ] || continue
	name=$(/usr/bin/basename "${conf}" .conf)
	[ -z "${ONLY}" ] || [ "${ONLY}" = "${name}" ] || continue
	module=$(val MODULE "${conf}")
	src=$(val SOURCES "${conf}")
	critical=$(val CRITICAL "${conf}")
	note "${name}: ${module:-<no MODULE>}"
	if [ -z "${module}" ] || [ -z "${src}" ]; then
		notew "  ${conf} names no MODULE or no SOURCES; skipped"
		record "${name}" failed "the registration names no MODULE or no SOURCES"
		continue
	fi
	case "$(/usr/bin/basename "${module}")" in
	octep.ko|npuep.ko)
		if [ -f "${PROJECT}" ]; then
			note "  followed by os-xgs-npu's own follower here; left to it"
			record "${name}" skipped "followed by os-xgs-npu's own follower"
			continue
		fi
		;;
	esac
	stamp=$(/bin/cat "${module}.kernel" 2>/dev/null || true)
	note "  stamp: ${stamp:-<none>}"
	if [ ! -f "${module}" ] && [ "${FORCE}" != 1 ]; then
		note "  not installed; nothing to follow"
		record "${name}" skipped "not installed"
		continue
	fi
	# FORCE=1 rebuilds one that matches; where nothing is built, it still matches
	if [ "${stamp}" = "${TARGET}" ] && { [ "${FORCE}" != 1 ] || [ -n "${WHYNOT}" ]; }; then
		note "  matches the kernel to follow"
		[ "${FORCE}" != 1 ] || note "  not rebuilt, although FORCE=1 asks for it: ${WHYNOT}"
		record "${name}" ok "matches the kernel to follow"
		attached=$(val ATTACHED "${conf}")
		if [ -n "${attached}" ] && [ -z "$(${SYSCTL} -n "${attached}" 2>/dev/null)" ]; then
			DETACHED=1
		fi
		continue
	fi
	ALLMATCH=0
	if [ -n "${WHYNOT}" ]; then
		if [ "${DRY}" = 1 ]; then
			log "  DRY=1 - would not rebuild it: ${WHYNOT}"
			[ "${critical}" != yes ] || pin_old_kernel "${stamp}" ||
			    log "  the next boot will load a module built for another kernel, or none"
			continue
		fi
		FAILED=1
		notew "  not rebuilt: ${WHYNOT}; ${module} is untouched and still matches ${stamp:-<nothing>}"
		if [ "${critical}" = yes ]; then
			pin_old_kernel "${stamp}" || notew "  the next boot will load a module built for another kernel, or none"
		fi
		record "${name}" failed "not rebuilt: ${WHYNOT}"
		continue
	fi
	if [ "${DRY}" = 1 ]; then
		log "  DRY=1 - would rebuild it for the kernel to follow"
		continue
	fi
	rc=1
	if sources && build "${name}" "${module}" "${src}"; then
		install_module "${name}" "${module}" "${stamp}"
		rc=$?
	fi
	if [ "${rc}" = 0 ]; then
		record "${name}" built "rebuilt for the kernel to follow"
		# The fall-back goes as soon as the last module the network needs matches, not after the
		# rest of the run: a time limit reached in a later module's build would otherwise keep it.
		# Once the kernel it was built for is the one in /boot (in_boot, 2026-11-06).
		if [ "${critical}" = yes ] && in_boot && critical_match; then
			unpin_old_kernel
		fi
		continue
	fi
	FAILED=1
	stamp=$(/bin/cat "${module}.kernel" 2>/dev/null || true)
	[ "${rc}" = 2 ] || warn "  ${module} is untouched and still matches ${stamp:-<nothing>}"
	if [ "${critical}" = yes ]; then
		pin_old_kernel "${stamp}" || warn "  the next boot will load a module built for another kernel, or none"
	fi
	record "${name}" failed "could not be rebuilt for the kernel to follow; see ${STATE}/${name}.build.log"
done

# Every module the network needs matches the kernel on disk now, or kernel.old has no build of the ones
# that do not (old_needed), as PINONLY=1 judges it at a reboot: a fall-back this plugin set is no
# longer needed, or no help any more, and the page would go on saying that the next boot takes a kernel
# the module matches. Only once the kernel to follow is /boot/kernel itself, not a set still waiting:
# read from /boot, or since 2026-11-06 a staged set the update has applied during the run (in_boot).
# Decided by those modules alone since 2026-10-30; a DRY run, which builds nothing,
# still says what a run that succeeds would do. With nothing registered a whole run never comes here
# (A FALL-BACK LEFT, above), and a DRY one says it at its end. Where nothing is built (WHYNOT)
# a run would leave the modules as they are now, so only what they are now lets the fall-back go.
if [ "${NONE}" = 0 ] && in_boot; then
	if { [ "${DRY}" = 1 ] && [ -z "${WHYNOT}" ]; } || ! old_needed; then
		unpin_old_kernel
	fi
fi

# ---------------------------------------------------------------- the sources of kernels gone by

# Once the new kernel has proven itself - it is the one running, every module followed matches it and
# is attached where its registration names a sysctl, and the boot is SETTLE old (a day by default;
# os-xgs-npu's condition since 2026-10-21) - the sources of other kernels go: this plugin's pool
# always, the extracted trees in /usr/src-* only where os-xgs-npu is not installed (its follower prunes
# them by the same rule there). The running kernel's own sources always stay.
prune() {
	[ "${PRUNE}" = 1 ] && [ "${DRY}" != 1 ] && [ "${FAILED}" = 0 ] && [ "${ALLMATCH}" = 1 ] &&
	    [ "${DETACHED}" = 0 ] || return 0
	[ "${RUNNING}" = "${TARGET}" ] || return 0
	booted=$(${SYSCTL} -n kern.boottime 2>/dev/null | /usr/bin/sed -n 's/^{ sec = \([0-9]*\),.*/\1/p')
	[ -n "${booted}" ] && [ $(( $(/bin/date +%s) - booted )) -ge "${SETTLE}" ] || return 0
	# of a kernel built from a changed tree, "...-c962f76493b6-dirty", the commit is kept beside that word
	also=$(printf '%s\n' "${TARGET}" | /usr/bin/tr ' ' '\n' |
	    /usr/bin/sed -n 's:^stable/[^ ]*-\([0-9a-f]\{7,\}\)-[^ -]*$:\1:p' | /usr/bin/head -1)
	keep=${TSHA:-${also}}
	[ -n "${keep}" ] || return 0
	: "${also:=${keep}}"
	for archive in "${SRCPOOL}"/*.tar.gz "${SRCPOOL}"/*.tgz; do
		[ -f "${archive}" ] || continue
		case "${archive##*/}" in *"${keep}"*|*"${also}"*) continue ;; esac
		/bin/rm -f "${archive}" && log "removed ${archive}: an archive of a kernel no longer run"
	done
	[ -f "${PROJECT}" ] && return 0
	for tree in "${SRCROOT}"/src-*-*; do
		printf '%s\n' "${tree##*/}" | /usr/bin/grep -Eq '^src-[0-9][0-9.]*-[0-9a-f]{7,40}$' || continue
		[ -f "${tree}/sys/sys/param.h" ] || continue
		case "${tree}" in *"-${keep}"|*"-${also}") continue ;; esac
		/bin/rm -rf "${tree}" && log "removed ${tree}: the sources of a kernel this host no longer runs"
	done
	# A tree half written, under a name the loop above does not take: what a fetch killed before its
	# trap could run leaves (2026-10-29). An hour old at least, so that a fetch started by hand a
	# minute ago keeps its own.
	for part in "${SRCROOT}"/src-*-*.partial; do
		[ -d "${part}" ] || continue
		printf '%s\n' "${part##*/}" | /usr/bin/grep -Eq '^src-[0-9][0-9.]*-[0-9a-f]{7,40}\.partial$' || continue
		[ -n "$(/usr/bin/find "${part}" -maxdepth 0 -mmin +60 2>/dev/null)" ] || continue
		/bin/rm -rf "${part}" && log "removed ${part}: a tree a fetch left half written"
	done
}
prune

# not after a run for ONLY one of them, which says nothing of the others
[ "${WORK}" = 1 ] || [ -n "${ONLY}" ] || said

# What follows os-xgs-npu's modules, on a DRY run (2026-11-30): where its own follower is installed
# it follows octep.ko and npuep.ko, and this plugin leaves them to it (BESIDE os-xgs-npu, above), so
# the Check says of each what status.py shows - its stamp against the kernel to follow - and that it
# is left to that follower. Only what the stamp says: whether that follower rebuilds it before the
# reboot, or sends the boot to kernel.old, is its own judgement - not across a major release, not
# for a module built for neither kernel, not where the system disk would have no driver - and this
# does not read it. Said on the screen only, as the rest of a DRY run where nothing is registered.
project_said() {
	[ -f "${PROJECT}" ] || return 0
	for pm in ${PROJECT_MODULES}; do
		[ -f "${pm}" ] || continue
		ps=$(/bin/cat "${pm}.kernel" 2>/dev/null || true)
		echo "${pm##*/}: ${pm}, followed by os-xgs-npu's own follower here"
		echo "  stamp: ${ps:-<none>}"
		if [ "${ps}" = "${TARGET}" ]; then
			echo "  matches the kernel to follow"
		elif [ -n "${ps}" ]; then
			echo "  stamped for another kernel than the one to follow; left to os-xgs-npu's follower"
		else
			echo "  no stamp beside it, so the kernel it is built for is not known here;" \
			    "left to os-xgs-npu's follower"
		fi
	done
}
if [ "${DRY}" = 1 ]; then
	if [ "${NONE}" = 1 ]; then
		echo "no module is registered with this plugin (${CONFD} holds no .conf)"
		unpin_old_kernel
	fi
	project_said
fi
[ "${DRY}" = 1 ] && note "DRY=1 - nothing changed"
exit "${FAILED}"
