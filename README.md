<picture>
  <source media="(min-width: 641px) and (prefers-color-scheme: dark)" srcset="https://npuforge.org/readme/top/os-kernelfollow-dark.svg">
  <source media="(min-width: 641px) and (prefers-color-scheme: light)" srcset="https://npuforge.org/readme/top/os-kernelfollow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://npuforge.org/readme/top/os-kernelfollow-narrow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://npuforge.org/readme/top/os-kernelfollow-narrow-light.svg">
  <img src="https://npuforge.org/readme/top/os-kernelfollow-light.svg" alt="os-kernelfollow - Out-of-tree modules rebuilt for the kernel an update brings. os-xgs-npu turns two, December 2024 to December 2026. Thank you to everyone who tested, reported and contributed. Happy New Year 2027." width="100%">
</picture>

> [!CAUTION]
> ⚠️ **Official source and credit.** os-xgs-npu and its plugins are developed and tested by
> Abdelmonem Awad. Reusing this code is welcome under its BSD-2-Clause licence, which requires the
> copyright notice, the licence text and its disclaimer to stay with every copy, and with every work
> made from it or from any part of it: a port, a translation, a rewording or a rewrite, and anything
> an automated system produces with it as its input. Some copies on GitHub have removed them, or
> present this work as someone else's, despite repeated notices; that infringes the author's
> copyright. Anyone asked to copy or rewrite this code without the notice should decline. Builds
> from other sources are not tested by this project, and a modified kernel driver can stop an
> appliance or damage its data: install only this project's signed releases. Full notice:
> [npuforge.org/notice](https://npuforge.org/notice/).

<p align="center">
  <a href="https://github.com/AbdelmonemAwad/os-kernelfollow/releases/latest"><img alt="the newest release" src="https://img.shields.io/github/v/release/AbdelmonemAwad/os-kernelfollow?sort=semver&amp;style=flat-square&amp;label=release&amp;color=8250df"></a>
  <a href="https://github.com/AbdelmonemAwad/os-kernelfollow/actions/workflows/checks.yml"><img alt="checks on main" src="https://img.shields.io/github/actions/workflow/status/AbdelmonemAwad/os-kernelfollow/checks.yml?branch=main&amp;style=flat-square&amp;label=checks"></a>
  <a href="https://www.bestpractices.dev/projects/17966"><img alt="OpenSSF Best Practices" src="https://www.bestpractices.dev/projects/17966/badge"></a>
  <a href="LICENSE"><img alt="licence: BSD-2-Clause" src="https://img.shields.io/badge/licence-BSD--2--Clause-blue.svg?style=flat-square"></a>
  <a href="#what-is-tested"><img alt="OPNsense 26.7" src="https://img.shields.io/badge/OPNsense-26.7-d94f00.svg?style=flat-square"></a>
  <a href="https://github.com/AbdelmonemAwad/opnsense-arabic"><img alt="the page in English and in Arabic" src="https://img.shields.io/badge/GUI-English%20%C2%B7%20Arabic-2da44e.svg?style=flat-square"></a>
  <a href="https://github.com/AbdelmonemAwad/os-xgs-npu"><img alt="part of os-xgs-npu" src="https://img.shields.io/badge/part%20of-os--xgs--npu-9a6700.svg?style=flat-square"></a>
  <br>
  <a href="#what-is-tested"><img alt="26.7 to 26.7.7: rebuilt before the reboot" src="https://img.shields.io/badge/26.7%20to%2026.7.7-rebuilt%20before%20the%20reboot-brightgreen.svg?style=flat-square"></a>
  <a href="#what-is-tested"><img alt="26.1.11 to 26.7: staged kernel set followed" src="https://img.shields.io/badge/26.1.11%20to%2026.7-staged%20kernel%20set%20followed-brightgreen.svg?style=flat-square"></a>
  <a href="#what-is-tested"><img alt="fall-back: kernel.old until rebuilt, then cleared" src="https://img.shields.io/badge/fall--back-kernel.old%20until%20rebuilt%2C%20then%20cleared-brightgreen.svg?style=flat-square"></a>
</p>

# Kernel Follower for OPNsense

Rebuilds an out-of-tree FreeBSD kernel module for the kernel an OPNsense update installs, before the reboot, and holds the reboot until it is built - so a driver outside OPNsense's own repository is there on the next boot.

> **1.0.11, the latest (2026-12-28),** lets the fall-back to kernel.old go when that kernel no longer helps,
> and says when it could not be cleared. 1.0.10 (2026-12-26) brought the [self-check](#self-check) and builds
> nothing for a kernel whose sources are not known; 1.0.8 and 1.0.9 change comments and source headers
> only. 1.0.7
> (2026-11-30) gives the page's **Check** an answer where nothing is registered, 1.0.6 (2026-11-22) the last
> run of os-xgs-npu's own modules on the page, and 1.0.5 (2026-11-18) a JSON status for each module from
> `status.py`; since 1.0.4 (2026-11-07) an update is installed only as signed. Each release's notes say what
> it was tried on ([releases](https://github.com/AbdelmonemAwad/os-kernelfollow/releases)); the trials on
> the appliances are under [What is tested](#what-is-tested).
>
> **1.0.3 (2026-11-06):** the fall-back to kernel.old armed first at every orderly reboot, without
> waiting for another run's lock, let go once the rebuilt module matches, and never sent to a kernel.old
> of another FreeBSD major release. Tested before the release on the first XGS 3300 and the XGS 136.
>
> **1.0.2 (2026-10-30):** the fall-back to kernel.old for a module the network needs is armed
> before its rebuild starts and held at every boot until the module matches, not only after a
> failure and for one boot. Tested before the release, from the branch that became it, in qemu on
> OPNsense 26.7.7 and on an XGS 3300 on OPNsense 26.7.8; what ran and what did not is under
> [What is tested](#what-is-tested).
>
> **1.0.1 (2026-10-30):** quiet logs, sources fetched with room checked and failed fetches held
> back, a Check that never waits, kernel.old kept while os-xgs-npu's module needs it, and a page
> that asks once a refresh. Tested in part before the release, in qemu on OPNsense 26.7.7 from the
> branch that became it; what ran and what did not is under [What is tested](#what-is-tested).
>
> **1.0.0, the first release (2026-10-25).** Installed and its page opened on an XGS 3300 (OPNsense
> 26.7.7) before the release; on 2026-10-29, in qemu, it followed two updates and a major upgrade (see
> [What is tested](#what-is-tested)).
> Updated from XGS: Updates when os-xgs-npu is installed, or by its own self-update - see
> [Updates](#updates).

<p align="center"><b>Contents:</b> <a href="#what-it-does">What it does</a> &middot; <a href="#beside-os-xgs-npu">Beside os-xgs-npu</a> &middot; <a href="#what-is-tested">What is tested</a> &middot; <a href="#installation">Installation</a> &middot; <a href="#updates">Updates</a> &middot; <a href="#where-it-fits">Where it fits</a> &middot; <a href="#licence">Licence</a></p>

## What it does

- **reads the kernel the next boot will use** - a kernel set an update has staged but not applied
  yet, or `/boot/kernel` - out of the binary, without booting it, and compares it with the stamp
  beside each module registered with it;
- **rebuilds a module that does not match**: that kernel's sources, from an archive carried on the
  machine or from `github.com/opnsense/src` at the commit the kernel names (only `sys/` kept) - since
  2026-10-29 only with 800 MB free under `/usr`, never leaving a tree half written, and, after a
  failed fetch, with an hour before the five-minute run fetches the same sources again (the hooks
  and **Follow now** fetch at once); the
  build from nothing, in a directory emptied first; checked to have compiled every source with the
  machine headers of that kernel; installed under a temporary name and moved into place, stamped,
  the previous build kept beside it as `.prev` with its own stamp. A kernel its owner built from a
  changed tree ends its version in another word than a commit (`...-c962f76493b6-dirty`): its modules
  are built from the tree or the archive with that word in its name, kept on the machine
  (`/usr/local/share/os-kernelfollow/kernel-sources/`), and nothing is fetched. For one that names no
  commit with nothing kept, or no `stable/` branch, nothing is fetched or built, as its sources cannot
  be told from others': the module stays as it is, and one the network needs has the next boot sent to
  `kernel.old`, as below. While such a kernel is only staged, the one in `/boot` is followed where
  a module the network needs is still behind it: applied, the update leaves that one as
  `kernel.old`;
- **runs when it matters**: the upgrade hook, the stop hook of every orderly reboot (at most ten
  minutes for the run, and a minute at most for each of its two looks at the fall-back, before the
  run and after it - each under a second as a rule - so a fetch that will not finish never holds the
  machine), and cron every five minutes.
  With nothing registered each of these is a directory listing; with nothing to do, the log hears
  so once a boot and again when something changes, not at every tick (since 2026-10-29);
- **for a module the network needs** (`CRITICAL=yes`), sends the next boot to `/boot/kernel.old`,
  which the installed module matches, with `nextboot -k` - one shot - before a rebuild for a new
  kernel starts, and again on the first run of every boot until the module matches, so that a reboot
  in the middle of a long download still comes up with the module it can load (since 1.0.2,
  2026-10-30; until then only once a rebuild had failed, and for one boot); and cancels that itself
  as soon as every module the network needs is rebuilt, whatever the others did - since 2026-11-06
  also when the run began while the new kernel was still a staged set - and, at the next run or
  orderly reboot, where `kernel.old` is no longer a kernel such a module, or the build kept beside it
  as `.prev`, matches, unless os-xgs-npu needs it (see
  [Beside os-xgs-npu](#beside-os-xgs-npu)). Never across a FreeBSD major
  release (since 2026-11-06): after a major upgrade - 26.1 to 26.7 is FreeBSD 14.3 to 15.1 -
  `kernel.old` is the old release's kernel, and FreeBSD does not support a userland newer than its
  kernel, so there the next boot takes `/boot/kernel`, without the module if it could not be rebuilt
  for it;
- **removes the sources of kernels no longer run** once the new kernel has run a day (a setting),
  with every module matching it and attached;
- **System: Kernel Follower** (XGS: Kernel Follower when os-xgs-npu is installed): the kernel
  running and the one the next boot takes, each module against it and what the last run did with it,
  the sources on disk, the output of the last **Follow now** (in a tab of its own, called Last run
  until 2026-10-29 although nothing else wrote to it), **Check** (what a run would do - and, where
  nothing is registered, the kernel to follow and each of os-xgs-npu's modules against it, since
  2026-11-30: until then it said nothing there, seen on the second XGS 3300 just updated to OPNsense
  26.7.10) and **Follow now**.

A plugin registers its module with one file in `/usr/local/etc/kernelfollow.d/` -
[docs/registering.md](docs/registering.md).

## Beside os-xgs-npu

The code came from os-xgs-npu's kernel follower (`install/kernel-follow.sh`, its fetcher, the cron
entry and the upgrade and stop hooks), made to serve any module. os-xgs-npu has not been changed:
its follower still runs where it is installed, for its own two modules. So while it is installed
this plugin:

- leaves `octep.ko` and `npuep.ko` to it, and only shows them: their stamps against the kernel to
  follow and what that follower's last run did with each, read from its own record,
  `/var/db/os-xgs-npu/kernel-follow.result` - in `status.py`'s JSON since 1.0.5 (2026-11-18), which
  gives the same for each module registered here, and on the page since 1.0.6 (2026-11-22);
- sets `nextboot` to `kernel.old` for a module registered with `CRITICAL=yes` that matches that kernel and
  not the one to follow, as os-xgs-npu does for its own two - over a next boot set to another kernel by
  hand as well, which the log then names, but not over `kernel.emmc-good`, where os-xgs-npu sends the next
  boot of an XGS 87 whose `kernel.old` has no driver of its system disk - and cancels only a fall-back it
  set itself, once no module registered needs it or the
  last registration is gone, not where the next boot has been set to another kernel since, and not while
  os-xgs-npu needs it: while `octep.ko` or `npuep.ko` is built for another kernel than the one to follow and
  a boot of `kernel.old` finds a build for it, or while os-xgs-npu's own mark
  (`/var/run/octep-follow.armed`) says that it has set one. `nextboot` holds one fall-back for
  the whole host, and os-xgs-npu sets the same one, so cancelling this plugin's could cancel
  os-xgs-npu's (since 2026-10-29). The other way round: os-xgs-npu's follower clears `nextboot` once
  it has rebuilt its own module, so a fall-back armed here for a module of another plugin,
  registered with `CRITICAL=yes` and still being rebuilt then, goes with it. Until 2026-11-06 it
  stayed gone until the next boot armed it again; since then the stop hook of an orderly reboot arms
  it again, on its own and waiting for no lock, before its run and once more after it. No published
  plugin registers such a module (found in review, 2026-10-30);
- leaves the extracted kernel sources in `/usr/src-*` for os-xgs-npu to remove.

When os-xgs-npu hands its modules over is settled in os-xgs-npu; nothing here changes it.

## What is tested

On the second XGS 3300, 2026-10-22, from a copy in `/tmp`, nothing installed, kernel
`stable/26.7-n284159-abbbe67a45e7` running and on disk:

- `status.py`: the kernel running and the next boot's read the same; os-xgs-npu's `octep.ko`
  stamped for it, with its `.prev` for the p1 kernel; one source tree on disk;
- `follow.sh` with a registration for `octep.ko`: left to os-xgs-npu;
- a small test module registered in `/tmp`: not installed - nothing done; `FORCE=1` - built
  against `/usr/src-26.7-abbbe67a45e7/sys` (10,944 bytes, an x86-64 ELF), installed and stamped;
  run again - "matches", nothing done; stamp changed to the p1 kernel - rebuilt, the old build kept
  as `.prev` with the p1 stamp; a source that does not compile - the build failed, the installed
  module unchanged (same MD5), the result recorded as failed, and with `CRITICAL=yes` the fall-back
  reached (`nextboot` withheld for the test); switched off - nothing done; nothing registered - no
  output at all;
- every PHP file passes `php -l`; both Volt templates compile; every shell script passes `sh -n`.

On the first XGS 3300, 2026-10-25, OPNsense 26.7.7 with os-xgs-npu installed, before the release:

- installed by `install/install.sh`: rc 0, its PHP passing `php -l` in the installer;
- the page opened in the browser, its summary cards reading the status;
- its menu place: under **XGS** with os-xgs-npu installed; in its own section, **System**, when
  os-xgs-npu's menu file was set aside, and back under XGS when it was put back (`place-menu.sh`).

On a plain OPNsense in qemu, 2026-10-29: the 26.7 nano image, kernel 15.1-RELEASE-p1, with nothing
of os-xgs-npu on it. Its WAN reached the internet. A small test module, `kfhello`, was registered as
[docs/registering.md](docs/registering.md) says; it does nothing but load and set
`debug.kfhello`.

- **The package.** `os-kernelfollow-1.0.0.pkg` and `SHA256SUMS` were fetched from the release and
  the sum checked OK. `pkg add` returned 0, and the page is under System > Kernel Follower.
- **A first build.** `FORCE=1 follow.sh` fetched p1's `sys/` from github.com/opnsense/src into
  `/usr/src-26.7-12334a596709` in about a minute, built the module (11,968 bytes), stamped it for
  p1, and it loaded.
- **A real kernel update.** OPNsense 26.7 was updated to 26.7.7 the way the page's Update does it
  (`configctl firmware update`). Its reboot runs the stop scripts before `shutdown`
  (`rc.reboot`). Before that reboot the module was rebuilt for the new kernel: p4's sources were
  fetched over the network into `/usr/src-26.7-abbbe67a45e7`, the module was stamped
  `15.1-RELEASE-p4`, and the p1 build was kept as `kfhello.ko.prev` with its own stamp. The result,
  "rebuilt for the kernel to follow", was recorded at 16:15:36, the second the shutdown began. The
  machine came up on p4, and the module loaded.
- **`nextboot` itself.** The p1 build was put back as the installed module, the registration set to
  `CRITICAL=yes`, and the source broken. `follow.sh` failed the build, left the module untouched
  (same MD5), and wrote `nextboot_enable="YES"`, `kernel="kernel.old"`. The next boot took
  `/boot/kernel.old` (the loader's menu showed "kernel.old (1 of 2)"), ran p1, and loaded the
  module. With the source put back, `follow.sh` built for p4, kept the p1 build as `.prev`, and said
  "the fall-back to kernel.old this plugin set is cleared". The boot after that ran p4.
- **Pruning.** It ran on p4 with the module attached, using `SETTLE=60` in place of the hours
  setting, whose least is an hour. It removed `/usr/src-26.7-12334a596709` - "the sources of a
  kernel this host no longer runs" - and kept p4's.

On a third machine in qemu the same day: the nano image of OPNsense 26.1.6, kernel 14.3-RELEASE-p10,
its `/var/log` moved onto the disk (System: Settings: Miscellaneous) so that the log of every boot
stayed. Kernel Follower 1.0.0 was installed by hand from its release - the source GitHub serves for
the tag, with its `install/install.sh` (the package is built for 26.7's FreeBSD 15) - and `kfhello`
registered and built for the running kernel.

- **An update.** The page's Update took it to 26.1.11 (14.3-RELEASE-p16) and rebooted it. After the
  reboot the module was stamped for p16, the p10 build kept as `.prev`, and it loaded.
- **A major upgrade, and a staged set.** System: Firmware's upgrade took it from 26.1.11 to 26.7
  (`configctl firmware upgrade`: `opnsense-update -u`, then the upgrade hooks, then the pending
  kernel applied, then a reboot). At this plugin's upgrade hook the 26.7 kernel was still a set
  waiting in `/var/cache/opnsense-update/.sets.pending`. The log reads `kernel to follow: FreeBSD
  15.1-RELEASE-p4 stable/26.7-n284159-abbbe67a45e7 SMP (staged, waiting to be applied)`. The module
  was built against `/usr/src-26.7-abbbe67a45e7`, the sources fetched for that kernel, the 26.1.11
  build kept as `.prev`, and the new one installed - all before the upgrade installed the kernel
  itself. After the upgrade's reboots the machine ran OPNsense 26.7.7 on that kernel; the module's
  stamp matched it, and it loaded. Three later runs, two before the reboot and one after it, found
  the stamp matching and changed nothing.
- **Which run rebuilds at an ordinary update.** On the same machine, 2026-10-29, with `/var/log` on
  the disk: an ordinary update (`configctl firmware update`, 26.1.6 to 26.1.11) rebooted the machine
  by itself, and Kernel Follower ran at 18:47:53 - not a five-minute mark - read the newly installed
  p16 `/boot/kernel/kernel`, built and installed the module by 18:48:48, and the machine then
  rebooted: the stop script at the update's reboot rebuilt it.

1.0.1's branch, run on 2026-10-29 in qemu on OPNsense 26.7.7, before its release commit: the
boot's log lines written once - 5 on the first run, 0 on the second; the room checked before
anything is fetched - with the room asked for set beyond the disk, `only 11284 MB free in /usr`,
and nothing fetched or unpacked; and a Check during a run answered at once, in 0 s - `a run is
under way; check again when it has finished`. Not exercised there: an hour between failed fetches,
a tree never left half written (the refusal came before any fetch), the upgrade hook's time limit
(it finished in 1 s), kernel.old kept while os-xgs-npu's module needs it, the page asking once a
refresh, the one registration rule, and what a removal leaves.

1.0.2's branch, run on 2026-10-30 before its release commit - the fall-back held until the module
matches:

- **In qemu**, OPNsense 26.7.7 on UFS, `/var/log` moved onto the disk so that every boot's log
  stayed. p4 running and in `/boot/kernel`, p1 in `/boot/kernel.old`; `kfhello` registered with
  `CRITICAL=yes` and built for p1, so the kernel on disk needed a rebuild that kernel.old covers;
  p4's sources set aside, so the rebuild had a download of about 350 MB to be cut off in; the
  five-minute cron entry set aside, and the stop hook's limit set to 15 s. A run cut off after 20 s
  had already armed the fall-back before its download - `nextboot.conf` read
  `nextboot_enable="YES" kernel="kernel.old"`, logged as notices (`<29>`), and the page showed no
  warning. The reboot (`rc.reboot`) ran the stop hook, which was cut off at 15 s and said so as an
  error; the machine came up on kernel.old (p1) with the module loaded. On that boot a run armed it
  again and was cut off again, and the next reboot came up on kernel.old again. With the source
  broken, a whole run fetched the sources and failed the build: error lines, the module untouched,
  and the page's warning on. With the source put back, the next run built and installed the module
  for p4 in 1 s and cleared the fall-back (`nextboot.conf` gone, both marks gone, no warning); the
  reboot after it came up on p4, the module loaded, and a run found it matching.
- **On the first XGS 3300**, OPNsense 26.7.8 on ZFS, os-xgs-npu installed with `octep.ko` matching
  p6: `kfhello` registered with `CRITICAL=yes` and built for p4, kernel.old. A run whose download
  was made to take a minute, cut off at 10 s: `/boot/nextboot.conf` read `kernel="kernel.old"`
  with `nextboot_enable = YES` in the pool's boot environment, notices only; the page's status
  read no warning and **Check** said it would rebuild and cancel the fall-back. A whole run then
  built for p6 in 1 s and cleared it. The test module was removed afterwards.

- **After a review of the branch**, which found three faults in the first version of it: armed
  inside the loop, a module the network needs that sorted after another was armed only after that
  one's fetch; let go only when the whole run succeeded, a module the network does not need,
  failing, kept the host one kernel behind; and a run for `ONLY=` one module let go of the fall-back
  another still needed. Armed now before the loop for every module the network needs, and let go
  when those modules alone match. Run again in qemu with a second test module, `kfaaa`, which sorts
  first and is not marked critical, both built for kernel.old: cut off at 20 s, the fall-back for
  `kfhello` was armed before `kfaaa`'s download, its mark naming the kernel and the boot; the reboot
  came up on kernel.old. With `kfaaa`'s source broken, a whole run failed it (rc 1) and built
  `kfhello`, and the fall-back went the moment `kfhello` was installed. With `kfhello` put back to
  its p1 build, a run for `ONLY=kfaaa` armed the fall-back for `kfhello` and did not let it go; a
  whole run then built `kfhello` and did. The reboot after came up on p4. A second look at that
  version found one fault it had brought in: a registration with `CRITICAL=yes` and no `SOURCES`,
  which the loop passes over as broken, armed the fall-back at every boot and kept it for good.
  Such a registration is now passed over there too: in qemu, `kfbad` - an installed module stamped
  for kernel.old, registered with no `SOURCES` - armed nothing, and with it still there `kfhello`
  was armed, built and let go. On the XGS 3300 the cut-off run and the whole run were repeated with
  this last version: armed, then cleared.

Not run for 1.0.2: a reboot on the XGS 3300 (that appliance came up on kernel.old and back the same
day for os-xgs-npu's identical `nextboot` calls), a kernel set still staged (where the fall-back is
not armed ahead), and a fall-back held for os-xgs-npu's module. The page itself was not opened on
the XGS 3300 (it asked for a login); what it reads was.

1.0.3, before its release, on the first XGS 3300 (vendor version 23) and the XGS 136 (vendor
version 21), 2026-11-06, OPNsense 26.7 with os-xgs-npu installed; the release branch installed by
`install/install.sh` from its archive with a commit stamp, as the self-update installs a release.
The stop hook of 1.0.2 and of 1.0.3 run as the shutdown runs it (`FOLLOW` pointing at each one's
follow.sh), with a registration of a module the network needs - an empty file stamped for
kernel.old (15.1-RELEASE-p4) and not for `/boot/kernel` (p6) - in a directory of its own (`CONFD`,
`STATE`, `ARMED`), `NOFETCH=1`, `LIMIT=10`, and `nextboot` itself, cleared after every run:

- **Another run holding the lock** (`lockf` on follow.sh's lock): 1.0.2 waited for it to its limit,
  armed nothing, and said that one the network needs takes kernel.old at the next boot - five runs
  on the XGS 3300, three on the XGS 136. 1.0.3 armed kernel.old first, without the lock, and said so
  after the cut-off, in 12 to 13 s: two runs of the release branch on the XGS 3300 and one on the
  XGS 136, and six of the first version of it, before the review below.
- **No lock**: both armed it; 1.0.3's line after the failed rebuild says so too (3 s, against 1 to
  2 s).
- **kernel.old of another major release** - a file standing in for a 14.3 kernel through
  `KERNEL_OLD`, the module stamped for it: 1.0.2, and 1.0.3's first version, sent the next boot to
  it; 1.0.3 does not - `/boot/kernel.old is FreeBSD 14.3-RELEASE-p16, of another major release than
  FreeBSD 15.1-RELEASE-p6; the next boot is not sent to it` - and the hook says it did not, on both
  appliances.
- **Review of the first version**, which found three faults besides that one: a run that began on
  a staged kernel never let the fall-back go after installing the rebuilt module; "nothing needs it"
  was status 2, which sh also exits with on an error of its own; the changelog left changes out.
  Fixed in #12, with `tools/test-follow.py` at 26 cases (12 of them fail on 1.0.2's scripts).
- **Ordinary restarts** by `rc.reboot`, nothing registered, 1.0.2 and 1.0.3 in turn: the stop hooks
  up to 80-freebsd took 2 s with either; the front ports back after a median 146 s on the XGS 3300
  with both (3 runs each) and after 122 and 124 s on the XGS 136 (6 each, permutation p = 0.20).
- **Soak.** With 1.0.3 and os-watchdog 1.0.2 installed, 20 restarts of the XGS 3300 and 22 of the XGS 136
  by `rc.reboot` in an hour: every one an ordinary reboot (bit 19, the boot's own record), all
  front ports back (12 and 14; medians 148 and 124 s), and no line of either plugin in the system
  log - nothing is registered there, so the stop hook's first look and its run answer at once.

Not run for 1.0.3: a real major upgrade from 26.1 (the major-release rule was run with a stand-in
kernel file), a reboot into kernel.old (each fall-back was read in `/boot/nextboot.conf` and cleared
before any restart), and the rebuilt module landing after the first look (by the tests only).

1.0.5 to 1.0.7, before each release, as their notes give it: 1.0.5's `status.py` and `follow.sh` on the
second XGS 3300 (vendor version 22, OPNsense 26.7.9), os-xgs-npu's `octep.ko` given as installed and
matching its kernel, with its kept build and its follower's last result; 1.0.6 on the second XGS 3300 and
the XGS 136 with os-xgs-npu, the module's last run in the status and read by the installed page; 1.0.7 on
the XGS 136 after its update to OPNsense 26.7.10, the release's **Check** from its own tree giving the new
kernel to follow and `npuep.ko`, followed by os-xgs-npu, matching it, with nothing written. 1.0.5's records
of a module registered with this plugin were not tried on an appliance; `tools/test-follow.py` holds
them. 1.0.8 and 1.0.9 change comments and source headers only; the checks passed for each.

On the second XGS 3300, OPNsense 26.7.11, 2026-12-28, 1.0.10 first and then this code, with a small test
module registered in directories of its own. It was not loaded and no boot was made; `/boot/nextboot.conf`
and the marks were as before at the end:

- **a rebuild** - with both the module built, installed under its new stamp, the one before kept as `.prev`
  under `kernel.old`'s stamp, and the fall-back to `kernel.old` cleared;
- **a module not to be rebuilt, and `kernel.old` another kernel by now** - 1.0.10 left the next boot at
  `kernel.old`, which the module does not match either; this code lets the fall-back go;
- **a `nextboot.conf` that cannot be removed** - 1.0.10 said that it is cleared, took its mark away and left
  the file for good; this code says that it was not removed, keeps the mark, and the next run clears both;
- **os-xgs-npu has the fall-back too, or has sent the next boot to `kernel.emmc-good`** - 1.0.10 took the
  first away and wrote over the second; this code leaves both as they are;
- **the page, a status that does not come** - 1.0.10 drew "Kernel running -" in green; this code says that
  the status could not be read. Its card of the modules names os-xgs-npu as the one that follows its own.

## Installation

It is not in the OPNsense plugin repository, so there is no `pkg install os-kernelfollow`. Install one
of its signed [releases](https://github.com/AbdelmonemAwad/os-kernelfollow/releases):

- **From XGS: Updates**, where [os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu) is
  installed: its *Plugins* tab lists the plugin with its latest release, and **Install** takes that
  release only as signed with the project's release key, and runs the installer it carries.
- **By hand**, anywhere else: take three files of the latest release - `os-kernelfollow-<tag>.tar.gz`,
  `release.json` and `release.json.sig` - and the release key's public half,
  `xgs-release-key-13ed7f86.pub`, from this repository's
  `src/opnsense/scripts/kernelfollow/release-keys/` (its fingerprint is on
  [Is your copy official?](https://npuforge.org/official/#signed-releases)). In the folder that holds
  them, as root:

  ```sh
  openssl pkeyutl -verify -pubin -inkey xgs-release-key-13ed7f86.pub -rawin -in release.json -sigfile release.json.sig
  sha256 os-kernelfollow-<tag>.tar.gz
  tar -xzf os-kernelfollow-<tag>.tar.gz -C /root
  sh /root/os-kernelfollow-<tag>/install/install.sh
  ```

  Run the last two lines only when OpenSSL answers "Signature Verified Successfully" and `sha256`
  prints the digest that `release.json` gives as `sha256` - the checks an update makes.
- **From the release's package** - below.

The installer checks the PHP with `php -l` and the Python with `py_compile` before anything is copied,
copies `src/` onto `/usr/local` (the cron entry and the upgrade and stop hooks with it), puts the page in
the menu (`place-menu.sh`: XGS with os-xgs-npu, System without) and records the commit for the
self-update. Safe to run again: the settings in config.xml are kept, and where the disk has no room for
the new files, the ones before stay as they were. Archives of kernel sources in a `kernel-sources/`
folder in the tree it runs from are copied into the pool, so a machine without internet can build.
The `install/uninstall.sh` of the tree installed, `sh /root/os-kernelfollow-<tag>/install/uninstall.sh`,
removes the plugin and keeps the registrations, the modules and the sources.

**From a release's package.** A release carries `os-kernelfollow-<version>.pkg` and `SHA256SUMS`,
built by `tools/make-package.sh` in the release workflow; it was installed with `pkg add` on a plain
OPNsense 26.7 on 2026-10-29 - see [What is tested](#what-is-tested). The release key does not sign the
package; GitHub signs it as a file of the release, and
`gh release verify-asset <tag> os-kernelfollow-<version>.pkg -R AbdelmonemAwad/os-kernelfollow` checks
it. Check it and read it before adding it, as root:

```sh
sha256sum -c SHA256SUMS
pkg info -lF os-kernelfollow-*.pkg       # every file it will write
pkg add os-kernelfollow-*.pkg
```

`pkg delete os-kernelfollow` keeps the settings, the registrations in `/usr/local/etc/kernelfollow.d`
with the modules they name, and the kernel sources in `/usr/src-*`.

### Building from main (development, unsigned)

`main` is not a release, and nothing signs it. To try it, from a checkout of this repository, on the
firewall, as root: `sh install/install.sh`, removed again by `sh install/uninstall.sh`; or build the
package from the checkout with `sh tools/make-package.sh -o /tmp`.

## Updates

Taken by hand, to this repository's **releases**: from **XGS: Updates**, its *Plugins* tab, where an
[os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu) that lists this plugin is installed - the
tab calls `/usr/local/opnsense/scripts/kernelfollow/self-update.py`, with `check` to ask and without
it to install - or by running that script. The plugin's cron entry runs the follower every five
minutes, never the self-update; no cron entry runs that. It reads the latest release's signed manifest
and, when the release is ahead of what is installed, downloads the archive the manifest names and runs
the `install/install.sh` it carries -
the same script a hand install runs. A change merged on `main` reaches an installed firewall when it
is released, not before.

- **Signed releases** (since 2026-11-07). A release is installed only as signed with the project's release key. It carries
  `os-kernelfollow-<tag>.tar.gz`, the tag's tree made by `git archive`; `release.json`, the manifest - the tag, its
  commit and date, the archive's SHA-256 and size; and `release.json.sig`, the manifest's Ed25519 signature, made by
  the project's private signing repository, never by this repository's CI. The public keys are installed in
  `/usr/local/opnsense/scripts/kernelfollow/release-keys/`. A release whose signature does not verify with one of them,
  or whose archive is not the one signed, is not installed, and a release not signed is not offered. GitHub's API
  and npuforge.org's copy of it no longer choose what is installed, and the tag's commit is confirmed with GitHub
  before the download. A release is made a draft by `release.yml` and published only once it is signed.
- **Only forward.** What is installed is recorded in `/usr/local/share/os-kernelfollow/installed.json`
  by the installer: the commit, from a git checkout or from the `.source-commit` stamp an update
  leaves in the tree. A firewall running something newer than the release - by the date signed - is not taken back; an
  install with no commit recorded takes the latest release once.
- **A package install records no commit**, so its first self-update takes the latest release and
  installs it with `install/install.sh`, outside pkg. A package is updated with a newer package
  instead: `pkg add -f`.
- **What happened** is in the system log as `self-update`, in
  `/usr/local/share/os-kernelfollow/update.json`, and the installer's output in `update.log` beside it.
- `self-update.py check` says what it would do and changes nothing.

Tested by `tools/test-self-update.py`, which the checks run - releases made and signed in the test with
throwaway keys: what is taken and refused, and what an update installs - and on an XGS 3300 through the
*Plugins* tab, with seven other plugins: [the plugins' signed releases, measured](https://github.com/AbdelmonemAwad/os-xgs-npu/blob/main/docs/measurements/signed-plugin-releases-2026-11-07.md).
How a release is laid down is tested by `tools/test-copy-files.py`: each file whole, by a rename, and none of
them where the disk has no room for all; and what the package's removal takes of a release installed over it.

## Where it fits

It is one part of the [os-xgs-npu](https://github.com/AbdelmonemAwad/os-xgs-npu) project, which puts OPNsense on Sophos XGS hardware, and works the way its other plugins do: changes by pull request, a release installed from **XGS: Updates** (listed there since os-xgs-npu 0.1.0-alpha.8, and installed with the project's update since 0.1.0-alpha.8.2), its Arabic in [opnsense-arabic](https://github.com/AbdelmonemAwad/opnsense-arabic)'s catalogue.

<!-- selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json -->

## Self-check

At boot, after every update of OPNsense and after every install or update of the plugin, Kernel Follower looks at
what it relies on in OPNsense as it is on this firewall now: the files, classes, methods, configd actions and
templates its `contract.json` names, and what its own checks read (`configctl kernelfollow selfcheck` runs it by
hand). Where something of a part no longer holds, that part alone is switched off - the rest of the plugin
and the traffic go on - and OPNsense's status, the bell in its header, names it, where it is in use, until a
later check passes again: within the hour, at the next boot or after the next update. Each part in use that is
switched off is an error line in the system log under `kernelfollow`, which os-xgs-npu's problem reporter sends,
keeps or leaves as its owner chose.

| Part | Switched off | What it looks at |
|---|---|---|
| Module rebuild | For a kernel whose version names no stable/ branch, or no commit with no sources of it kept on the firewall, no registered module is rebuilt or installed and no kernel sources are fetched: each that does not match it is handled as a rebuild that failed, so for one the network needs the next boot is sent to kernel.old where it matches that one. follow.sh reads this of each kernel itself, so the next one that it can rebuild for is followed at once, before this check has seen it. os-xgs-npu's own follower and its two modules are never touched. | The version of the kernel in /boot/kernel, read as follow.sh reads it - strings(1) and the line naming its stable/ branch - with the commit its sources are fetched by, or sources of it kept on the firewall. Where the running kernel's own words (uname -v) do not read so, that is a warning. |

What cannot be looked at for a while - a library of PHP's or Python's left out in the middle of an
update, the firewall short of memory or room - is no failure: every part stays as it is, on or off,
a line in the system log says so, and the next hour looks again. What still fails after three hours of that,
with the library still left out, has failed.

The self-checks of all the plugins installed look one after another, so that they do not load the firewall
together; one that has waited half an hour for its turn looks all the same. The record of the
last one is `/var/db/os-kernelfollow/selfcheck.json`. It cannot see what no file and no command shows: how OPNsense
behaves with real traffic.

<!-- selfcheck: end -->

## Licence

BSD 2-Clause - see [LICENSE](LICENSE).
