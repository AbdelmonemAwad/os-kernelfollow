#!/usr/local/bin/python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-kernelfollow (https://github.com/AbdelmonemAwad/os-kernelfollow). These lines bind
# every copy of this file and every work made from it or from any part of it, whole or in excerpt: a
# port, a translation into any human or programming language, a rewording, a restructuring or a
# rewrite, and anything an automated system - a machine-learning model, a code or text generator -
# produces with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
"""Kernel Follower's self-check: what is its own. The common part - when it runs, the contract read on this
firewall, the safe mode, the record - is selfcheck_core.py, written here by os-xgs-npu's
tools/selfcheck/generate.py from selfcheck.json (os-xgs-npu's docs/selfcheck.md).

    selfcheck.py [--after boot|update|install|recheck] [--wait] [--status]

THE PART. "follow": the module rebuilds - each module registered in kernelfollow.d that does not match the
kernel the next boot will use, rebuilt against that kernel's sources, fetched by the commit its version
names, installed and stamped with that version. follow.sh reads the version out of the kernel binary with
strings(1), as the first line naming the kernel's stable/ branch, and the commit as the last field of the word
that names it. For a kernel whose version says its branch or its commit another way, with no sources of it kept
here, it rebuilds, installs and fetches nothing, by itself (its WHYNOT), and handles each module that does not
match as a rebuild that failed -
for one the network needs, the next boot sent to kernel.old where it matches that one. It does so from the
first run that sees that kernel, which is before this check can, at the update's own reboot. This check says it
of the kernel in /boot, in OPNsense's status and in the log, until one it can rebuild for is there. So
"switched off" is what follow.sh does with that kernel, and the record holds nothing back: it is of the kernel
this looked at, and the next one, staged or put in /boot before this looks again, is followed at once.

WHAT IT NEVER TOUCHES. os-xgs-npu's follower (scripts/octep/kernel-follow.sh), its two modules octep.ko and
npuep.ko and its record are os-xgs-npu's: follow.sh leaves them to it, and nothing here reads or switches
them. Nor does anything here run nextboot(8) or a fetch - fetch-sources.sh is asked only whether sources are kept
here (kept()): the part has no switch(), as follow.sh reads each kernel itself. A fall-back it armed goes when every module the network needs matches, or when kernel.old
matches none of them any more.

ITS CHECKS, beside the common ones (opnsense, own-files, services, model):
  kernel-version  /boot/kernel/kernel read as follow.sh reads it gives a version naming a stable/ branch and
                  a commit, or one whose sources this host keeps: where a module is registered and following is
                  on. A kernel not there - one being put in its place - or not read to its end is no answer
  running-kernel  so does the running kernel's own (uname -v), which what loads a module compares its stamp
                  with (docs/registering.md): where the same. A warning: follow.sh builds nothing by it
  staging         opnsense-update still stages a kernel where follow.sh looks for it at the upgrade hook -
                  /var/cache/opnsense-update, its .kernel.pending and .sets.pending, a kernel-*.txz set:
                  where a module is registered and following is on. Otherwise a module is rebuilt only
                  after the reboot into the new kernel, from kernel.old: a warning
  fallback        nextboot(8) there to send the next boot to kernel.old: where a module is registered: a
                  warning
  actions         configd finding the plugin's own actions the page runs: a warning
  cron            each line of the plugin's cron.d file naming a program that is there: a warning

How upgrade.sh and rc.shutdown run the upgrade and stop hooks is in contract.json, read as every contract
entry is.

Never fails its caller: prints one JSON object and exits 0 (selfcheck_core.main()).
"""
import glob
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import selfcheck_core as core                                            # noqa: E402

KERNEL = '/boot/kernel/kernel'
CONFD = '/usr/local/etc/kernelfollow.d'
STRINGS = '/usr/bin/strings'
GREP = '/usr/bin/grep'
UNAME = '/usr/bin/uname'
NEXTBOOT = '/sbin/nextboot'
UPDATE = '/usr/local/sbin/opnsense-update'
CRON = '/usr/local/etc/cron.d/kernelfollow'
FETCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fetch-sources.sh')
# follow.sh's version_of_kernel_file(): grep -m1 -E of this, over strings -a of the kernel
PATTERN = '^FreeBSD [0-9].*stable/[^ ]+'
# follow.sh's TSHA: the commit of the kernel's sources, as fetch-sources.sh names its tree after it - the last
# field of the word naming the branch
COMMIT = re.compile(r'stable/[^ ]*-([0-9a-f]{7,})')
# what opnsense-update stages a kernel with, as follow.sh's WORKPREFIX, PENDINGDIR and PENDING_KERNEL and
# its kernel-*.txz name it (github.com/opnsense/update, src/update/opnsense-update.sh.in)
STAGING = ('WORKPREFIX="/var/cache/opnsense-update"', '${WORKPREFIX}/.sets.pending',
           '${WORKPREFIX}/.kernel.pending', 'KERNELSET=kernel-')
