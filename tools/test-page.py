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
"""grid_rows() of the page away from a browser: the function and short(), which it calls, taken out of
index.volt as they are and run with node(1) on a status made up here, with $.each played by a few lines
of JavaScript. What it checks is the rows the grid is drawn from: one for each registration, then one for
each of os-xgs-npu's own modules, each with the last run its follower recorded (2026-11-22; until then
os-xgs-npu's modules had none, and their Last run column said '-' whatever that record held).

And draw() on what a status call can hand it: the status, or none, which is said and not drawn as a kernel
running.

    python3 tools/test-page.py
"""
import json
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, '..', 'src', 'opnsense', 'mvc', 'app', 'views', 'OPNsense', 'KernelFollow',
                    'index.volt')

STUB = """
const $ = { each: function (list, fn) { list.forEach(function (v, i) { fn(i, v); }); } };
"""

# the page around draw(): each card kept as its five words, and what is done to the rest of the page as it comes
PAGE_STUB = """
const seen = { cards: [], calls: [] };
function $(what) {
    const it = { append: function (one) { seen.cards.push(one); return it; } };
    ['empty', 'toggle', 'text', 'prop', 'bootgrid'].forEach(function (name) {
        it[name] = function () { seen.calls.push([what, name].concat(Array.from(arguments))); return it; };
    });
    return it;
}
$.each = function (list, fn) { list.forEach(function (v, i) { fn(i, v); }); };
function card(cls, icon, key, value, sub) { return [cls, icon, key, value, sub]; }
function setInterval() { return 1; }
function clearInterval() {}
let polling = null;
"""


def function_text(source, name):
    """The text of `function name(...) { ... }` in source, to its closing brace."""
    start = source.index('function %s(' % name)
    depth = 0
    for at in range(source.index('{', start), len(source)):
        if source[at] == '{':
            depth += 1
        elif source[at] == '}':
            depth -= 1
            if depth == 0:
                return source[start:at + 1]
    raise ValueError('no end to function %s' % name)


def grid_rows(data):
    with open(PAGE, encoding='utf-8') as f:
        source = f.read()
    script = (STUB + function_text(source, 'short') + '\n' + function_text(source, 'grid_rows') + '\n' +
              'process.stdout.write(JSON.stringify(grid_rows(%s)));\n' % json.dumps(data))
    done = subprocess.run([shutil.which('node') or 'node', '-e', script], capture_output=True, text=True,
                          timeout=30)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


def draw(data):
    """What draw() puts on the page: {'cards': [[class, icon, key, value, line], ...], 'calls': [...]}"""
    with open(PAGE, encoding='utf-8') as f:
        source = f.read()
    script = PAGE_STUB + '\n'.join(function_text(source, name) for name in
                                   ('short', 'ltr', 'grid_rows', 'read_state', 'refresh', 'draw'))
    script = re.sub(r"\{\{ lang\._\('([^']*)'\) \}\}", r'\1', script)
    script += '\ndraw(%s);\nprocess.stdout.write(JSON.stringify(seen));\n' % json.dumps(data)
    done = subprocess.run([shutil.which('node') or 'node', '-e', script], capture_output=True, text=True,
                          encoding='utf-8', timeout=30)
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


STAMP = 'FreeBSD 15.1-RELEASE-p6 stable/26.7-n284176-c962f76493b6 SMP'


def project_module(module, last):
    return {'module': module, 'installed': True, 'stamp': STAMP, 'matches': True, 'prev_stamp': None,
            'followed_by': 'os-xgs-npu', 'last': last, 'built_at': 1763700000}


