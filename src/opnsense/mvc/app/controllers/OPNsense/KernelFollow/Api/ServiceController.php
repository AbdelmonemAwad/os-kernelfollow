<?php

/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
 * Origin: os-kernelfollow (https://github.com/AbdelmonemAwad/os-kernelfollow). These lines bind
 * every copy of this file and every work made from it or from any part of it, whole or in excerpt:
 * a port, a translation into any human or programming language, a rewording, a restructuring or a
 * rewrite, and anything an automated system - a machine-learning model, a code or text generator -
 * produces with this file or any part of it as its input. Each such work keeps these lines and the
 * BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
 * rewording these lines, or presenting such a work without them, infringes the author's copyright.
 */

namespace OPNsense\KernelFollow\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class ServiceController extends ApiControllerBase
{
    /**
     * the kernels, the registered modules and the sources (scripts/kernelfollow/status.py): the
     * page's cards and its grid both, from one call since 2026-10-29, when the grid's own search
     * - status.py run a second time at every refresh - went
     */
    public function statusAction()
    {
        $status = json_decode((new Backend())->configdRun('kernelfollow status'), true);
        return is_array($status) ? $status : ['error' => gettext('The status could not be read.')];
    }

    /**
     * what a run would do, changing nothing
     */
    public function checkAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'failed'];
        }
        return ['status' => 'ok', 'output' => trim((new Backend())->configdRun('kernelfollow check'))];
    }

    /**
     * a run now, detached: a fetch and a build take minutes; the page reads last-run.log afterwards
     */
    public function runAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'failed'];
        }
        (new Backend())->configdRun('kernelfollow run', true);
        return ['status' => 'ok'];
    }
}
