#!/usr/bin/env python3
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
"""follow.sh and the stop hook away from a firewall: a made-up /boot, kernelfollow.d and state in a
temporary directory, through the variables follow.sh already reads, with nextboot, sysctl, uname and the
fetcher stand-ins there, and lockf, logger, make and stat stand-ins in copies of the two scripts. lockf
is util-linux flock(1), so a lock another process holds is held, as on a firewall.

What PINONLY=1 arms, and answers, while another run holds the lock; what a rebuild that fails says of
the fall-back to kernel.old while the new kernel is still a staged set; and the stop hook at a reboot
after a kernel update - the fall-back armed while another run holds the lock, armed again where it was
cleared during the wait, and kernel.old said only where it is armed (2026-11-06; until then the stop
hook said it whether anything had armed it or not).

And since the same day: the fall-back let go by a run that began while the kernel was a staged set,
once it has rebuilt the module the network needs for that kernel, applied since, and by PINONLY=1
where none needs it; an error of the shell in PINONLY=1 not read as "none needs it"; and kernel.old of
another FreeBSD major release never armed.

And since 2026-11-17, what the page and XGS: Updates read: the time follow.sh last built a module, kept
in its record through the runs after it while the record is of that module, and status.py's who follows
each module, what that follower last did and when it last built it - os-xgs-npu's from its own
follower's record. status.py is loaded with its paths moved into the same temporary directory, and
date(1) answers +%s with the time a test gives it.

And a kernel whose version names no stable/ branch or no commit: nothing fetched, built or stamped for it
- unless its owner keeps its sources on the host, as for one built from a changed tree (Kept) - and the next boot sent to kernel.old for a module the network needs, by a whole run and by PINONLY=1; what
is left alone logged once a boot, and said by Check; such a kernel only staged, and the one in /boot, which
it would leave as kernel.old, followed where a module is behind it; and the next kernel that names both
followed at once, whatever the self-check's record says of this one (Unfit).

And the settings, which a run takes from a config.xml that has its end: one that OPNsense is saving is waited
for (Settings).

And the build kept beside a module as .prev, which counts for kernel.old as the module does; and the next
boot set to another kernel by somebody else, which is left as it is when the fall-back is let go, and sent to
kernel.old while a module the network needs matches that one (PinOnly).

And what a fall-back is let go for, and left for: os-xgs-npu's modules where kernel.old has a build of them,
its own mark, a nextboot(8) that leaves its file (PinOnly), and one more kernel installed, after which
kernel.old has a build of nothing (WholeRun); and a module and its stamp put in place together or not at all
(Install).

    python3 tools/test-follow.py
"""
import contextlib
import fcntl
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FOLLOW = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'kernelfollow', 'follow.sh')
STOP = os.path.join(HERE, '..', 'src', 'etc', 'rc.syshook.d', 'stop', '21-kernelfollow')
STATUS = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'kernelfollow', 'status.py')
SAFEMODE = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'kernelfollow', 'safemode.py')
FETCHER = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'kernelfollow', 'fetch-sources.sh')

# After an update: NEXT in /boot/kernel, the kernel the next boot takes; OLD the one running, now in
# /boot/kernel.old; OLDER the one before both.
NEXT = 'FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6 SMP'
OLD = 'FreeBSD 15.1-RELEASE-p4 stable/26.7-n284159-abbbe67a45e7 SMP'
OLDER = 'FreeBSD 15.1-RELEASE-p2 stable/26.7-n284102-0f1e2d3c4b5a SMP'
# The kernels of the release before, as a major upgrade - 26.1 to 26.7 - leaves them in /boot
OLD14 = 'FreeBSD 14.3-RELEASE-p16 stable/26.1-n273411-4b9e2d1c7a03 SMP'
OLDER14 = 'FreeBSD 14.3-RELEASE-p10 stable/26.1-n273287-9d8c7b6a5e4f SMP'
# Kernels no sources can be named for: another word for the branch, and a branch with no commit
NOBRANCH = 'FreeBSD 15.1-RELEASE-p9 releng/26.7-n284400-0123456789ab SMP'
NOCOMMIT = 'FreeBSD 15.1-RELEASE-p9 stable/26.7 SMP'
# one its owner built from a changed tree, whose sources are where the owner keeps them
CHANGED = 'FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6-dirty SMP'
# and the kernel an update brings after one of them
AFTER = 'FreeBSD 15.1-RELEASE-p10 stable/26.7-n284455-d41d8cd98f00 SMP'
BOOTED = '1762400000'

# Everything follow.sh and the hook take from the environment: none of it is inherited from the one
# the test runs in.
THEIRS = ('LOCK', 'PINONLY', 'KF_LOCKED', 'PREFIX', 'CONFD', 'STATE', 'FETCH', 'SRCPOOL', 'SRCROOT',
          'KERNEL', 'KERNEL_OLD', 'NEXTBOOT', 'NEXTCONF', 'ARMED', 'WORKPREFIX', 'PENDINGDIR', 'PENDING_KERNEL',
          'CONF', 'PROJECT', 'PROJECT_ARMED', 'PROJECT_MODULES', 'SYSCTL', 'UNAME', 'DRY', 'FORCE', 'NOFETCH', 'ONLY',
          'ANYWAY', 'TICK', 'ENABLED', 'ALLOWFETCH', 'PRUNE', 'SETTLE', 'SAID', 'FOLLOW', 'LIMIT',
          'SELFCHECK_RECORD')


class Follower(unittest.TestCase):
    """A host after a kernel update and before its reboot, in a temporary directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='kernelfollow-test-')
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for d in ('boot/kernel', 'boot/kernel.old', 'boot/modules', 'confd', 'state', 'share', 'run'):
            os.makedirs(self.path(d))
        self.kernel('boot/kernel/kernel', NEXT)
        self.kernel('boot/kernel.old/kernel', OLD)
        # lockf [-s] [-t seconds] [-k] file command..., as follow.sh gives it: 75 when it waited its
        # seconds out, as lockf answers
        self.lockf = self.stub('lockf', self.record('lockf.calls') +
                               'while :; do\n\tcase $1 in\n\t-k|-s) shift ;;\n\t-t) t=$2; shift 2 ;;\n'
                               '\t*) break ;;\n\tesac\ndone\nf=$1; shift\n'
                               'exec flock -E 75 ${t:+-w "$t"} "$f" "$@"')
        self.logger = self.stub('logger', self.record('log'))
        # the one setting nextboot(8) holds for the next boot, as /boot/nextboot.conf holds it
        conf = self.path('nextboot.conf')
        self.nextboot = self.stub('nextboot', self.record('nextboot.calls') +
                                  'case $1 in\n-k) echo "kernel=\\"$2\\"" > \'%s\' ;;\n'
                                  '-D) rm -f \'%s\' ;;\nesac' % (conf, conf))
        self.sysctl = self.stub('sysctl', 'case "$*" in\n*kern.boottime*) echo "{ sec = %s, usec = 0 }" ;;\n'
                                          '*) exit 1 ;;\nesac' % BOOTED)
        self.uname = self.stub('uname', 'echo "%s"' % OLD)
        # a module's Makefile names its KMOD, and SLOW the seconds its build takes
        self.make = self.stub('make', self.record('make.calls') +
                              'for a; do case $a in SYSDIR=*) sysdir=${a#SYSDIR=} ;; esac; done\n'
                              'kmod=$(sed -n "s/^KMOD=//p" Makefile)\nslow=$(sed -n "s/^SLOW=//p" Makefile)\n'
                              '[ -z "${slow}" ] || sleep "${slow}"\n'
                              'for c in *.c; do : > "${c%.c}.o"; done\n'
                              'echo "${kmod}" > "${kmod}.ko"\nln -s "${sysdir}/amd64/include" machine')
        self.stat = self.stub('stat', 'for a; do f=$a; done\nwc -c < "$f" | tr -d " "')
        # date +%s answers the time at() gave, where a test gave one; everything else is date's own
        now = self.path('now')
        self.date = self.stub('date', 'if [ "$1" = +%%s ] && [ -f \'%s\' ]; then cat \'%s\'\n'
                                      'else exec /bin/date "$@"; fi' % (now, now))
        self.fetch(works=False)
        self.copies = {}

    # ---------------------------------------------------------------- the made-up host

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)

    def read(self, name):
        try:
            with open(self.path(name), encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            return ''

    def lines(self, name):
        return self.read(name).splitlines()

    def kernel(self, name, version):
        """a kernel binary as strings(1) reads it"""
        self.write(name, '\0\0' + version + '\n\0')

    def record(self, into):
        return "printf '%%s\\n' \"$*\" >> '%s'\n" % self.path(into)

    def stub(self, name, body):
        self.write('bin/' + name, '#!/bin/sh\n%s\n' % body)
        os.chmod(self.path('bin/' + name), 0o755)
        return self.path('bin/' + name)

    def fetch(self, works, seconds=0):
        """fetch-sources.sh: the sources of the kernel it is given, or none; where they are, after the
        seconds a download over a slow line takes. Asked whether any are kept here (LOOK=1): none"""
        tree = self.path('usr/src-26.7-c962f76493b6')
        if works:
            self.write(tree + '/sys/sys/param.h', '/* made up */\n')
            self.stub('fetch-sources.sh', '[ "${LOOK:-0}" != 1 ] || exit 1\n' + self.record('fetch.calls') +
                      ('sleep %d\n' % seconds if seconds else '') + 'echo "SYSDIR=%s/sys"' % tree)
        else:
            self.stub('fetch-sources.sh', self.record('fetch.calls') +
                      'echo "no sources for $1 here, and nothing to fetch them from"; exit 1')

    def register(self, name, stamp, critical=True, sources=True, slow=0):
        """kernelfollow.d/<name>.conf, its sources, and its module installed and stamped - not
        installed where stamp is None"""
        module = self.path('boot/modules/%s.ko' % name)
        src = self.path('share/' + name)
        self.write(src + '/Makefile',
                   'KMOD=%s\nSRCS=%s.c\n' % (name, name) + ('SLOW=%d\n' % slow if slow else ''))
        self.write(src + '/%s.c' % name, '/* %s */\n' % name)
        conf = ['MODULE=' + module] + (['SOURCES=' + src] if sources else [])
        conf.append('CRITICAL=' + ('yes' if critical else 'no'))
        self.write('confd/%s.conf' % name, '\n'.join(conf) + '\n')
        if stamp is not None:
            self.write(module, 'ELF %s\n' % name)
            self.write(module + '.kernel', stamp + '\n')

    def hold_lock(self):
        """follow.sh's lock, held by another process - this one - until the test ends"""
        fd = os.open(self.path('run/kernelfollow.lock'), os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.addCleanup(os.close, fd)

    def stage(self, version):
        """the kernel an update has fetched and not applied yet, as opnsense-update leaves it"""
        self.kernel('staged-kernel', version)
        os.makedirs(self.path('update/.sets.pending'))
        with tarfile.open(self.path('update/.sets.pending/kernel-26.7-amd64.txz'), 'w:xz') as t:
            t.add(self.path('staged-kernel'), arcname='boot/kernel/kernel')
        self.write('update/.kernel.pending', '26.7\n')
        self.staged = version

    def apply(self):
        """the update applies the staged kernel: the one in /boot/kernel becomes kernel.old"""
        os.replace(self.path('boot/kernel/kernel'), self.path('boot/kernel.old/kernel'))
        self.kernel('boot/kernel/kernel', self.staged)
        os.remove(self.path('update/.kernel.pending'))
        shutil.rmtree(self.path('update/.sets.pending'))

    # ---------------------------------------------------------------- the scripts

    def copy(self, source, name):
        """source with each command of a fixed path replaced by its stand-in"""
        if name not in self.copies:
            with open(source, encoding='utf-8') as f:
                text = f.read()
            for command, stand_in in (('/usr/bin/lockf', self.lockf), ('/usr/bin/logger', self.logger),
                                      ('/usr/bin/make', self.make), ('/usr/bin/stat', self.stat),
                                      ('/bin/date', self.date)):
                text = text.replace(command, stand_in)
            self.write(name, text)
            self.copies[name] = self.path(name)
        return self.copies[name]

    def break_follow(self, at, into):
        """follow.sh's copy with what is at one place in it changed, as an edit could leave it"""
        with open(self.copy(FOLLOW, 'follow.sh'), encoding='utf-8') as f:
            text = f.read()
        self.assertEqual(text.count(at), 1, at)
        self.write('follow.sh', text.replace(at, into))

    def env(self, **more):
        env = {k: v for k, v in os.environ.items() if k not in THEIRS}
        env.update(PREFIX=self.path('local'), CONFD=self.path('confd'), STATE=self.path('state'),
                   LOCK=self.path('run/kernelfollow.lock'), ARMED=self.path('run/kernelfollow.armed'),
                   KERNEL=self.path('boot/kernel/kernel'), KERNEL_OLD=self.path('boot/kernel.old/kernel'),
                   NEXTBOOT=self.nextboot, NEXTCONF=self.path('nextboot.conf'), SYSCTL=self.sysctl,
                   UNAME=self.uname,
                   FETCH=self.path('bin/fetch-sources.sh'), SRCPOOL=self.path('share/kernel-sources'),
                   SRCROOT=self.path('usr'), WORKPREFIX=self.path('update'), CONF=self.path('config.xml'),
                   PROJECT=self.path('octep/kernel-follow.sh'),
                   PROJECT_ARMED=self.path('run/octep-follow.armed'),
                   PROJECT_MODULES=' '.join(self.path('boot/modules/%s.ko' % m) for m in ('octep', 'npuep')))
        env.update(more)
        return env

    def run_in_session(self, argv, env, seconds, meanwhile=None):
        """(exit status, what it printed, seconds taken); the status None where it had not ended in
        the seconds given, and everything it started killed then. meanwhile() is what another process
        does while it runs."""
        start = time.monotonic()
        p = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             start_new_session=True)
        if meanwhile:
            meanwhile()
        try:
            out, _ = p.communicate(timeout=seconds)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, _ = p.communicate()
            rc = None
        return rc, out, time.monotonic() - start

    def follow(self, seconds=30, **more):
        return self.run_in_session(['/bin/sh', self.copy(FOLLOW, 'follow.sh')], self.env(**more), seconds)

    def stop(self, limit, meanwhile=None):
        hook = self.copy(STOP, 'stop-21-kernelfollow')
        env = self.env(FOLLOW=self.copy(FOLLOW, 'follow.sh'), LIMIT=str(limit))
        return self.run_in_session(['/bin/sh', hook], env, limit + 60, meanwhile)

    def five_minute_run(self):
        """cron's run, left running in the background; returned once it is fetching sources"""
        p = subprocess.Popen(['/bin/sh', self.copy(FOLLOW, 'follow.sh')], env=self.env(TICK='1'),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             start_new_session=True)

        def end():
            if p.returncode is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.communicate()
        self.addCleanup(end)
        until = time.monotonic() + 10
        while not self.lines('fetch.calls') and time.monotonic() < until:
            time.sleep(0.05)
        self.assertTrue(self.lines('fetch.calls'), 'the five-minute run never fetched')
        return p

    def finish(self, p, seconds=30):
        """(exit status, what it printed) of a run left in the background, once it has ended"""
        out, _ = p.communicate(timeout=seconds)
        return p.returncode, out

    def hook_line(self):
        """the stop hook's own line in the log, where follow.sh's are too"""
        said = [line for line in self.lines('log') if 'at shutdown:' in line]
        self.assertEqual(len(said), 1, self.read('log'))
        return said[0]

    def armed(self):
        """whether the next boot is sent to kernel.old"""
        return self.read('nextboot.conf') == 'kernel="kernel.old"\n'

    def marks(self):
        """the marks this plugin leaves of a fall-back it has set"""
        return [m for m in ('state/pinned', 'run/kernelfollow.armed') if os.path.exists(self.path(m))]

    def keep(self, name, stamp):
        """the build a rebuild replaced, kept beside the module"""
        self.write('boot/modules/%s.ko.prev' % name, 'ELF %s before\n' % name)
        self.write('boot/modules/%s.ko.prev.kernel' % name, stamp + '\n')

    def at(self, seconds):
        """the time date +%s answers from now on"""
        self.write('now', '%d\n' % seconds)

    def result_of(self, name):
        """follow.sh's record of a module, KEY=value a line, as a dict"""
        return dict(line.split('=', 1) for line in self.lines('state/results/' + name))


