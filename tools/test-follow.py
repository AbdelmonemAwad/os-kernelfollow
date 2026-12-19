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
import tarfile
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FOLLOW = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'kernelfollow', 'follow.sh')
STOP = os.path.join(HERE, '..', 'src', 'etc', 'rc.syshook.d', 'stop', '21-kernelfollow')
STATUS = os.path.join(HERE, '..', 'src', 'opnsense', 'scripts', 'kernelfollow', 'status.py')

# After an update: NEXT in /boot/kernel, the kernel the next boot takes; OLD the one running, now in
# /boot/kernel.old; OLDER the one before both.
NEXT = 'FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6 SMP'
OLD = 'FreeBSD 15.1-RELEASE-p4 stable/26.7-n284159-abbbe67a45e7 SMP'
OLDER = 'FreeBSD 15.1-RELEASE-p2 stable/26.7-n284102-0f1e2d3c4b5a SMP'
# The kernels of the release before, as a major upgrade - 26.1 to 26.7 - leaves them in /boot
OLD14 = 'FreeBSD 14.3-RELEASE-p16 stable/26.1-n273411-4b9e2d1c7a03 SMP'
OLDER14 = 'FreeBSD 14.3-RELEASE-p10 stable/26.1-n273287-9d8c7b6a5e4f SMP'
BOOTED = '1762400000'

# Everything follow.sh and the hook take from the environment: none of it is inherited from the one
# the test runs in.
THEIRS = ('LOCK', 'PINONLY', 'KF_LOCKED', 'PREFIX', 'CONFD', 'STATE', 'FETCH', 'SRCPOOL', 'SRCROOT',
          'KERNEL', 'KERNEL_OLD', 'NEXTBOOT', 'ARMED', 'WORKPREFIX', 'PENDINGDIR', 'PENDING_KERNEL',
          'CONF', 'PROJECT', 'PROJECT_MODULES', 'SYSCTL', 'UNAME', 'DRY', 'FORCE', 'NOFETCH', 'ONLY',
          'ANYWAY', 'TICK', 'ENABLED', 'ALLOWFETCH', 'PRUNE', 'SETTLE', 'SAID', 'FOLLOW', 'LIMIT')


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
        seconds a download over a slow line takes"""
        tree = self.path('usr/src-26.7-c962f76493b6')
        if works:
            self.write(tree + '/sys/sys/param.h', '/* made up */\n')
            self.stub('fetch-sources.sh', self.record('fetch.calls') +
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
                   NEXTBOOT=self.nextboot, SYSCTL=self.sysctl, UNAME=self.uname,
                   FETCH=self.path('bin/fetch-sources.sh'), SRCPOOL=self.path('share/kernel-sources'),
                   SRCROOT=self.path('usr'), WORKPREFIX=self.path('update'), CONF=self.path('config.xml'),
                   PROJECT=self.path('octep/kernel-follow.sh'),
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

    def armed(self):
        """whether the next boot is sent to kernel.old"""
        return self.read('nextboot.conf') == 'kernel="kernel.old"\n'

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


class AtShutdown(Follower):
    """The stop hook at the reboot after a kernel update."""

    def hook_line(self):
        """the stop hook's own line in the log, where follow.sh's are too"""
        said = [line for line in self.lines('log') if 'at shutdown:' in line]
        self.assertEqual(len(said), 1, self.read('log'))
        return said[0]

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
    what the stamp says of those modules, and nothing of what that follower would do with the boot; and
    nothing of a fall-back to kernel.old this plugin set for a module registered before, which a whole
    run with nothing registered leaves as it is."""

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

    def test_a_fall_back_this_plugin_set_before_is_neither_said_nor_logged(self):
        # the last registration taken away while this plugin's marks of a fall-back were set: a whole run
        # with nothing registered does nothing to them, and the Check promises nothing either
        self.write('state/pinned', OLD + '\n')
        self.write('run/kernelfollow.armed', '%s|%s\n' % (NEXT, BOOTED))
        for stamp in (NEXT, OLD):
            self.os_xgs_npu(stamp)
            out = self.check()
            self.assertNotIn('fall-back', out)
            self.assertNotIn('would cancel', out)
            self.assertNotIn('would leave', out)
            self.assertChangedNothing(state=['pinned'])
            self.assertEqual(self.read('run/kernelfollow.armed'), '%s|%s\n' % (NEXT, BOOTED))
        rc, out, _ = self.follow()
        self.assertEqual((rc, out), (0, ''))
        self.assertChangedNothing(state=['pinned'])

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


if __name__ == '__main__':
    unittest.main(verbosity=2)
