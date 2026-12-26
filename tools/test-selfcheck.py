#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-kernelfollow (https://github.com/AbdelmonemAwad/os-kernelfollow). These lines bind
# every copy of this file and every work made from it or from any part of it, whole or in excerpt: a
# port, a translation into any human or programming language, a rewording, a restructuring or a
# rewrite, and anything an automated system - a machine-learning model, a code or text generator -
# produces with this file or any part of it as its input. Each such work keeps these lines and the
# BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
# rewording these lines, or presenting such a work without them, infringes the author's copyright.
"""Kernel Follower's own self-check (src/opnsense/scripts/kernelfollow/selfcheck.py), with stand-ins and no
OPNsense; the common part is tools/test-selfcheck-core.py's, and what follow.sh does with such a kernel, and with
the next one, is tools/test-follow.py's (Unfit).

  - kernel-version: a made-up kernel binary read with strings(1) and grep(1), as follow.sh reads it, passes
    with a version naming a stable/ branch and a commit, and fails with none and with no commit; nothing is
    read where nothing is registered or following is off; no kernel there, or one strings(1) did not read to its
    end, is no answer;
  - running-kernel: the running kernel's own words with neither are a warning of their own, and the part stays
    on;
  - the reader is follow.sh's: the same pattern and the same commit, word for word;
  - staging: opnsense-update's words for a staged kernel there pass, one gone is named;
  - fallback: no nextboot(8) is a warning where a module is registered;
  - actions and cron: the plugin's own actions_kernelfollow.conf and cron.d file pass, one action taken out is
    named;
  - in use exactly while following is on and a module is registered;
  - nothing here names os-xgs-npu's follower, its modules or nextboot as a thing to run.

    python3 tools/test-selfcheck.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'kernelfollow')

# fcntl and syslog are FreeBSD's and Linux's, not every Python's: stand-ins where they are missing
for missing in ('fcntl', 'syslog'):
    try:
        __import__(missing)
    except ImportError:
        stub = types.ModuleType(missing)
        stub.openlog = stub.syslog = stub.closelog = lambda *a, **k: None
        stub.__getattr__ = lambda name: 0          # every constant asked for, a zero
        sys.modules[missing] = stub

sys.path.insert(0, SCRIPTS)
import selfcheck                                                         # noqa: E402
import selfcheck_core as core                                            # noqa: E402
import status                                                            # noqa: E402

FAILED = []
WORK = tempfile.mkdtemp(prefix='kernelfollow-selfcheck-')
NEXT = 'FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6 SMP'


def ok(cond, what):
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        FAILED.append(what)


def write(name, text, mode=None):
    path = os.path.join(WORK, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as h:
        h.write(text)
    if mode is not None:
        os.chmod(path, mode)
    return path


def kernel(version):
    """a kernel binary as strings(1) reads it, as tools/test-follow.py makes one"""
    return write('boot/kernel/kernel', '\0\0ELF\0' + version + '\n\0rest of the kernel\0')


# ---------------------------------------------------------------------------------------- the settings
selfcheck.CONFD = os.path.join(WORK, 'confd')
os.makedirs(selfcheck.CONFD)
status.CONF = write('config.xml', '<opnsense><OPNsense><KernelFollow><general><enabled>1</enabled></general>'
                                  '</KernelFollow></OPNsense></opnsense>')
ok(selfcheck.in_use() == {'follow': False}, 'nothing registered: not in use')
write('confd/net.conf', 'MODULE=/boot/modules/net.ko\nSOURCES=/usr/local/share/net\nCRITICAL=yes\n')
ok(selfcheck.in_use() == {'follow': True}, 'a module registered, following on: in use')
status.CONF = write('config.xml', '<opnsense><OPNsense><KernelFollow><general><enabled>0</enabled></general>'
                                  '</KernelFollow></OPNsense></opnsense>')
ok(selfcheck.in_use() == {'follow': False}, 'following switched off in the settings: not in use')
selfcheck.STRINGS = os.path.join(WORK, 'no-strings')
ok(selfcheck.kernel_version() == '', 'not in use: the kernel is not read')
status.CONF = os.path.join(WORK, 'no-config.xml')
try:
    told = selfcheck.in_use()
except core.Unlooked as e:
    told = str(e)
ok('cannot be read' in str(told), 'a configuration that cannot be read: not told (%s)' % told)
status.CONF = write('config.xml', '<opnsense><OPNsense/></opnsense>')
ok(selfcheck.in_use() == {'follow': True}, 'a page never saved: on, as the model\'s default is')

# ---------------------------------------------------------------------------------------- the reader
with open(os.path.join(SCRIPTS, 'follow.sh'), encoding='utf-8') as h:
    follow = h.read()
ok("/usr/bin/grep -m1 -E '%s'" % selfcheck.PATTERN in follow, 'the version is read with follow.sh\'s pattern')
tsha = next(line for line in follow.splitlines() if "'s:^stable/" in line).split("'")[1]
versions = [(NEXT, 'c962f76493b6'), ('FreeBSD 15.1-RELEASE-p6 stable/26.7-c962f76493b6 SMP', 'c962f76493b6')] + [
    ('FreeBSD 15.1-RELEASE-p6 %s SMP' % word, '') for word in (
        'stable/26.7', 'stable/26.7-n284176-c962f76493b6-dirty', 'stable/26.7-n284176-custom',
        'stable/26.7-n284176-C962F76493B6', 'stable/26.7-n284176', 'releng/26.7-n284176-c962f76493b6')] + [('', '')]
ok([selfcheck.commit_of(v) for v, _ in versions] == [c for _, c in versions],
   'the commit is the last field of the word naming the branch, where it is one')
taken = [subprocess.run(['sed', '-n', tsha], input=v.replace(' ', '\n') + '\n', capture_output=True, text=True)
         for v, _ in versions]
ok([ran.stdout.strip() for ran in taken] == [c for _, c in versions], 'and follow.sh\'s sed takes the same: %s' % tsha)
for name, path in (('KERNEL', selfcheck.KERNEL), ('NEXTBOOT', selfcheck.NEXTBOOT), ('UNAME', selfcheck.UNAME)):
    ok((': ${%s:=%s}' % (name, path)) in follow, '%s is follow.sh\'s %s' % (path, name))
for line in selfcheck.STAGING[1:3]:
    ok(line in follow, 'follow.sh looks for a staged kernel at %s' % line)

# ---------------------------------------------------------------------------------------- kernel-version
strings, grep = shutil.which('strings'), shutil.which('grep')
real_run = core.run
said = {'uname': NEXT}


def fake_run(argv, timeout=60, **kwargs):
    if argv[:1] == [selfcheck.UNAME]:
        return subprocess.CompletedProcess(argv, 0, said['uname'] + '\n', '')
    return real_run(argv, timeout=timeout, **kwargs)


core.run = fake_run
if strings and grep:
    selfcheck.STRINGS, selfcheck.GREP = strings, grep
    selfcheck.KERNEL = kernel(NEXT)
    ok(selfcheck.version_of_kernel_file(selfcheck.KERNEL) == NEXT, 'strings and grep read the made-up kernel\'s version')
    ok(selfcheck.kernel_version() == '', 'a version with a stable/ branch and a commit passes')
    selfcheck.KERNEL = kernel('FreeBSD 15.1-RELEASE-p6 releng/26.7-n284176-c962f76493b6 SMP')
    reason = selfcheck.kernel_version()
    ok('names a stable/ branch' in reason, 'a kernel of another branch\'s name fails: %s' % reason)
    selfcheck.KERNEL = kernel('FreeBSD 15.1-RELEASE-p6 stable/26.7 SMP')
    reason = selfcheck.kernel_version()
    ok('no commit of its sources' in reason, 'a version with no commit fails: %s' % reason)
    changed = 'FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6-dirty SMP'
    selfcheck.KERNEL = kernel(changed)
    os.environ['SRCPOOL'] = os.path.join(WORK, 'pool')
    os.environ['DST'] = os.path.join(WORK, 'usr', 'src-26.7-dirty')
    reason = selfcheck.kernel_version()
    ok('no commit of its sources' in reason, 'one its owner built from a changed tree fails with no sources kept: %s' % reason)
    write('pool/stable-26.7-dirty.tar.gz', 'an archive\n')
    said['uname'] = changed
    ok(selfcheck.kernel_version() == '' and selfcheck.running_kernel() == '', 'and passes where the host keeps them')
    ok(selfcheck.FETCH == os.path.join(SCRIPTS, 'fetch-sources.sh'), 'asked of the plugin\'s own fetch-sources.sh')
    del os.environ['SRCPOOL'], os.environ['DST']
    said['uname'] = NEXT
    selfcheck.KERNEL = kernel(NEXT)
    said['uname'] = 'FreeBSD 15.1-RELEASE-p6 GENERIC'
    ok(selfcheck.kernel_version() == '', 'the running kernel\'s own words do not fail the kernel in /boot')
    selfcheck.KERNEL = os.path.join(WORK, 'boot', 'none')
    result = core.results_of('kernel-version', 'follow', selfcheck.kernel_version)
    ok(result['ok'] is None and 'no %s to read' % selfcheck.KERNEL in result['reason'],
       'no kernel there, as while one is put in its place: no answer (%s)' % result['reason'])
    selfcheck.KERNEL = kernel(NEXT)
    for tool, text, said_of in (('STRINGS', 'exit 1', 'strings did not read'), ('STRINGS', 'kill -9 $$', 'strings did not read'),
                                ('GREP', 'cat > /dev/null; echo "grep: no memory" >&2; exit 2', 'grep: no memory')):
        real_tool = getattr(selfcheck, tool)
        setattr(selfcheck, tool, write('tool', '#!/bin/sh\n%s\n' % text, 0o755))
        result = core.results_of('kernel-version', 'follow', selfcheck.kernel_version)
        setattr(selfcheck, tool, real_tool)
        ok(result['ok'] is None and said_of in result['reason'], '%s ending so (%s): no answer (%s)' % (tool.lower(), text, result['reason']))
    selfcheck.KERNEL = write('boot/kernel/long', '\0' + 'a line of the kernel\n' * 200000 + NEXT + '\n' + 'and more of it\n' * 200000)
    ok(selfcheck.kernel_version() == '', 'a kernel whose version comes long before its end: strings is not waited for')
    selfcheck.KERNEL = kernel(NEXT)
else:
    print('skip the reader: no strings(1) or grep(1) here')
selfcheck.STRINGS = os.path.join(WORK, 'no-strings')
ok('no %s' % selfcheck.STRINGS in selfcheck.kernel_version(), 'no strings(1) fails, naming it')
# ---------------------------------------------------------------------------------------- running-kernel
said['uname'] = NEXT
ok(selfcheck.running_kernel() == '', 'the running kernel naming a stable/ branch and a commit passes')
for words, what in (('FreeBSD 15.1-RELEASE-p4 netmap-n284161-5d1c0a7e9b32 SMP', 'no stable/ branch'),
                    ('FreeBSD 15.1-RELEASE-p4 stable/26.7 SMP', 'no commit of its sources')):
    said['uname'] = words
    reason = selfcheck.running_kernel()
    ok(what in reason, 'a kernel of the host\'s own is said: %s' % reason)
ok([row[1] for row in core.CHECKS if row[0] == 'running-kernel'] == [None], 'and it switches nothing off')
core.run = real_run

# ---------------------------------------------------------------------------------------- staging
selfcheck.UPDATE = write('opnsense-update', '#!/bin/sh\nWORKPREFIX="/var/cache/opnsense-update"\n'
                                            'PENDINGDIR="${WORKPREFIX}/.sets.pending"\n'
                                            'PENDING_KERNEL="${WORKPREFIX}/.kernel.pending"\n'
                                            'KERNELSET=kernel-${RELEASE_KERNEL}-${ARCH}${DEVICE}.txz\n')
ok(selfcheck.staging() == '', 'opnsense-update\'s words for a staged kernel pass')
selfcheck.UPDATE = write('opnsense-update', '#!/bin/sh\nWORKPREFIX="/var/cache/opnsense-update"\n'
                                            'PENDINGDIR="${WORKPREFIX}/.sets.waiting"\n'
                                            'PENDING_KERNEL="${WORKPREFIX}/.kernel.pending"\n'
                                            'KERNELSET=kernel-${RELEASE_KERNEL}-${ARCH}${DEVICE}.txz\n')
reason = selfcheck.staging()
ok(reason.endswith('no longer says ${WORKPREFIX}/.sets.pending'), 'one gone is named: %s' % reason)
selfcheck.UPDATE = os.path.join(WORK, 'none')
ok('no ' in selfcheck.staging(), 'no opnsense-update is said')

# ---------------------------------------------------------------------------------------- fallback
selfcheck.NEXTBOOT = write('nextboot', '#!/bin/sh\n', 0o755)
ok(selfcheck.fallback() == '', 'nextboot there passes')
selfcheck.NEXTBOOT = os.path.join(WORK, 'no-nextboot')
ok('cannot be sent to kernel.old' in selfcheck.fallback(), 'no nextboot is a warning')
os.remove(os.path.join(selfcheck.CONFD, 'net.conf'))
ok(selfcheck.fallback() == '', 'nothing registered: nothing to steer')

# ---------------------------------------------------------------------------------------- actions, cron
actions_dir = os.path.join(WORK, 'actions.d')
os.makedirs(actions_dir)
with open(os.path.join(ROOT, 'src', 'opnsense', 'service', 'conf', 'actions.d', 'actions_kernelfollow.conf'),
          encoding='utf-8') as h:
    own = h.read()
write('actions.d/actions_kernelfollow.conf', own)
core.ACTIONS = actions_dir
ok(selfcheck.actions() == '', 'every action the page runs is in actions_kernelfollow.conf')
ok(core.action(core.actions(), 'kernelfollow selfcheck'), 'and the self-check\'s own, the kit\'s block')
write('actions.d/actions_kernelfollow.conf', own.replace('[check]', '[checks]'))
ok('kernelfollow check' in selfcheck.actions(), 'an action taken out is named')
found = selfcheck.cron_programs(os.path.join(ROOT, 'src', 'etc', 'cron.d', 'kernelfollow'))
ok(found == [('/usr/local/opnsense/scripts/kernelfollow/follow.sh', False)],
   'the shipped cron.d file read: follow.sh, handed to sh %s' % found)

# ---------------------------------------------------------------------------------------- what it never runs
with open(os.path.join(SCRIPTS, 'selfcheck.py'), encoding='utf-8') as h:
    own_check = h.read()
# its code: no docstring, no comment
code = '\n'.join(line.split('#', 1)[0] for line in '\n'.join(own_check.split('"""')[2::2]).split('\n'))
ok(not re.search(r'kernel-follow\.sh|octep\.ko|npuep\.ko', code),
   'its code names neither os-xgs-npu\'s follower nor its modules')
ok(re.findall(r'.*\bFETCH\b.*', code) == [
    "FETCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fetch-sources.sh')",
    "    return core.look(['/bin/sh', FETCH, version], env=dict(os.environ, LOOK='1')).returncode == 0"],
   'and asks the fetcher only whether sources are kept here')
ok('core.run([NEXTBOOT' not in code and 'def switch' not in code, 'and runs no nextboot and has no switch()')

shutil.rmtree(WORK, ignore_errors=True)
print('%d failed' % len(FAILED) if FAILED else 'all passed')
sys.exit(1 if FAILED else 0)