class PinOnly(Follower):
    """PINONLY=1, as the stop hook runs it first: the next boot sent to kernel.old for a module the
    network needs that is built for kernel.old and not for /boot/kernel, or the fall-back this plugin
    set let go where none needs it - and no lock, no fetch, no build, nothing recorded for the
    page."""

    def pin_only(self, seconds=20):
        return self.follow(PINONLY='1', seconds=seconds)

    def assertDidNothingElse(self):
        self.assertEqual(self.lines('lockf.calls'), [], 'it went for the lock')
        self.assertEqual(self.lines('fetch.calls'), [], 'it fetched sources')
        self.assertEqual(self.lines('make.calls'), [], 'it built a module')
        results = self.path('state/results')
        self.assertEqual(os.listdir(results) if os.path.isdir(results) else [], [], 'it recorded a result')

    def test_a_module_built_for_kernel_old_sends_the_next_boot_there(self):
        self.register('net', OLD)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), ['-k kernel.old'])
        self.assertTrue(self.armed())
        # its mark is the one a run arms ahead of its rebuild with: a precaution, not a failure
        self.assertEqual(self.read('run/kernelfollow.armed'), '%s|%s\n' % (NEXT, BOOTED))
        self.assertFalse(os.path.exists(self.path('state/pinned')))
        self.assertIn('-p daemon.notice   the next boot will take /boot/kernel.old, which this module '
                      'matches', self.read('log'))
        self.assertDidNothingElse()

    def test_a_module_built_for_the_next_kernel_needs_nothing_and_says_nothing(self):
        self.register('net', NEXT)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertEqual(self.read('log'), '')
        self.assertDidNothingElse()

    def test_the_build_kept_beside_it_counts(self):
        # what loads the module takes .prev on the kernel its stamp names (docs/registering.md)
        self.register('net', AFTER)
        self.keep('net', OLD)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())
        self.assertIn('/boot/kernel.old, which the build kept as net.ko.prev matches', self.read('log'))
        self.assertDidNothingElse()

    def test_a_stamp_with_no_build_beside_it_does_not(self):
        self.register('net', AFTER)
        self.write('boot/modules/net.ko.prev.kernel', OLD + '\n')
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertIn('the module does not match /boot/kernel.old either', self.read('log'))

    def test_an_update_given_up_after_the_rebuild_keeps_the_fall_back(self):
        """A host held on kernel.old, whose module could not be rebuilt for /boot/kernel; an update stages the
        kernel after it, the module is rebuilt for that one and the build for kernel.old is kept as .prev; and
        the update is given up. /boot/kernel has no build, kernel.old has the one kept."""
        self.register('net', OLD)
        self.follow(TICK='1')
        self.assertTrue(self.armed())
        self.fetch(works=True)
        self.stage(AFTER)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), AFTER + '\n')
        self.assertEqual(self.read('boot/modules/net.ko.prev.kernel'), OLD + '\n')
        os.remove(self.path('update/.kernel.pending'))
        shutil.rmtree(self.path('update/.sets.pending'))
        self.fetch(works=False)
        self.stop(limit=20)
        self.assertTrue(self.armed(), self.read('log'))

    def test_a_next_boot_somebody_set_since_is_left_as_it_is(self):
        # none needs the fall-back, or kernel.old is no help: either way it is another's choice by now
        kept = 'nextboot_enable="YES"\nkernel="kernel.k1"\n'
        for stamp, status in ((NEXT, 3), (OLDER, 1)):
            with self.subTest(stamp):
                self.register('net', stamp)
                self.write('nextboot.conf', kept)
                self.write('run/kernelfollow.armed', '%s|%s\n' % (NEXT, BOOTED))
                self.write('state/pinned', NEXT + '\n')
                rc, out, _ = self.pin_only()
                self.assertEqual(rc, status, out)
                self.assertEqual(self.read('nextboot.conf'), kept)
                self.assertEqual(self.lines('nextboot.calls'), [])
                for mark in ('run/kernelfollow.armed', 'state/pinned'):
                    self.assertFalse(os.path.exists(self.path(mark)))
                self.assertIn('the next boot is set to another kernel than kernel.old', self.read('log'))

    def test_a_next_boot_somebody_set_goes_to_kernel_old_while_a_module_needs_it(self):
        self.register('net', OLD)
        self.write('nextboot.conf', 'nextboot_enable="YES"\nkernel="kernel.k1"\n')
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), ['-k kernel.old'])
        self.assertTrue(self.armed())
        self.assertIn('  in place of kernel.k1, which %s named before' % self.path('nextboot.conf'), self.read('log'))
        self.assertDidNothingElse()
        # and nothing of it where the file named kernel.old already
        self.write('log', '')
        self.pin_only()
        self.assertNotIn('in place of', self.read('log'))

    def test_the_kernel_os_xgs_npu_keeps_for_its_system_disk_is_left(self):
        """On an XGS 87 whose system disk is its eMMC, os-xgs-npu sends the next boot to kernel.emmc-good where
        kernel.old has no driver of that disk: kernel.old then would not come up at all."""
        chosen = 'nextboot_enable="YES"\nkernel="kernel.emmc-good"\n'
        self.register('net', OLD)
        self.write('nextboot.conf', chosen)
        self.write('run/octep-follow.armed', '')
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 1, out)
        self.assertEqual((self.read('nextboot.conf'), self.lines('nextboot.calls')), (chosen, []))
        self.assertIn('os-xgs-npu has sent the next boot to kernel.emmc-good', self.read('log'))
        self.assertEqual(self.marks(), [])
        # with no mark of this boot, the file is of one gone by
        os.remove(self.path('run/octep-follow.armed'))
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())

    def test_a_nextboot_that_leaves_its_file_has_cleared_nothing(self):
        """nextboot(8) answers 0 for a file it could not remove: what is so is the file, and the marks stay
        with it, for the next run to try again."""
        self.register('net', NEXT)
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        self.write('state/pinned', NEXT + '\n')
        leaves = self.stub('nextboot-leaves', self.record('nextboot.calls') + 'exit 0')
        for more, status in (({'PINONLY': '1'}, 3), ({}, 0)):
            with self.subTest(more):
                self.write('log', '')
                rc, out, _ = self.follow(NEXTBOOT=leaves, **more)
                self.assertEqual(rc, status, out)
                self.assertEqual(self.marks(), ['state/pinned'])
                self.assertIn('-p daemon.err %s -D did not remove %s, so the next boot still takes '
                              '/boot/kernel.old' % (leaves, self.path('nextboot.conf')), self.read('log'))
                self.assertNotIn('is cleared', self.read('log'))
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 3, out)
        self.assertEqual((self.armed(), self.marks()), (False, []))
        self.assertIn('is cleared', self.read('log'))

    def test_the_check_says_that_it_would_be_left(self):
        self.register('net', NEXT)
        self.write('nextboot.conf', 'kernel="kernel.k1"\n')
        self.write('state/pinned', NEXT + '\n')
        rc, out, _ = self.follow(DRY='1')
        self.assertEqual(rc, 0, out)
        self.assertIn('DRY=1 - would leave the next boot as somebody else has set it since', out)
        self.assertEqual(self.read('state/pinned'), NEXT + '\n')

    def test_no_help_any_more_it_stays_for_a_module_os_xgs_npu_follows(self):
        self.register('net', OLDER)
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed\n')
        self.write('boot/modules/octep.ko', 'ELF octep\n')
        self.write('boot/modules/octep.ko.kernel', OLD + '\n')
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        self.write('state/pinned', NEXT + '\n')
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.armed())
        self.assertFalse(os.path.exists(self.path('state/pinned')))

    def test_it_stays_for_a_module_of_os_xgs_npu_s_only_where_kernel_old_has_a_build_of_it(self):
        """octep.ko behind the kernel to follow, registered here or not: a boot of kernel.old that finds no
        build of it either is one kernel older than the one installed, and no more"""
        for case, stamp, prev, old, stays in (
                ('built for kernel.old', OLD, None, OLD, True),
                ('its .prev is', AFTER, OLD, OLD, True),
                ('built for neither', OLDER, None, OLD, False),
                ('and its .prev for neither', AFTER, OLDER, OLD, False),
                ('no stamp, so it may be built for kernel.old', '', None, OLD, True),
                ('kernel.old of another major release', OLD14, None, OLD14, False)):
            for critical in (None, 'octep'):
                if critical and stays and stamp:
                    continue            # registered here and helped by it, it is this plugin's own to arm
                with self.subTest(case, registered=critical):
                    for name in ('log', 'nextboot.calls', 'confd/octep.conf', 'boot/modules/octep.ko.prev',
                                 'boot/modules/octep.ko.prev.kernel'):
                        if os.path.exists(self.path(name)):
                            os.remove(self.path(name))
                    self.kernel('boot/kernel.old/kernel', old)
                    self.register('net', NEXT)
                    if critical:
                        self.register(critical, stamp)
                    self.write('boot/modules/octep.ko', 'ELF octep\n')
                    self.write('boot/modules/octep.ko.kernel', stamp + '\n')
                    if prev:
                        self.keep('octep', prev)
                    self.write('nextboot.conf', 'kernel="kernel.old"\n')
                    self.write('state/pinned', NEXT + '\n')
                    rc, out, _ = self.pin_only()
                    self.assertEqual(rc, 1 if critical else 3, out)
                    self.assertEqual((self.armed(), self.marks()), (stays, []))
                    self.assertEqual(self.lines('nextboot.calls'), [] if stays else ['-D'])
                    self.assertIn('it stays for octep.ko' if stays else 'is cleared', self.read('log'))

    def test_it_stays_while_os_xgs_npu_s_own_mark_is_there(self):
        """That mark is of a fall-back its follower has set in this boot and still needs - for octep.ko, or for
        the driver of the XGS 87's system disk, which nothing here looks at."""
        self.register('net', NEXT)
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed\n')
        self.write('boot/modules/octep.ko', 'ELF octep\n')
        self.write('boot/modules/octep.ko.kernel', NEXT + '\n')
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        self.write('run/octep-follow.armed', '')
        self.write('state/pinned', NEXT + '\n')
        rc, out, _ = self.follow(DRY='1')
        self.assertIn('DRY=1 - would leave the fall-back to kernel.old, which os-xgs-npu has set as well', out)
        self.assertEqual(self.marks(), ['state/pinned'])
        for more, status in (({'PINONLY': '1'}, 3), ({}, 0)):
            with self.subTest(more):
                self.write('state/pinned', NEXT + '\n')
                rc, out, _ = self.follow(**more)
                self.assertEqual(rc, status, out)
                self.assertTrue(self.armed())
                self.assertEqual((self.lines('nextboot.calls'), self.marks()), ([], []))
                self.assertIn('no longer; it stays, as os-xgs-npu has set it as well', self.read('log'))
        self.assertTrue(os.path.exists(self.path('run/octep-follow.armed')))

    def test_it_waits_for_no_lock_another_process_holds(self):
        self.register('net', OLD)
        self.hold_lock()
        rc, out, _ = self.pin_only(seconds=10)
        self.assertIsNotNone(rc, 'still waiting for the lock after 10s')
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())
        self.assertDidNothingElse()

    def test_a_module_built_for_neither_kernel_arms_nothing(self):
        self.register('net', OLDER)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertIn('the module does not match /boot/kernel.old either', self.read('log'))
        self.assertDidNothingElse()

    def test_armed_once_by_the_first_module_kernel_old_matches(self):
        self.register('a-net', OLDER)
        self.register('b-net', OLD)
        self.register('c-net', OLD)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), ['-k kernel.old'])
        self.assertDidNothingElse()

    def test_armed_again_although_its_mark_says_it_is(self):
        # os-xgs-npu's follower clears nextboot once it has rebuilt its own module, whoever armed it,
        # and its stop hook runs before this one: the mark says armed, nextboot holds nothing
        self.register('net', OLD)
        self.write('run/kernelfollow.armed', '%s|%s\n' % (NEXT, BOOTED))
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())
        self.assertDidNothingElse()

    def test_only_the_modules_the_network_needs_count_as_a_run_counts_them(self):
        self.register('extra', OLD, critical=False)
        self.register('broken', OLD, sources=False)
        self.register('absent', None)
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed: octep.ko is left to it\n')
        self.register('octep', OLD)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertDidNothingElse()

    def test_nothing_registered_needs_nothing(self):
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 3, out)
        self.assertDidNothingElse()

    def test_where_none_needs_it_the_fall_back_this_plugin_set_goes(self):
        # the module rebuilt for /boot/kernel by a run that did not let the fall-back go, or just as
        # the stop hook's first look armed it
        self.register('net', NEXT)
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        self.write('run/kernelfollow.armed', '%s|%s\n' % (NEXT, BOOTED))
        self.write('state/pinned', NEXT + '\n')
        rc, out, _ = self.pin_only()
        self.assertEqual(self.lines('nextboot.calls'), ['-D'])
        self.assertEqual(rc, 3, out)
        self.assertFalse(self.armed())
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertFalse(os.path.exists(self.path('state/pinned')))
        self.assertIn('the fall-back to kernel.old this plugin set is cleared', self.read('log'))
        self.assertDidNothingElse()

    def test_where_none_needs_it_a_fall_back_somebody_else_set_stays(self):
        # no mark of this plugin's: whoever armed nextboot, it was not this plugin
        self.register('net', NEXT)
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertTrue(self.armed())
        self.assertDidNothingElse()

    def test_where_none_needs_it_the_fall_back_stays_for_os_xgs_npu_s_module(self):
        # ONE FALL-BACK FOR THE WHOLE HOST: os-xgs-npu's octep.ko is built for another kernel, and its
        # follower arms the same nextboot for it
        self.register('net', NEXT)
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed\n')
        self.write('boot/modules/octep.ko', 'ELF octep\n')
        self.write('boot/modules/octep.ko.kernel', OLD + '\n')
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        self.write('run/kernelfollow.armed', '%s|%s\n' % (NEXT, BOOTED))
        rc, out, _ = self.pin_only()
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertTrue(self.armed())
        self.assertIn('this plugin needs the fall-back to kernel.old no longer; it stays for octep.ko',
                      self.read('log'))
        self.assertDidNothingElse()

    def test_kernel_old_of_another_major_release_is_not_armed(self):
        # after a major upgrade: /boot/kernel is FreeBSD 15, kernel.old and the module 14
        self.kernel('boot/kernel.old/kernel', OLD14)
        self.register('net', OLD14)
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertFalse(self.armed())
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertIn('/boot/kernel.old is FreeBSD 14.3-RELEASE-p16, of another major release than FreeBSD '
                      '15.1-RELEASE-p6; the next boot is not sent to it', self.read('log'))
        self.assertDidNothingElse()

    def test_switched_off_arms_nothing_and_does_not_say_it_needed_nothing(self):
        self.register('net', OLD)
        self.write('config.xml', '<opnsense>\n  <OPNsense>\n    <KernelFollow>\n      <general>\n'
                                 '        <enabled>0</enabled>\n      </general>\n    </KernelFollow>\n'
                                 '  </OPNsense>\n</opnsense>\n')
        rc, out, _ = self.pin_only()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertDidNothingElse()