class Page(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not shutil.which('node'):
            # On a CI runner a skip would pass the step green with nothing tested, so it fails there.
            if os.environ.get('CI'):
                raise RuntimeError('node(1) is not on this runner')
            raise unittest.SkipTest('node(1) is not on this machine')


class Draw(Page):
    """OPNsense's ajaxGet() calls back with {} for a call with no JSON in its answer, and with the error itself
    where OPNsense answered one."""

    UNREAD = [['bad', 'fa-cogs', 'Kernel Follower', 'The status could not be read.', '']]

    def test_a_status_that_did_not_come_is_said(self):
        for data in ({}, None, {'error': 'The status could not be read.'}, {'status': 403, 'message': 'Forbidden'}):
            with self.subTest(data):
                seen = draw(data)
                self.assertEqual(seen['cards'], self.UNREAD)
                # and what the last one showed stays: the grid, the warning, the buttons
                self.assertEqual(seen['calls'], [['#kf-cards', 'empty']])

    def test_a_status_is_drawn(self):
        seen = draw({'running': STAMP, 'target': STAMP, 'where': '/boot/kernel/kernel', 'modules': [], 'project': False,
                     'project_modules': [], 'trees': [], 'pool': [], 'pinned': True, 'last_run': [],
                     'running_now': False})
        self.assertEqual([(c[0], c[2]) for c in seen['cards']],
                         [('ok', 'Kernel running'), ('ok', 'Next boot'), ('', 'Modules'), ('', 'Kernel sources')])
        self.assertIn(['#kf-pinned', 'toggle', True], seen['calls'])
        self.assertIn(['#kf-none', 'toggle', True], seen['calls'])

    def test_the_modules_card_counts_os_xgs_npu_s_where_none_is_registered(self):
        status = {'running': STAMP, 'target': STAMP, 'where': '/boot/kernel/kernel', 'modules': [], 'project': True,
                  'project_modules': [project_module('/boot/modules/octep.ko', {'result': 'ok', 'message': '', 'at': 1})],
                  'trees': [], 'pool': [{'file': 'src-26.7-c962f76493b6.tar.gz', 'bytes': 104857600}], 'pinned': False,
                  'last_run': [], 'running_now': False}
        cards = {c[2]: c for c in draw(status)['cards']}
        self.assertEqual(cards['Modules'][3:], ['1', 'Followed by: os-xgs-npu'])
        self.assertEqual(cards['Kernel sources'][3:], ['0', '1 archives, 100 MB'])
        cards = {c[2]: c for c in draw(dict(status, project_modules=[]))['cards']}
        self.assertEqual(cards['Modules'][3:], ['none registered', ''])


class GridRows(Page):

    def test_os_xgs_npu_s_module_shows_its_follower_s_last_run(self):
        rows = grid_rows({'modules': [], 'project_modules': [project_module(
            '/boot/modules/octep.ko',
            {'result': 'built', 'message': 'rebuilt for the next kernel', 'target': STAMP, 'at': 1763700000})]})
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['key'], 'project:/boot/modules/octep.ko')
        self.assertEqual(row['name'], 'octep')
        self.assertEqual(row['result'], 'built')
        self.assertEqual(row['message'], 'rebuilt for the next kernel')
        self.assertEqual(row['at'], 1763700000)
        # still os-xgs-npu's, shown quiet
        self.assertEqual(row['project'], 1)
        self.assertEqual(row['followed_by'], 'os-xgs-npu')
        self.assertEqual(row['stamp'], '26.7-n284176-c962f76493b6')

    def test_without_a_record_it_says_none(self):
        rows = grid_rows({'project_modules': [project_module(
            '/boot/modules/npuep.ko', {'result': None, 'message': None, 'target': None, 'at': None})]})
        self.assertEqual((rows[0]['result'], rows[0]['message'], rows[0]['at']), ('', '', 0))
        # and an entry with no last at all, as an older status.py gave it
        entry = project_module('/boot/modules/npuep.ko', None)
        del entry['last']
        rows = grid_rows({'project_modules': [entry]})
        self.assertEqual((rows[0]['result'], rows[0]['message'], rows[0]['at']), ('', '', 0))

    def test_registrations_first_then_os_xgs_npu_s_modules(self):
        rows = grid_rows({
            'modules': [{'name': 'hello', 'module': '/boot/modules/hello.ko', 'owner': 'os-hello',
                         'installed': True, 'stamp': STAMP, 'matches': False, 'followed_by': 'this plugin',
                         'last': {'result': 'failed', 'message': 'make failed', 'at': 1763600000}}],
            'project_modules': [project_module(
                '/boot/modules/octep.ko', {'result': 'ok', 'message': '', 'at': 1763700000})]})
        self.assertEqual([r['key'] for r in rows], ['registration:hello', 'project:/boot/modules/octep.ko'])
        self.assertEqual((rows[0]['result'], rows[0]['state'], rows[0]['project']), ('failed', 'rebuild', 0))
        self.assertEqual((rows[1]['result'], rows[1]['at'], rows[1]['project']), ('ok', 1763700000, 1))


if __name__ == '__main__':
    unittest.main()