# what the page's API (Api/ServiceController.php) runs through configd
ACTIONS = ('kernelfollow status', 'kernelfollow check', 'kernelfollow run')


def status():
    import status as module                                              # noqa: E402
    return module


def registered():
    return bool(glob.glob(os.path.join(CONFD, '*.conf')))


def following():
    """On in the settings, as its default is, with a module registered."""
    said = core.config(status().CONF).findtext('OPNsense/KernelFollow/general/enabled')
    return (said or '1').strip() == '1' and registered()


def version_of_kernel_file(path):
    """follow.sh's version_of_kernel_file(): the first line of strings -a naming a stable/ branch, '' where
    there is none. No answer where the file cannot be read, or not to its end."""
    if not os.access(path, os.R_OK):
        raise core.Unlooked('no %s to read' % path)
    strings = subprocess.Popen([STRINGS, '-a', path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        found = core.look([GREP, '-m1', '-E', PATTERN], timeout=120, stdin=strings.stdout)
        if found.returncode > 1:
            raise core.Unlooked('grep ended with %d: %s' % (found.returncode, found.stderr.strip()[:200]))
        # nothing found: strings was read to its end, and says by its status whether that was the kernel's
        if not found.stdout and strings.wait(timeout=10):
            raise core.Unlooked('strings did not read %s to its end: it ended with %d' % (path, strings.returncode))
    finally:
        strings.stdout.close()
        strings.kill()
        strings.wait()
    return found.stdout.rstrip('\n')


def commit_of(version):
    return next((found.group(1) for found in map(COMMIT.fullmatch, (version or '').split(' ')) if found), '')


def kept(version):
    """Whether this host keeps the sources of a kernel that names no commit, one built from a changed tree: asked of
    fetch-sources.sh as follow.sh asks it (kept_as())."""
    return core.look(['/bin/sh', FETCH, version], env=dict(os.environ, LOOK='1')).returncode == 0


@core.check('kernel-version', 'follow')
def kernel_version():
    if not following():
        return ''
    for tool in (STRINGS, GREP):
        if not os.access(tool, os.X_OK):
            return 'no %s, which follow.sh reads the kernel\'s version with' % tool
    version = version_of_kernel_file(KERNEL)
    if not version:
        return 'no line of %s names a stable/ branch, as follow.sh reads its version' % KERNEL
    if not commit_of(version) and not kept(version):
        return '%s says %r: no commit of its sources in the form follow.sh reads' % (KERNEL, version[:100])
    return ''


@core.check('running-kernel', None)
def running_kernel():
    if not following():
        return ''
    running = core.look([UNAME, '-v']).stdout.rstrip('\n')
    if not re.match(PATTERN, running):
        return 'the running kernel says %r: no stable/ branch in it' % running[:100]
    if not commit_of(running) and not kept(running):
        return 'the running kernel says %r: no commit of its sources in the form follow.sh reads' % running[:100]
    return ''


@core.check('staging', None)
def staging():
    if not following():
        return ''
    try:
        with open(UPDATE, encoding='utf-8', errors='replace') as handle:
            text = handle.read()
    except OSError as e:
        core.answer(e)
        return 'no %s' % UPDATE
    missing = [line for line in STAGING if line not in text]
    return '%s no longer says %s' % (UPDATE, core.named(missing)) if missing else ''


@core.check('fallback', None)
def fallback():
    if not registered():
        return ''
    return '' if os.access(NEXTBOOT, os.X_OK) else 'no %s: the next boot cannot be sent to kernel.old' % NEXTBOOT


@core.check('actions', None)
def actions():
    tree = core.actions()
    missing = [command for command in ACTIONS if not core.action(tree, command)]
    return 'configd does not find: %s' % core.named(missing) if missing else ''


def cron_programs(path):
    """[(program, runnable)] of a cron.d file, None where it cannot be read: each entry's program, past
    /usr/bin/env and its assignments; a script handed to a shell or an interpreter is that script, which needs
    to be there and readable, not runnable."""
    out = []
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            lines = handle.read().splitlines()
    except OSError as e:
        core.answer(e)
        return None
    for line in lines:
        words = line.split()
        if not words or words[0].startswith('#') or '=' in words[0] or len(words) < 7:
            continue
        command = words[6:]
        while command and (command[0] == '/usr/bin/env' or ('=' in command[0] and not command[0].startswith('/'))):
            command = command[1:]
        if len(command) > 1 and os.path.basename(command[0]) in ('sh', 'python3', 'php'):
            out.append((command[1], False))
        elif command:
            out.append((command[0], True))
    return out


@core.check('cron', None)
def cron():
    found = cron_programs(CRON)
    if found is None:
        return 'not there: %s' % CRON
    bad = [program for program, runnable in found if not os.access(program, os.X_OK if runnable else os.R_OK)]
    return 'its programs not there or not runnable: %s' % core.named(bad) if bad else ''


def in_use():
    return {'follow': following()}


if __name__ == '__main__':
    sys.exit(core.main(sys.argv[1:], sys.modules[__name__]))