class Settings(Follower):
    """The settings, out of config.xml: whole, being saved - emptied, then written - broken, and not there."""

    ON = ('<?xml version="1.0"?>\n<opnsense>\n  <OPNsense>\n    <Before>\n      <enabled>0</enabled>\n'
          '    </Before>\n    <KernelFollow version="1.0.0">\n      <general>\n        <enabled>%d</enabled>\n'
          '      </general>\n    </KernelFollow>\n    <After>\n      <enabled>1</enabled>\n    </After>\n'
          '  </OPNsense>\n</opnsense>\n')

    def switched_off(self):
        """Whether a run of cron's with a module registered found the plugin switched off, and its seconds"""
        self.register('net', OLD)
        _, out, seconds = self.follow(PINONLY='1')
        return 'switched off in the settings; nothing followed' in out, seconds

    def test_its_own_section_and_no_other(self):
        self.write('config.xml', self.ON % 0)
        self.assertTrue(self.switched_off()[0])
        self.write('config.xml', self.ON % 1)
        self.assertFalse(self.switched_off()[0])

    def test_a_save_under_way_is_waited_for(self):
        for so_far in ('', (self.ON % 0)[:120]):
            self.write('config.xml', so_far)
            save = threading.Timer(0.5, self.write, ['config.xml', self.ON % 0])
            save.start()
            off, _ = self.switched_off()
            save.join()
            self.assertTrue(off, 'taken for never saved, with %d characters of it there' % len(so_far))
        self.assertEqual(self.lines('nextboot.calls'), [])

    def test_one_that_stays_without_its_end_is_taken_as_it_stands_after_five_seconds(self):
        self.write('config.xml', (self.ON % 0).replace('</opnsense>\n', ''))
        off, seconds = self.switched_off()
        self.assertTrue(off)
        self.assertTrue(4 < seconds < 20, seconds)

    def test_one_that_is_not_there_is_not_waited_for(self):
        off, seconds = self.switched_off()
        self.assertFalse(off)
        self.assertLess(seconds, 4)


class WholeRun(Follower):
    """A whole run, the lock free."""

    def test_it_still_arms_the_fall_back_ahead_of_its_rebuild(self):
        self.register('net', OLD)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertIn('net: the network needs it, and it is built for another kernel', self.read('log'))
        # ahead of the fetch, and again when the rebuild had failed
        self.assertEqual(self.lines('nextboot.calls'), ['-k kernel.old', '-k kernel.old'])
        self.assertEqual(self.read('run/kernelfollow.armed'), '%s|%s\n' % (NEXT, BOOTED))
        self.assertEqual(self.read('state/pinned'), NEXT + '\n')

    def test_a_failed_rebuild_with_the_kernel_staged_is_left_to_the_reboot(self):
        # the kernel in /boot is the one running and becomes kernel.old once the update applies NEXT;
        # kernel.old now is the one before it
        self.kernel('boot/kernel/kernel', OLD)
        self.kernel('boot/kernel.old/kernel', OLDER)
        self.stage(NEXT)
        self.register('net', OLD)
        rc, out, _ = self.follow()
        log = self.read('log')
        self.assertEqual(rc, 1, out)
        self.assertIn('could not get kernel sources for ' + NEXT, log)
        self.assertIn('once the staged kernel is applied, /boot/kernel.old is the one this module is '
                      'built for', log)
        self.assertIn('the stop hook sends the next boot to it at the reboot that follows', log)
        self.assertEqual(self.lines('nextboot.calls'), [], 'armed while kernel.old is still the one before')
        self.assertNotIn('falling back would not help', log)
        self.assertNotIn('will load a module built for another kernel', log)

    def test_a_failed_rebuild_for_a_second_kernel_staged_says_how_long_kernel_old_holds(self):
        """The host held on kernel.old, its module not rebuilt for /boot/kernel, and an update has staged the
        kernel after that one: applied, it makes kernel.old of the one in /boot now, which nothing is built
        for. Until then the kernel.old of now still has its module."""
        self.register('net', OLD)
        self.stage(AFTER)
        rc, out, _ = self.follow()
        log = self.read('log')
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.armed())
        self.assertIn('while the staged kernel is not applied, the next boot takes /boot/kernel.old, which this '
                      'module matches', log)
        self.assertIn('once it is, /boot/kernel.old is the kernel in /boot now, which the module does not match: '
                      'the next boot will load a module built for another kernel, or none', log)
        self.assertNotIn('the next boot will take /boot/kernel.old', log)
        self.apply()
        rc, out, _ = self.follow(PINONLY='1')
        self.assertEqual(rc, 1, out)
        self.assertEqual((self.armed(), self.marks()), (False, []))

    def second_kernel(self, version):
        """a kernel installed over the one in /boot, with no set staged and no reboot between, as opnsense-update
        -k does by hand"""
        os.replace(self.path('boot/kernel/kernel'), self.path('boot/kernel.old/kernel'))
        self.kernel('boot/kernel/kernel', version)

    def test_a_second_kernel_lets_the_fall_back_go_at_the_next_run(self):
        """kernel.old is the first of the two by then, which nothing here is built for, and the page would go on
        saying that the next boot takes a kernel the module matches"""
        for case, version in (('a newer one', AFTER), ('the same one again', NEXT)):
            with self.subTest(case):
                self.kernel('boot/kernel/kernel', NEXT)
                self.kernel('boot/kernel.old/kernel', OLD)
                self.register('net', OLD)
                self.follow(TICK='1')
                self.assertEqual((self.armed(), self.marks()), (True, ['state/pinned', 'run/kernelfollow.armed']))
                self.second_kernel(version)
                self.write('log', '')
                rc, out, _ = self.follow(TICK='1')
                self.assertEqual(rc, 1, out)
                self.assertEqual((self.armed(), self.marks()), (False, []))
                self.assertEqual(self.read('log').count('the fall-back to kernel.old this plugin set is cleared'), 1)
                self.assertIn('the next boot will load a module built for another kernel, or none', self.read('log'))
                self.follow(TICK='1')
                self.assertEqual(self.read('log').count('is cleared'), 1, 'said again with nothing to clear')

    def test_a_fall_back_that_still_helps_is_never_let_go_in_between(self):
        self.register('net', AFTER)
        self.keep('net', OLD)
        self.register('other', OLDER)
        for more in ({'TICK': '1'}, {'ONLY': 'other'}, {'TICK': '1'}):
            self.follow(**more)
            self.assertTrue(self.armed())
        self.assertEqual(set(self.lines('nextboot.calls')), {'-k kernel.old'})

    def test_the_check_says_that_one_of_no_help_would_go(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', OLDER)
        self.write('nextboot.conf', 'kernel="kernel.old"\n')
        self.write('state/pinned', NEXT + '\n')
        rc, out, _ = self.follow(DRY='1')
        self.assertEqual(rc, 0, out)
        self.assertIn('DRY=1 - would cancel the fall-back to kernel.old this plugin set', out)
        self.assertEqual((self.armed(), self.marks()), (True, ['state/pinned']))

    def test_a_failed_rebuild_for_a_staged_major_release_is_not_left_to_kernel_old(self):
        # at the upgrade hook of a major upgrade: FreeBSD 14 in /boot, 15 staged
        self.kernel('boot/kernel/kernel', OLD14)
        self.kernel('boot/kernel.old/kernel', OLDER14)
        self.stage(NEXT)
        self.register('net', OLD14)
        rc, out, _ = self.follow()
        log = self.read('log')
        self.assertEqual(rc, 1, out)
        self.assertIn('once the staged kernel is applied, /boot/kernel.old is FreeBSD 14.3-RELEASE-p16, of '
                      'another major release than FreeBSD 15.1-RELEASE-p6; the next boot is not sent to it',
                      log)
        self.assertIn('the next boot will load a module built for another kernel, or none', log)
        self.assertNotIn('the stop hook sends the next boot to it', log)
        self.assertEqual(self.lines('nextboot.calls'), [])

    def test_after_a_major_upgrade_kernel_old_is_armed_neither_ahead_nor_after_a_failure(self):
        # the upgrade applied: FreeBSD 15 in /boot/kernel, 14 in kernel.old, the module built for it
        self.kernel('boot/kernel.old/kernel', OLD14)
        self.register('net', OLD14)
        rc, out, _ = self.follow()
        log = self.read('log')
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertEqual(rc, 1, out)
        self.assertIn('net: the network needs it, and it is built for another kernel', log)
        self.assertEqual(log.count('/boot/kernel.old is FreeBSD 14.3-RELEASE-p16, of another major release '
                                   'than FreeBSD 15.1-RELEASE-p6; the next boot is not sent to it'), 2, log)
        self.assertIn('the next boot will load a module built for another kernel, or none', log)
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertFalse(os.path.exists(self.path('state/pinned')))


class Install(Follower):
    """The build put in place of the one before: a module and its stamp are two files, and whatever loads the
    module goes by the stamp. So a build never stands under the stamp of another kernel, whatever fails or
    cuts the run off, and the build kept as .prev is whole and under its own."""

    def setUp(self):
        super().setUp()
        self.fetch(works=True)
        self.register('net', OLD)

    MODULE, STAMP = 'boot/modules/net.ko', 'boot/modules/net.ko.kernel'

    def with_stand_in(self, command, body):
        """follow.sh's copy with one more command of a fixed path replaced"""
        self.copies.pop('follow.sh', None)
        with open(self.copy(FOLLOW, 'follow.sh'), encoding='utf-8') as f:
            text = f.read()
        self.assertIn(command + ' ', text)
        self.write('follow.sh', text.replace(command + ' ', self.stub('own-' + os.path.basename(command), body) + ' '))

    def test_a_stamp_that_cannot_be_written_leaves_the_module_as_it_is(self):
        os.makedirs(self.path(self.STAMP + '.new'))         # as a full disk leaves it: nothing can be written there
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertEqual((self.read(self.MODULE), self.read(self.STAMP)), ('ELF net\n', OLD + '\n'))
        self.assertIn('could not write the stamp of the new build', self.read('log'))
        self.assertNotIn('installed ' + self.path(self.MODULE), self.read('log'))
        self.assertEqual(self.result_of('net')['result'], 'failed')
        self.assertTrue(self.armed())
        self.assertFalse(os.path.exists(self.path(self.MODULE + '.new')))

    def test_cut_off_at_any_step_no_build_stands_under_another_kernel_s_stamp(self):
        """the stop hook's time limit, or the power, between two of the moves"""
        for step in ('.ko.prev.new', '.ko.kernel.void', '.ko.new', '.ko.kernel.new'):
            with self.subTest(step):
                shutil.rmtree(self.path('boot/modules'), ignore_errors=True)
                self.register('net', OLD)
                self.with_stand_in('/bin/mv', 'case "$1" in *%s) kill -9 "$PPID"; exit 1 ;; esac\n'
                                              'exec /bin/mv "$@"' % step)
                rc, out, _ = self.follow()
                self.assertNotIn(rc, (0, 1), out)
                build, stamp = self.read(self.MODULE), self.read(self.STAMP)
                self.assertIn(build, ('ELF net\n', 'net\n'))
                self.assertNotEqual((build, stamp), ('net\n', OLD + '\n'), 'the new build under the old stamp')
                self.assertNotEqual((build, stamp), ('ELF net\n', NEXT + '\n'), 'the old build under the new stamp')
                # either way kernel.old has a build, the module or the one kept, and the next run puts it right
                self.copies.pop('follow.sh')
                self.assertEqual(self.follow(PINONLY='1')[0], 0)
                rc, out, _ = self.follow()
                self.assertEqual(rc, 0, out)
                self.assertEqual((self.read(self.MODULE), self.read(self.STAMP)), ('net\n', NEXT + '\n'))
                self.assertEqual((self.read(self.MODULE + '.prev'), self.read(self.MODULE + '.prev.kernel')),
                                 ('ELF net\n', OLD + '\n'))
                self.assertFalse(self.armed())

    def test_cut_off_once_the_build_replaced_is_kept_it_stands_under_no_other_s_stamp(self):
        """the build kept before it had a stamp too"""
        self.keep('net', OLDER)
        self.with_stand_in('/bin/mv', 'case "$1" in *.ko.prev.new) /bin/mv "$@"; kill -9 "$PPID"; exit 1 ;; esac\n'
                                      'exec /bin/mv "$@"')
        rc, out, _ = self.follow()
        self.assertNotIn(rc, (0, 1), out)
        self.assertEqual((self.read(self.MODULE + '.prev'), self.read(self.MODULE + '.prev.kernel')), ('ELF net\n', ''))
        self.copies.pop('follow.sh')
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.read(self.MODULE + '.prev'), self.read(self.MODULE + '.prev.kernel')),
                         ('ELF net\n', OLD + '\n'))

    def test_a_move_that_fails_leaves_the_module_under_its_own_stamp(self):
        self.with_stand_in('/bin/mv', 'case "$1" in *.ko.new) exit 1 ;; esac\nexec /bin/mv "$@"')
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertEqual((self.read(self.MODULE), self.read(self.STAMP)), ('ELF net\n', OLD + '\n'))
        self.assertIn('%s is untouched and still matches %s' % (self.path(self.MODULE), OLD), self.read('log'))
        self.assertTrue(self.armed())

    def test_a_stamp_that_cannot_be_put_beside_it_is_said_and_no_kernel_s(self):
        self.with_stand_in('/bin/mv', 'case "$1" in *.ko.kernel.new) exit 1 ;; esac\nexec /bin/mv "$@"')
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.read(self.MODULE), 'net\n')
        self.assertNotIn(self.read(self.STAMP).strip(), (OLD, NEXT))
        self.assertIn('its stamp could not be put beside it', self.read('log'))
        self.assertNotIn('is untouched', self.read('log'))
        self.assertIn('/boot/kernel.old, which the build kept as net.ko.prev matches', self.read('log'))
        self.assertEqual(self.result_of('net')['result'], 'failed')

    def test_a_full_disk_leaves_the_build_kept_before_whole(self):
        self.keep('net', OLDER)
        self.with_stand_in('/bin/cp', 'for a; do last=$a; done\ncase "${last}" in *.prev*)\n'
                                      '\tprintf cut > "${last}"; exit 1 ;;\nesac\nexec /bin/cp "$@"')
        self.follow()
        self.assertEqual((self.read(self.MODULE + '.prev'), self.read(self.MODULE + '.prev.kernel')),
                         ('ELF net before\n', OLDER + '\n'))
        self.assertIn('could not keep the previous module as ' + self.path(self.MODULE) + '.prev', self.read('log'))
        self.assertEqual([n for n in os.listdir(self.path('boot/modules')) if n.endswith('.new')], [])

    def test_the_build_for_kernel_old_outlives_an_update_given_up(self):
        """Held on kernel.old, the module rebuilt for a staged kernel and its build for kernel.old kept; the update
        given up, and the module rebuilt for /boot/kernel: the one replaced is for no kernel in /boot, and the
        one kept is what a boot of kernel.old needs."""
        self.stage(AFTER)
        self.assertEqual(self.follow()[0], 0)
        self.assertEqual(self.read(self.STAMP), AFTER + '\n')
        os.remove(self.path('update/.kernel.pending'))
        shutil.rmtree(self.path('update/.sets.pending'))
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read(self.STAMP), NEXT + '\n')
        self.assertEqual((self.read(self.MODULE + '.prev'), self.read(self.MODULE + '.prev.kernel')),
                         ('ELF net\n', OLD + '\n'))

    def test_the_build_kept_makes_room_unless_it_alone_is_for_a_kernel_here(self):
        """of /boot/kernel, kernel.old and the one running, which may be another kept aside and booted by name"""
        for case, stamp, prev, running, kept in (
                ('both for none', OLDER, OLD14, OLD, OLDER),
                ('both for one', OLD, AFTER, AFTER, OLD),
                ('the module for the one running', AFTER, OLD, AFTER, AFTER),
                ('the one kept for the one running', OLDER, AFTER, AFTER, AFTER),
                ('the one kept for kernel.old', OLDER, OLD, OLD, OLD)):
            with self.subTest(case):
                shutil.rmtree(self.path('boot/modules'), ignore_errors=True)
                self.register('net', stamp)
                self.keep('net', prev)
                self.write('log', '')
                rc, out, _ = self.follow(UNAME=self.stub('uname-own', 'echo "%s"' % running))
                self.assertEqual(rc, 0, out)
                self.assertEqual((self.read(self.MODULE), self.read(self.STAMP)), ('net\n', NEXT + '\n'))
                self.assertEqual((self.read(self.MODULE + '.prev'), self.read(self.MODULE + '.prev.kernel')),
                                 ('ELF net\n' if kept == stamp else 'ELF net before\n', kept + '\n'))
                self.assertIn('kept the previous module as' if kept == stamp else
                              '.prev stays as it is, built for ' + prev, self.read('log'))


class AtShutdown(Follower):
    """The stop hook at the reboot after a kernel update."""

    def test_with_the_lock_held_a_module_built_for_kernel_old_takes_it_and_is_said_to(self):
        self.register('net', OLD)
        self.hold_lock()
        rc, out, _ = self.stop(limit=2)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.lines('lockf.calls')), 1, 'the whole run did not wait for the lock')
        self.assertTrue(self.armed())
        self.assertTrue(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertIn('-p daemon.err at shutdown: follow.sh was cut off after 2s; the next boot takes '
                      'kernel.old, which a module the network needs is built for', self.hook_line())

    def test_a_fall_back_cleared_while_the_run_waited_is_armed_again(self):
        # os-xgs-npu's five-minute run, done with its own module while this hook's run waits for the
        # lock, clears nextboot whoever armed it
        self.register('net', OLD)
        self.hold_lock()

        def cleared_by_the_other_follower():
            end = time.monotonic() + 10
            while not self.armed() and time.monotonic() < end:
                time.sleep(0.05)
            subprocess.run([self.nextboot, '-D'], check=True)

        rc, out, _ = self.stop(limit=3, meanwhile=cleared_by_the_other_follower)
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed(), 'the next boot takes the new kernel with a module built for the old')
        self.assertIn('cut off after 3s; the next boot takes kernel.old, which a module the network needs '
                      'is built for', self.hook_line())

    def test_with_the_lock_held_a_module_built_for_the_next_kernel_is_not_said_to_take_kernel_old(self):
        self.register('net', NEXT)
        self.hold_lock()
        rc, out, _ = self.stop(limit=2)
        line = self.hook_line()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertIn('cut off after 2s; every module the network needs that this plugin follows is built '
                      'for /boot/kernel', line)
        self.assertNotIn('kernel.old', line)
        self.assertFalse(self.armed())

    def test_with_the_lock_held_a_module_built_for_neither_kernel_is_not_said_to_take_kernel_old(self):
        self.register('net', OLDER)
        self.hold_lock()
        rc, out, _ = self.stop(limit=2)
        line = self.hook_line()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertIn('the module does not match /boot/kernel.old either', self.read('log'))
        self.assertIn('cut off after 2s; this plugin did not send the next boot to kernel.old', line)
        self.assertNotIn('takes kernel.old', line)
        self.assertFalse(self.armed())

    def test_a_fall_back_the_run_let_go_before_it_was_cut_off_is_not_said_to_stand(self):
        # The module the network needs is rebuilt, which lets the fall-back go at once; one it does not
        # need, after it, is still building at the time limit.
        self.fetch(works=True)
        self.register('a-net', OLD)
        self.register('b-extra', OLD, critical=False, slow=30)
        rc, out, _ = self.stop(limit=4)
        line = self.hook_line()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/a-net.ko.kernel'), NEXT + '\n')
        self.assertFalse(self.armed())
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertIn('cut off after 4s; every module the network needs that this plugin follows is built '
                      'for /boot/kernel', line)
        self.assertNotIn('kernel.old', line)

    def test_a_rebuild_that_failed_is_said_with_what_it_left(self):
        self.register('net', OLD)
        rc, out, _ = self.stop(limit=30)
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())
        self.assertIn('-p daemon.err at shutdown: a module could not be rebuilt (see the entries above); the '
                      'next boot takes kernel.old, which a module the network needs is built for',
                      self.hook_line())

    def test_a_module_rebuilt_after_the_hook_by_a_run_begun_on_a_staged_set_lets_the_fall_back_go(self):
        # A five-minute run takes the lock while a major upgrade's kernel is still a staged set and
        # fetches its sources over a slow line; the update applies the set, and the reboot's stop hook
        # arms the fall-back and gives up on the lock while that run still fetches. The run rebuilds the
        # module for the kernel now in /boot after that, before the host goes down.
        self.kernel('boot/kernel/kernel', OLD)
        self.kernel('boot/kernel.old/kernel', OLDER)
        self.stage(NEXT)
        self.register('net', OLD)
        self.fetch(works=True, seconds=5)
        run = self.five_minute_run()
        self.apply()
        rc, out, _ = self.stop(limit=2)
        self.assertEqual(rc, 0, out)
        self.assertIn('cut off after 2s; the next boot takes kernel.old, which a module the network needs '
                      'is built for', self.hook_line())
        rc, out = self.finish(run)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), NEXT + '\n')
        self.assertFalse(self.armed(), 'kernel.old next, with the module rebuilt for /boot/kernel')
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))
        self.assertIn('the fall-back to kernel.old this plugin set is cleared', self.read('log'))

    def test_a_run_begun_on_a_staged_set_lets_the_fall_back_go_with_the_module_the_network_needs(self):
        # The same run rebuilds the module the network needs while the hook waits for the lock, and is
        # still building one it does not need when the hook's time limit comes.
        self.kernel('boot/kernel/kernel', OLD)
        self.kernel('boot/kernel.old/kernel', OLDER)
        self.stage(NEXT)
        self.register('a-net', OLD)
        self.register('b-extra', OLD, critical=False, slow=6)
        self.fetch(works=True, seconds=2)
        run = self.five_minute_run()
        self.apply()
        rc, out, _ = self.stop(limit=5)
        line = self.hook_line()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls')[:1], ['-k kernel.old'], 'the first look armed nothing')
        self.assertIn('cut off after 5s; every module the network needs that this plugin follows is built '
                      'for /boot/kernel', line)
        self.assertFalse(self.armed(), 'said built for /boot/kernel, and the next boot takes kernel.old')
        rc, out = self.finish(run)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/a-net.ko.kernel'), NEXT + '\n')
        self.assertFalse(self.armed())
        self.assertFalse(os.path.exists(self.path('run/kernelfollow.armed')))

    def test_an_error_of_the_shell_in_its_look_is_not_read_as_none_needing_the_fall_back(self):
        # sh exits with 2 on an error of its own - here a variable not set, under set -u, as an edit
        # that missed one would leave it - and 2 was the answer that none needs the fall-back
        self.register('net', OLD)
        self.break_follow('fall_back() {\n', 'fall_back() {\n\t: "${NOT_SET_ANYWHERE}"\n')
        rc, out, _ = self.follow(PINONLY='1')
        self.assertEqual(rc, 2, out)
        self.assertIn('NOT_SET_ANYWHERE', out)
        self.hold_lock()
        rc, out, _ = self.stop(limit=2)
        line = self.hook_line()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), [])
        self.assertIn('cut off after 2s; this plugin did not send the next boot to kernel.old', line)
        self.assertNotIn('every module the network needs', line)


class Unfit(Follower):
    """A kernel whose version names no stable/ branch, or no commit (2026-12-24): its sources cannot be named,
    so nothing is fetched, built or stamped for it, and a module that does not match is a rebuild that failed.
    Until then a run that read no branch ended with nothing said of any module and the next boot took that
    kernel with the module of the one before, and a version with no commit had the branch itself fetched, built
    against and stamped as matching."""

    def whole_run(self, version, why):
        self.fetch(works=True)
        self.kernel('boot/kernel/kernel', version)
        self.register('net', OLD)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.lines('fetch.calls'), [], 'it fetched sources')
        self.assertEqual(self.lines('make.calls'), [], 'it built a module')
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), OLD + '\n')
        self.assertTrue(self.armed())
        self.assertIn('-p daemon.err   not rebuilt: ' + why, self.read('log'))
        rec = self.result_of('net')
        self.assertEqual((rec['result'], rec['message'], rec['target']), ('failed', 'not rebuilt: ' + why, version))

    def test_with_no_stable_branch_nothing_is_built_and_kernel_old_is_armed(self):
        self.whole_run(NOBRANCH, 'the kernel to follow names no stable/ branch')

    def test_with_no_commit_nothing_is_built_and_kernel_old_is_armed(self):
        self.whole_run(NOCOMMIT, 'the kernel to follow names no commit of its sources in the form this reads')

    def test_the_stop_hook_s_look_arms_it_too(self):
        for version in (NOBRANCH, NOCOMMIT):
            with self.subTest(version):
                self.kernel('boot/kernel/kernel', version)
                self.register('net', OLD)
                rc, out, _ = self.follow(PINONLY='1')
                self.assertEqual(rc, 0, out)
                self.assertTrue(self.armed())
                os.remove(self.path('nextboot.conf'))

    def test_still_a_staged_set_it_is_left_to_the_reboot(self):
        self.fetch(works=True)
        self.kernel('boot/kernel/kernel', OLD)
        self.kernel('boot/kernel.old/kernel', OLDER)
        self.stage(NOBRANCH)
        self.register('net', OLD)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertIn('kernel to follow: %s (staged, waiting to be applied)' % NOBRANCH, out)
        self.assertIn('the stop hook sends the next boot to it at the reboot that follows', out)
        self.assertFalse(self.armed())
        self.apply()
        rc, out, _ = self.follow(PINONLY='1')
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())

    def test_over_a_kernel_a_module_is_behind_that_one_is_followed(self):
        """The set applied, the kernel in /boot is kernel.old, the only one a boot can still fall back to with a
        module: it is built for, where it can be, while the kernel nothing is built for waits."""
        for version, why in ((NOBRANCH, 'names no stable/ branch'),
                             (NOCOMMIT, 'names no commit of its sources in the form this reads')):
            with self.subTest(version):
                self.kernel('boot/kernel/kernel', NEXT)
                self.kernel('boot/kernel.old/kernel', OLD)
                self.fetch(works=True)
                self.stage(version)
                self.register('net', OLD)
                rc, out, _ = self.follow()
                self.assertEqual(rc, 0, out)
                self.assertIn('kernel no module is built for: %s (staged, waiting to be applied): %s' %
                              (version, why), out)
                self.assertIn('kernel to follow: %s (%s)' % (NEXT, self.path('boot/kernel/kernel')), out)
                self.assertEqual(self.read('boot/modules/net.ko.kernel'), NEXT + '\n')
                # and once it is, the one waiting is said again, with what becomes of the next boot
                rc, out, _ = self.follow()
                self.assertIn('kernel to follow: %s (staged' % version, out)
                self.assertIn('the stop hook sends the next boot to it at the reboot that follows', out)
                self.apply()
                rc, out, _ = self.follow(PINONLY='1')
                self.assertEqual(rc, 0, out)
                self.assertTrue(self.armed())
                self.assertEqual(self.read('boot/kernel.old/kernel').strip('\0\n'), NEXT)
                os.remove(self.path('nextboot.conf'))
                shutil.rmtree(self.path('boot/modules'))
                os.makedirs(self.path('boot/modules'))

    def test_not_across_a_major_release(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.kernel('boot/kernel.old/kernel', OLD14)
        self.register('net', OLD14)
        rc, out, _ = self.follow(PINONLY='1')
        self.assertEqual(rc, 1, out)
        self.assertIn('of another major release', out)
        self.assertFalse(self.armed())

    def test_a_module_stamped_for_that_kernel_matches_it(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', NOBRANCH)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.result_of('net')['result'], 'ok')
        self.assertEqual(self.lines('nextboot.calls'), [])

    def test_a_module_the_network_does_not_need_arms_nothing(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('other', OLD, critical=False)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.lines('nextboot.calls'), [])

    WHY = 'the kernel to follow names no stable/ branch'

    def test_a_commit_is_the_last_field_of_the_branch_s_word(self):
        # built from a shallow clone: no count, and a commit all the same
        self.fetch(works=True)
        shallow = 'FreeBSD 15.1-RELEASE-p9 stable/26.7-0123456789ab SMP'
        self.kernel('boot/kernel/kernel', shallow)
        self.register('net', OLD)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), shallow + '\n')
        self.assertEqual(self.lines('fetch.calls'), [shallow])

    def test_what_is_no_commit_is_refused_before_a_fetch(self):
        self.fetch(works=True)
        for word in ('stable/26.7-n284400-0123456789ab-dirty:', 'stable/26.7-n284400-custom',
                     'stable/26.7-n284400-0123456789AB', 'stable/26.7-n284400'):
            with self.subTest(word):
                self.kernel('boot/kernel/kernel', 'FreeBSD 15.1-RELEASE-p9 %s SMP' % word)
                self.register('net', OLD)
                rc, out, _ = self.follow()
                self.assertEqual(rc, 1, out)
                self.assertIn('not rebuilt: the kernel to follow names no commit of its sources', out)
        self.assertEqual(self.lines('fetch.calls'), [])

    def test_the_next_kernel_is_followed_at_once(self):
        """The module kept on the kernel before through one it is not rebuilt for: the update after it brings a
        kernel that names both, and the module is rebuilt for it at that reboot - although the self-check, which
        looks again only after the reboot, still has the rebuilds switched off for the one before."""
        self.fetch(works=True)
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', OLD)
        self.follow()
        self.assertTrue(self.armed())
        self.write('state/selfcheck.json', json.dumps(
            {'off': {'follow': {'since': 1, 'checks': ['kernel-version'], 'opnsense': '26.7.11'}}}))
        # the record where the plugin's Python would find it, and its reader
        os.makedirs(self.path('local/opnsense/scripts/kernelfollow'))
        shutil.copy(SAFEMODE, self.path('local/opnsense/scripts/kernelfollow/safemode.py'))
        os.replace(self.path('boot/kernel/kernel'), self.path('boot/kernel.old/kernel'))
        self.kernel('boot/kernel/kernel', AFTER)
        rc, out, _ = self.follow(SELFCHECK_RECORD=self.path('state/selfcheck.json'), SELFCHECK_PY=sys.executable)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), AFTER + '\n')
        self.assertEqual(self.result_of('net')['result'], 'built')
        self.assertFalse(self.armed())

    def test_a_second_one_in_a_row_lets_go_of_the_fall_back_to_the_first(self):
        """kernel.old is then the first of the two, which the module matches as little as the second: the next
        boot takes the kernel just installed, and the stop hook's line is so."""
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', OLD)
        self.follow()
        self.assertTrue(self.armed())
        os.replace(self.path('boot/kernel/kernel'), self.path('boot/kernel.old/kernel'))
        self.kernel('boot/kernel/kernel', NOCOMMIT)
        rc, out, _ = self.stop(limit=20)
        self.assertEqual(rc, 0, out)
        self.assertFalse(self.armed())
        self.assertEqual((self.read('state/pinned'), self.read('run/kernelfollow.armed')), ('', ''))
        self.assertIn('this plugin did not send the next boot to kernel.old', self.hook_line())

    def test_a_nextboot_that_fails_clears_nothing_armed_before(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', OLD)
        self.follow()
        self.assertTrue(self.armed())
        mark = self.read('run/kernelfollow.armed') + self.read('state/pinned')
        self.assertTrue(mark)
        fails = self.stub('nextboot-fails', self.record('nextboot.calls') + 'exit 1')
        for nextboot in (fails, self.path('bin/none')):
            with self.subTest(nextboot):
                rc, out, _ = self.follow(PINONLY='1', NEXTBOOT=nextboot)
                self.assertEqual(rc, 1, out)
                self.assertTrue(self.armed())
                self.assertEqual(self.read('run/kernelfollow.armed') + self.read('state/pinned'), mark)
                self.assertNotIn('is cleared', out)
        self.assertNotIn('-D', ' '.join(self.lines('nextboot.calls')))

    def test_what_it_leaves_alone_is_logged_once_a_boot(self):
        failing = self.stub('nextboot-fails', 'exit 1')
        for case, old, more in (('kernel.old matches', OLD, {}), ('kernel.old is another', OLDER, {}),
                                ('kernel.old of another major release', OLD14, {}),
                                ('no nextboot', OLD, {'NEXTBOOT': self.path('bin/none')}),
                                ('nextboot fails', OLD, {'NEXTBOOT': failing})):
            with self.subTest(case):
                for name in ('log', 'state/said', 'state/pinned', 'run/kernelfollow.armed', 'nextboot.conf'):
                    self.write(name, '')
                self.kernel('boot/kernel/kernel', NOBRANCH)
                self.kernel('boot/kernel.old/kernel', old)
                self.register('net', OLD14 if old == OLD14 else OLD)
                rc, out, _ = self.follow(TICK='1', **more)
                first = self.lines('log')
                self.assertIn('not rebuilt: ' + self.WHY, '\n'.join(first))
                for _ in range(2):
                    rc, out, _ = self.follow(TICK='1', **more)
                    self.assertEqual(rc, 1, out)
                    self.assertIn('not rebuilt: ' + self.WHY, out)
                    self.assertEqual(self.lines('log'), first, 'a later run logged it again')
                # Follow now, which shows what the run printed on the page
                rc, out, _ = self.follow(ANYWAY='1', **more)
                self.assertIn('not rebuilt: ' + self.WHY, out)
                self.assertEqual(self.lines('log'), first)

    def test_a_fall_back_cleared_by_another_is_armed_again_by_the_next_run(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', OLD)
        self.follow(TICK='1')
        os.remove(self.path('nextboot.conf'))          # os-xgs-npu's follower cleared it
        self.follow(TICK='1')
        self.assertTrue(self.armed())

    def test_a_run_for_one_of_them_does_not_keep_the_others_out_of_the_log(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('first', OLD, critical=False)
        self.register('second', OLD, critical=False)
        self.follow(ONLY='first')
        self.assertNotIn('second.ko', self.read('log'))
        self.follow(TICK='1')
        self.assertIn('second.ko is untouched', self.read('log'))

    def test_the_check_says_what_a_run_would_do_with_the_next_boot(self):
        for old, said in ((OLD, 'DRY=1 - would send the next boot to kernel.old'),
                          (OLDER, 'the next boot will load a module built for another kernel, or none')):
            with self.subTest(old):
                self.kernel('boot/kernel/kernel', NOBRANCH)
                self.kernel('boot/kernel.old/kernel', old)
                self.register('net', OLD)
                self.register('other', OLD, critical=False)
                rc, out, _ = self.follow(DRY='1')
                self.assertEqual(rc, 0, out)
                self.assertEqual(out.count('DRY=1 - would not rebuild it: ' + self.WHY), 2, out)
                self.assertEqual(out.count(said), 1, out)
                self.assertNotIn('would rebuild it for the kernel to follow', out)
                self.assertNotIn('daemon.err', self.read('log'))
                self.assertEqual((self.lines('make.calls'), self.lines('nextboot.calls')), ([], []))
                self.assertFalse(os.path.exists(self.path('state/results/net')))

    def test_the_check_after_a_run_does_not_say_the_fall_back_would_go(self):
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', OLD)
        self.follow()
        self.assertTrue(self.armed())
        rc, out, _ = self.follow(DRY='1')
        self.assertEqual(rc, 0, out)
        self.assertNotIn('would cancel the fall-back', out)
        # a module built by hand for that kernel matches, and then a run would let it go
        self.write('boot/modules/net.ko.kernel', NOBRANCH + '\n')
        rc, out, _ = self.follow(DRY='1')
        self.assertIn('DRY=1 - would cancel the fall-back to kernel.old this plugin set', out)

    def test_force_leaves_a_module_that_matches_it_as_it_is(self):
        self.fetch(works=True)
        self.kernel('boot/kernel/kernel', NOBRANCH)
        self.register('net', NOBRANCH)
        rc, out, _ = self.follow(FORCE='1')
        self.assertEqual(rc, 0, out)
        self.assertIn('not rebuilt, although FORCE=1 asks for it: ' + self.WHY, out)
        self.assertEqual(self.result_of('net')['result'], 'ok')
        self.assertEqual((self.lines('fetch.calls'), self.lines('nextboot.calls')), ([], []))
        rc, out, _ = self.follow()
        self.assertNotIn('not rebuilt', out)

    def test_no_sources_are_removed_while_it_runs(self):
        """Once a kernel has proven itself the sources of the others go: not on a host whose own kernel names no
        commit to keep."""
        for name in ('usr/src-26.7-c962f76493b6/sys/sys/param.h', 'share/kernel-sources/src-c962f76493b6.tar.gz'):
            self.write(name, 'x\n')
        for version, kept in ((NOBRANCH, True), (AFTER, False)):
            with self.subTest(version):
                self.kernel('boot/kernel/kernel', version)
                self.register('net', version)
                rc, out, _ = self.follow(UNAME=self.stub('uname-own', 'echo "%s"' % version), SETTLE='0')
                self.assertEqual(rc, 0, out)
                there = [os.path.exists(self.path(name)) for name in (
                    'usr/src-26.7-c962f76493b6', 'share/kernel-sources/src-c962f76493b6.tar.gz')]
                self.assertEqual(there, [kept, kept])

    def test_the_page_reads_the_same_line(self):
        spec = importlib.util.spec_from_file_location('kernelfollow_status', STATUS)
        st = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(st)
        st.KERNEL, st.WORKPREFIX = self.path('boot/kernel/kernel'), self.path('update')
        for version in (NOBRANCH, NOCOMMIT, NEXT):
            with self.subTest(version):
                self.kernel('boot/kernel/kernel', version)
                self.assertEqual(st.kernel_to_follow()[0], version)

    def test_the_fetcher_by_hand_asks_for_no_branch(self):
        self.stub('fetch', self.record('fetch.calls') + 'exit 1')
        env = dict(self.env(), PATH=self.path('bin') + ':' + os.environ['PATH'], DST=self.path('usr/src'))
        for version, said in ((NOCOMMIT, 'no commit of its sources, in the form this reads, in'),
                              (NOBRANCH, 'cannot find a source revision'),
                              ('FreeBSD 15.1-RELEASE-p9 stable/26.7-beef SMP', 'no commit of its sources')):
            with self.subTest(version):
                p = subprocess.run(['/bin/sh', FETCHER, version], env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn(said, p.stderr)
                self.assertNotIn('SYSDIR=', p.stdout)
        self.assertEqual(self.lines('fetch.calls'), [])


class Kept(Follower):
    """A kernel its owner built from a changed tree, "...-dirty" (2026-12-26): what stands in place of its commit is
    no commit, and its sources are those the owner keeps on the host. fetch-sources.sh itself finds them, the tree or
    an archive with that word in its name, and nothing is asked of the network."""

    TREE = 'usr/src-26.7-dirty'

    def setUp(self):
        super().setUp()
        self.kernel('boot/kernel/kernel', CHANGED)
        self.register('net', OLD)
        self.stub('fetch', self.record('fetch.calls') + 'exit 1')
        # bsdtar takes a pattern of the members to extract as it is, GNU tar only with --wildcards
        self.stub('tar', 'exec %s --wildcards "$@"' % shutil.which('tar'))

    def keep(self, name):
        """what the owner put on the host: the tree, or an archive of it"""
        if name == self.TREE:
            self.write(name + '/sys/sys/param.h', '/* kept by the owner */\n')
            return
        self.write('mine/src/sys/sys/param.h', '/* kept by the owner */\n')
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with tarfile.open(self.path(name), 'w:gz') as t:
            t.add(self.path('mine/src'), arcname='src')

    def real(self, **more):
        """what makes a run use fetch-sources.sh itself"""
        return dict(dict(FETCH=FETCHER, DST=self.path(self.TREE), SRCPOOL2=self.path('project'), ROOM_MB='1',
                         PATH=self.path('bin') + ':' + os.environ['PATH']), **more)

    def forget(self):
        for name in ('usr', 'project', 'share/kernel-sources'):
            shutil.rmtree(self.path(name), ignore_errors=True)
        os.remove(self.path('boot/modules/net.ko.kernel'))      # as it is installed, it cannot be written again
        self.write('boot/modules/net.ko.kernel', OLD + '\n')

    def test_its_modules_are_built_from_the_sources_kept(self):
        for name in (self.TREE, 'share/kernel-sources/stable-26.7-n284176-c962f76493b6-dirty.tar.gz',
                     'share/kernel-sources/dirty.tgz', 'project/my-dirty-tree.tar.gz'):
            for more in ({}, {'NOFETCH': '1'}):
                with self.subTest(name=name, **more):
                    self.keep(name)
                    rc, out, _ = self.follow(**self.real(**more))
                    self.assertEqual(rc, 0, out)
                    self.assertEqual(self.read('boot/modules/net.ko.kernel'), CHANGED + '\n')
                    self.assertEqual(self.lines('make.calls')[-1], 'SYSDIR=%s/sys' % self.path(self.TREE))
                    self.assertEqual(self.result_of('net')['result'], 'built')
                    self.assertFalse(self.armed())
                    self.forget()
        self.assertEqual(self.lines('fetch.calls'), [])

    def test_with_none_kept_it_is_a_kernel_nothing_is_built_for(self):
        self.keep('share/kernel-sources/src-c962f76493b6.tar.gz')       # the commit's, not the changed tree's
        rc, out, _ = self.follow(**self.real())
        self.assertEqual(rc, 1, out)
        self.assertIn('not rebuilt: the kernel to follow names no commit of its sources', out)
        self.assertEqual((self.lines('fetch.calls'), self.lines('make.calls')), ([], []))
        self.assertTrue(self.armed())

    def test_an_archive_that_is_not_one_is_not_made_up_for_by_the_network(self):
        self.write('share/kernel-sources/dirty.tar.gz', 'no archive\n')
        rc, out, _ = self.follow(**self.real())
        self.assertEqual(rc, 1, out)
        self.assertIn('An archive of the tree it was built from goes in %s, any name with dirty in it.'
                      % self.path('share/kernel-sources'), out)
        self.assertEqual((self.lines('fetch.calls'), self.lines('make.calls')), ([], []))
        self.assertTrue(self.armed())

    def test_it_is_followed_while_a_kernel_nothing_is_built_for_is_staged(self):
        self.keep('share/kernel-sources/dirty.tar.gz')
        self.stage(NOBRANCH)
        rc, out, _ = self.follow(**self.real())
        self.assertEqual(rc, 0, out)
        self.assertIn('kernel no module is built for: %s (staged' % NOBRANCH, out)
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), CHANGED + '\n')

    def test_its_sources_stay_once_it_has_proven_itself(self):
        """Its own by either name, the commit's and that word's; those of other kernels go."""
        own = ('share/kernel-sources/dirty.tar.gz', 'share/kernel-sources/src-c962f76493b6.tar.gz',
               'usr/src-26.7-c962f76493b6/sys/sys/param.h', self.TREE + '/sys/sys/param.h')
        others = ('share/kernel-sources/src-abbbe67a45e7.tar.gz', 'usr/src-26.7-abbbe67a45e7/sys/sys/param.h')
        for kept in (True, False):
            with self.subTest(kept=kept):
                for name in own + others:
                    self.write(name, 'x\n')
                if not kept:
                    os.remove(self.path(own[0]))
                    shutil.rmtree(self.path(self.TREE))
                self.write('boot/modules/net.ko.kernel', CHANGED + '\n')
                rc, out, _ = self.follow(**self.real(UNAME=self.stub('uname-own', 'echo "%s"' % CHANGED), SETTLE='0'))
                self.assertEqual(rc, 0, out)
                self.assertEqual([os.path.exists(self.path(name)) for name in own], [kept, True, True, kept])
                self.assertEqual([os.path.exists(self.path(name)) for name in others], [False, False])

    def test_the_fetcher_asked_only_whether_they_are_here(self):
        def looks(version, **more):
            p = subprocess.run(['/bin/sh', FETCHER, version], env=dict(self.env(), LOOK='1', **self.real(**more)),
                               text=True, capture_output=True, timeout=30)
            return p.returncode
        self.assertEqual(looks(CHANGED), 1)
        self.keep('share/kernel-sources/dirty.tar.gz')
        # as much room as the disk will never have: none is asked for, as nothing is written
        self.assertEqual(looks(CHANGED, ROOM_MB='999999999'), 0)
        self.assertFalse(os.path.exists(self.path(self.TREE)), 'it unpacked the archive')
        self.forget()
        self.keep(self.TREE)
        self.assertEqual(looks(CHANGED), 0)
        self.assertEqual(looks(NOCOMMIT), 1)
        self.assertEqual(self.lines('fetch.calls'), [])


class Record(Follower):
    """What follow.sh records of each module for the page and status.py: since 2026-11-17 built_at, the time
    it last built and installed the module, carried from each run's record to the next while the module is
    installed. Until then the five-minute run's "ok" replaced the record that said "built", its time with
    it, and nothing kept when a module had been built. And since the same day the module itself, the time
    carried only from a record of that same module."""

    T = 1763370000

    def test_the_time_of_a_build_stays_through_the_runs_after_it(self):
        self.fetch(works=True)
        self.register('net', OLD)
        self.at(self.T)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read('boot/modules/net.ko.kernel'), NEXT + '\n')
        rec = self.result_of('net')
        self.assertEqual((rec['result'], rec['at'], rec['built_at']), ('built', str(self.T), str(self.T)))
        self.at(self.T + 300)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        rec = self.result_of('net')
        self.assertEqual((rec['result'], rec['at'], rec['built_at']), ('ok', str(self.T + 300), str(self.T)))

    def test_a_rebuild_that_fails_keeps_the_time_of_the_last_build(self):
        self.register('net', OLD)
        self.write('state/results/net', 'name=net\nmodule=%s\nresult=ok\nmessage=matches the kernel to follow\n'
                                        'target=%s\nat=%d\nbuilt_at=%d\n'
                   % (self.path('boot/modules/net.ko'), OLD, self.T - 600, self.T - 86400))
        self.at(self.T)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 1, out)
        rec = self.result_of('net')
        self.assertEqual((rec['result'], rec['at'], rec['built_at']), ('failed', str(self.T), str(self.T - 86400)))

    def test_a_registration_whose_module_changed_is_not_said_to_be_built_when_the_one_before_was(self):
        """The record names its module (2026-11-17): a registration's MODULE changed to another file,
        installed and stamped by its own package, takes no build time from the record of the file it
        named before."""
        self.fetch(works=True)
        self.register('hello', OLD)
        self.at(self.T)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        rec = self.result_of('hello')
        self.assertEqual((rec['module'], rec['result'], rec['built_at']),
                         (self.path('boot/modules/hello.ko'), 'built', str(self.T)))
        # the plugin now names hello2.ko, which its package installed, built for the kernel to follow
        conf = self.read('confd/hello.conf').replace('/hello.ko', '/hello2.ko')
        self.write('confd/hello.conf', conf)
        self.write('boot/modules/hello2.ko', 'ELF hello2\n')
        self.write('boot/modules/hello2.ko.kernel', NEXT + '\n')
        self.at(self.T + 300)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        rec = self.result_of('hello')
        self.assertEqual((rec['module'], rec['result'], rec['at'], rec['built_at']),
                         (self.path('boot/modules/hello2.ko'), 'ok', str(self.T + 300), ''))

    def test_a_module_that_is_not_installed_carries_no_build_time(self):
        self.register('gone', None)
        self.write('state/results/gone', 'name=gone\nresult=built\nmessage=rebuilt for the kernel to follow\n'
                                         'target=%s\nat=%d\nbuilt_at=%d\n' % (OLD, self.T - 600, self.T - 600))
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        rec = self.result_of('gone')
        self.assertEqual((rec['result'], rec['built_at']), ('skipped', ''))


class Status(Follower):
    """status.py's modules (2026-11-17): who follows each, what that follower last found or did with it and
    when it last built it, from that follower's own record - this plugin's results/<name>, or os-xgs-npu's
    follower's kernel-follow.result for octep.ko and npuep.ko where that follower is installed. Until then
    os-xgs-npu's modules carried their stamps alone, and a registration of either this plugin's "skipped"."""

    T = 1763370000

    def status(self):
        """status.py's answer, its paths moved into the made-up host"""
        spec = importlib.util.spec_from_file_location('kernelfollow_status', STATUS)
        st = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(st)
        st.CONFD, st.STATE = self.path('confd'), self.path('state')
        st.SRCPOOL, st.CONF = self.path('share/kernel-sources'), self.path('config.xml')
        st.KERNEL, st.WORKPREFIX = self.path('boot/kernel/kernel'), self.path('update')
        st.PROJECT = self.path('octep/kernel-follow.sh')
        st.PROJECT_MODULES = tuple(self.path('boot/modules/%s.ko' % m) for m in ('octep', 'npuep'))
        st.PROJECT_RESULT = self.path('os-xgs-npu/kernel-follow.result')
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            st.main()
        return json.loads(printed.getvalue())

    def os_xgs_npu(self, installed=True, **record):
        """os-xgs-npu installed: its follower, and its octep.ko built for the kernel to follow unless
        installed is False; and its follower's record, KEY=value a line, where one is given"""
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed\n')
        if installed:
            self.write('boot/modules/octep.ko', 'ELF octep\n')
            self.write('boot/modules/octep.ko.kernel', NEXT + '\n')
        if record:
            self.write('os-xgs-npu/kernel-follow.result', ''.join('%s=%s\n' % kv for kv in record.items()))

    def test_a_module_this_plugin_built_says_when_and_what_its_last_run_did(self):
        self.fetch(works=True)
        self.register('net', OLD)
        self.at(self.T)
        self.follow()
        self.at(self.T + 300)
        self.follow()
        m = self.status()['modules'][0]
        self.assertEqual((m['name'], m['followed_by'], m['matches'], m['built_at']),
                         ('net', 'this plugin', True, self.T))
        self.assertEqual(m['last'], {'result': 'ok', 'message': 'matches the kernel to follow', 'target': NEXT,
                                     'at': self.T + 300})

    def test_a_module_that_is_not_installed_has_no_build_time(self):
        # a record left from before the module was taken away by hand
        self.register('gone', None)
        self.write('state/results/gone', 'name=gone\nresult=built\nmessage=rebuilt for the kernel to follow\n'
                                         'target=%s\nat=%d\nbuilt_at=%d\n' % (NEXT, self.T, self.T))
        m = self.status()['modules'][0]
        self.assertEqual((m['installed'], m['built_at'], m['last']['result']), (False, None, 'built'))

    def test_os_xgs_npu_s_module_carries_its_own_follower_s_record(self):
        self.os_xgs_npu(module=self.path('boot/modules/octep.ko'), result='built',
                        message='rebuilt for the kernel to follow', target=NEXT, at=self.T, built_at=self.T)
        s = self.status()
        self.assertEqual(len(s['project_modules']), 1, s['project_modules'])
        m = s['project_modules'][0]
        self.assertEqual((m['module'], m['followed_by'], m['matches'], m['built_at']),
                         (self.path('boot/modules/octep.ko'), 'os-xgs-npu', True, self.T))
        self.assertEqual(m['last'], {'result': 'built', 'message': 'rebuilt for the kernel to follow',
                                     'target': NEXT, 'at': self.T})

    def test_a_record_of_another_module_is_not_taken_for_it(self):
        self.os_xgs_npu(module=self.path('boot/modules/npuep.ko'), result='failed',
                        message='could not get kernel sources for ' + NEXT, target=NEXT, at=self.T, built_at=self.T)
        m = self.status()['project_modules'][0]
        self.assertEqual((m['followed_by'], m['built_at']), ('os-xgs-npu', None))
        self.assertEqual(m['last'], {'result': None, 'message': None, 'target': None, 'at': None})

    def test_with_no_record_of_its_follower_nothing_is_made_up(self):
        # os-xgs-npu from before its follower kept one
        self.os_xgs_npu()
        m = self.status()['project_modules'][0]
        self.assertEqual((m['followed_by'], m['matches'], m['built_at']), ('os-xgs-npu', True, None))
        self.assertEqual(m['last'], {'result': None, 'message': None, 'target': None, 'at': None})

    def test_a_registration_os_xgs_npu_follows_reads_that_follower_s_record(self):
        self.register('octep', NEXT)
        self.os_xgs_npu(module=self.path('boot/modules/octep.ko'), result='ok',
                        message='matches the kernel to follow', target=NEXT, at=self.T, built_at=self.T - 3600)
        rc, out, _ = self.follow()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.result_of('octep')['result'], 'skipped')
        m = self.status()['modules'][0]
        self.assertEqual((m['name'], m['followed_by'], m['built_at']), ('octep', 'os-xgs-npu', self.T - 3600))
        self.assertEqual(m['last'], {'result': 'ok', 'message': 'matches the kernel to follow', 'target': NEXT,
                                     'at': self.T})


class Check(Follower):
    """The page's Check - DRY=1 - on a host where nothing is registered with this plugin (2026-11-30).
    Until then it printed nothing there: on an XGS 3300 whose octep.ko os-xgs-npu's own follower follows,
    right after an update of OPNsense, the page showed no answer at all. It says now that nothing is
    registered, the kernel to follow and, where os-xgs-npu's follower is installed, each of its modules
    against that kernel - on the screen only, while the five-minute run stays one directory listing. Only
    what the stamp says of those modules, and nothing of what that follower would do with the boot."""

    def os_xgs_npu(self, stamp):
        """os-xgs-npu installed, its octep.ko stamped for the kernel given - or with no stamp, for None"""
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed\n')
        self.write('boot/modules/octep.ko', 'ELF octep\n')
        if stamp is not None:
            self.write('boot/modules/octep.ko.kernel', stamp + '\n')

    def check(self):
        rc, out, _ = self.follow(DRY='1')
        self.assertEqual(rc, 0, out)
        return out

    def assertChangedNothing(self, state=()):
        self.assertEqual(self.read('log'), '', 'it logged')
        self.assertEqual(self.lines('nextboot.calls'), [], 'it touched nextboot')
        self.assertEqual(self.lines('fetch.calls'), [], 'it fetched sources')
        self.assertEqual(self.lines('make.calls'), [], 'it built a module')
        self.assertEqual(sorted(os.listdir(self.path('state'))), sorted(state), 'it wrote into its state')

    def test_os_xgs_npu_s_module_matching_the_kernel_to_follow_is_said_to(self):
        self.os_xgs_npu(NEXT)
        out = self.check()
        self.assertIn('no module is registered with this plugin', out)
        self.assertIn('kernel to follow: %s (%s)' % (NEXT, self.path('boot/kernel/kernel')), out)
        self.assertIn('octep.ko: %s, followed by os-xgs-npu\'s own follower here' %
                      self.path('boot/modules/octep.ko'), out)
        self.assertIn('  stamp: ' + NEXT, out)
        self.assertIn('  matches the kernel to follow', out)
        self.assertTrue(out.rstrip().endswith('DRY=1 - nothing changed'), out)
        self.assertChangedNothing()

    def test_os_xgs_npu_s_module_stamped_for_the_kernel_before_is_said_to_be_left_to_its_follower(self):
        self.os_xgs_npu(OLD)
        out = self.check()
        self.assertIn("  stamp: %s\n  stamped for another kernel than the one to follow; left to os-xgs-npu's "
                      'follower\n' % OLD, out)
        self.assertNotIn('matches the kernel to follow', out)
        # what that follower does with the boot is its own judgement, and not read here
        self.assertNotIn('kernel.old', out)
        self.assertChangedNothing()

    def test_across_a_major_release_no_boot_to_kernel_old_is_promised(self):
        # 26.1 to 26.7: the module built for FreeBSD 14.3, the kernel to follow 15.1 - os-xgs-npu's
        # follower sends no boot to kernel.old across a major release
        self.os_xgs_npu(OLD14)
        out = self.check()
        self.assertIn("  stamped for another kernel than the one to follow; left to os-xgs-npu's follower", out)
        self.assertNotIn('kernel.old', out)
        self.assertChangedNothing()

    def test_a_module_with_no_stamp_is_not_said_to_be_built_for_another_kernel(self):
        self.os_xgs_npu(None)
        out = self.check()
        self.assertIn("  stamp: <none>\n  no stamp beside it, so the kernel it is built for is not known here; "
                      "left to os-xgs-npu's follower\n", out)
        self.assertNotIn('another kernel', out)
        self.assertChangedNothing()

    def test_a_fall_back_this_plugin_set_before_is_said_and_not_logged(self):
        # the last registration taken away while this plugin's marks of a fall-back were set: what the next
        # run does of it (Unregistered, below)
        self.write('state/pinned', OLD + '\n')
        self.write('run/kernelfollow.armed', '%s|%s\n' % (NEXT, BOOTED))
        for stamp, said in ((NEXT, 'DRY=1 - would cancel the fall-back to kernel.old this plugin set'),
                            (OLD, 'DRY=1 - would leave the fall-back to kernel.old for octep.ko, built for ' + OLD)):
            self.os_xgs_npu(stamp)
            out = self.check()
            self.assertIn(said + '\n', out)
            self.assertChangedNothing(state=['pinned'])
            self.assertEqual(self.read('run/kernelfollow.armed'), '%s|%s\n' % (NEXT, BOOTED))

    def test_a_kernel_it_cannot_read_with_nothing_registered_is_said_and_not_logged(self):
        os.remove(self.path('boot/kernel/kernel'))
        out = self.check()
        self.assertIn('cannot read a kernel version from a staged set or from %s; nothing to follow' %
                      self.path('boot/kernel/kernel'), out)
        self.assertChangedNothing()

    def test_a_kernel_still_staged_is_the_one_it_is_checked_against(self):
        self.os_xgs_npu(NEXT)
        newer = 'FreeBSD 15.1-RELEASE-p7 stable/26.7-n284337-9d35d0d196e4 SMP'
        self.stage(newer)
        out = self.check()
        self.assertIn('kernel to follow: %s (staged, waiting to be applied)' % newer, out)
        self.assertIn('stamped for another kernel than the one to follow', out)
        self.assertChangedNothing()

    def test_without_os_xgs_npu_it_says_that_nothing_is_registered(self):
        out = self.check()
        self.assertIn('no module is registered with this plugin (%s holds no .conf)' % self.path('confd'), out)
        self.assertNotIn('octep.ko', out)
        self.assertChangedNothing()

    def test_the_five_minute_run_with_nothing_registered_still_reads_no_kernel_and_says_nothing(self):
        self.os_xgs_npu(OLD)
        rc, out, _ = self.follow(TICK='1')
        self.assertEqual((rc, out), (0, ''))
        self.assertChangedNothing()

    def test_with_a_module_registered_os_xgs_npu_s_are_said_after_it(self):
        self.os_xgs_npu(NEXT)
        self.register('net', OLD)
        out = self.check()
        self.assertNotIn('no module is registered', out)
        self.assertLess(out.index('DRY=1 - would rebuild it for the kernel to follow'),
                        out.index("octep.ko: %s, followed by os-xgs-npu's own follower here" %
                                  self.path('boot/modules/octep.ko')))
        self.assertIn('  matches the kernel to follow', out)


class Unregistered(Follower):
    """The last registration taken away after its module, which the network needs, could not be rebuilt and
    the next boot was sent to kernel.old (2026-12-26): nothing here needs that fall-back, and the next run
    lets it go with its marks - a five-minute run, or the stop hook's PINONLY=1. Until then a run with
    nothing registered ended before it: the next boot took kernel.old, and the page said for as long as
    nothing was registered that a module could not be rebuilt."""

    CLEARED = 'the fall-back to kernel.old this plugin set is cleared; the next boot takes /boot/kernel'

    def setUp(self):
        super().setUp()
        self.register('net', OLD)
        rc, out, _ = self.follow(TICK='1')
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.armed())
        self.assertEqual(self.read('state/pinned'), NEXT + '\n')
        os.remove(self.path('confd/net.conf'))
        for name in ('log', 'nextboot.calls', 'fetch.calls', 'state/said'):
            if os.path.exists(self.path(name)):
                os.remove(self.path(name))

    def assertNothingLeft(self):
        """and the runs after it are a directory listing again"""
        self.assertEqual(self.marks(), [])
        before = self.read('log')
        for more in ({'TICK': '1'}, {}):
            self.assertEqual(self.follow(**more)[:2], (0, ''))
        self.assertEqual(self.follow(PINONLY='1')[:2], (3, ''))
        self.assertEqual((self.read('log'), self.lines('fetch.calls')), (before, []))

    def test_the_next_five_minute_run_lets_it_go(self):
        rc, out, _ = self.follow(TICK='1')
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.lines('nextboot.calls'), ['-D'])
        self.assertFalse(self.armed())
        self.assertEqual(self.lines('log'), ['-t kernelfollow -p daemon.notice ' + self.CLEARED])
        self.assertNothingLeft()

    def test_the_stop_hook_before_it_does_too(self):
        rc, out, _ = self.follow(PINONLY='1')
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.lines('nextboot.calls'), ['-D'])
        self.assertFalse(self.armed())
        self.assertNothingLeft()
        self.assertEqual(self.stop(limit=20)[0], 0)
        self.assertNotIn('at shutdown:', self.read('log'))

    def test_the_boot_it_steered_is_over_and_the_mark_goes(self):
        # nextboot(8) is spent by the boot it steers; what is left is the page's warning
        os.remove(self.path('nextboot.conf'))
        os.remove(self.path('run/kernelfollow.armed'))
        rc, out, _ = self.follow(TICK='1')
        self.assertEqual(rc, 0, out)
        self.assertNothingLeft()

    def test_switched_off_in_the_settings_it_goes_as_well(self):
        rc, out, _ = self.follow(ENABLED='0', TICK='1')
        self.assertEqual(rc, 0, out)
        self.assertFalse(self.armed())
        self.assertNotIn('switched off', self.read('log') + out)
        self.assertNothingLeft()

    def test_for_a_module_os_xgs_npu_follows_the_marks_alone_go(self):
        self.write('octep/kernel-follow.sh', '# os-xgs-npu is installed\n')
        self.write('boot/modules/octep.ko', 'ELF octep\n')
        self.write('boot/modules/octep.ko.kernel', OLD + '\n')
        for more, status in (({'TICK': '1'}, 0), ({'PINONLY': '1'}, 3)):
            with self.subTest(more):
                self.write('state/pinned', NEXT + '\n')
                rc, out, _ = self.follow(**more)
                self.assertEqual(rc, status, out)
                self.assertTrue(self.armed(), 'the fall-back os-xgs-npu needs is gone')
                self.assertEqual((self.lines('nextboot.calls'), self.marks()), ([], []))
                self.assertIn('it stays for octep.ko', self.read('log'))

    def test_a_next_boot_somebody_set_since_stays(self):
        kept = 'nextboot_enable="YES"\nkernel="kernel.k1"\n'
        self.write('nextboot.conf', kept)
        rc, out, _ = self.follow(TICK='1')
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.read('nextboot.conf'), self.lines('nextboot.calls')), (kept, []))
        self.assertNothingLeft()

    def test_one_that_cannot_be_let_go_is_said_once_and_tried_again(self):
        leaves = self.stub('nextboot-leaves', self.record('nextboot.calls') + 'exit 0')
        for _ in range(3):
            rc, out, _ = self.follow(NEXTBOOT=leaves, TICK='1')
            self.assertEqual(rc, 0, out)
            self.assertEqual(self.marks(), ['state/pinned', 'run/kernelfollow.armed'])
        self.assertEqual(self.lines('nextboot.calls'), ['-D'] * 3)
        self.assertEqual(self.lines('log'), [
            '-t kernelfollow -p daemon.err %s -D did not remove %s, so the next boot still takes /boot/kernel.old'
            % (leaves, self.path('nextboot.conf'))])
        self.follow(TICK='1')
        self.assertFalse(self.armed())
        self.assertEqual(self.lines('log')[1:], ['-t kernelfollow -p daemon.notice ' + self.CLEARED])
        self.assertNothingLeft()

    def test_another_module_registered_still_needs_it(self):
        self.register('other', OLD)
        rc, out, _ = self.follow(PINONLY='1')
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.armed())
        self.assertEqual(self.marks(), ['state/pinned', 'run/kernelfollow.armed'])

    def test_a_kernel_it_cannot_read_changes_nothing(self):
        os.remove(self.path('boot/kernel/kernel'))
        for more, status in (({'TICK': '1'}, 0), ({'PINONLY': '1'}, 1)):
            with self.subTest(more):
                rc, out, _ = self.follow(**more)
                self.assertEqual(rc, status, out)
                self.assertTrue(self.armed())
                self.assertEqual(self.marks(), ['state/pinned', 'run/kernelfollow.armed'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
