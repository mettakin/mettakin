# Spec: server updates that take effect

Status: built. Decision [16](../decisions.md).

## Why

The server installs security updates on its own, but nothing restarted afterwards. On 2026-12-19 every package was up to date, yet the server had been running an old kernel for 29 days, and nginx and SSH still had the old OpenSSL in memory. An update that isn't running protects nobody.

## Done when

After an update, everything that talks to the internet or holds data (nginx, SSH, the app, the database) runs the new code right away, a new kernel runs by the next night, and nobody had to log in.

## The shape

### Services restart right after an update

[needrestart](https://github.com/liske/needrestart), from Debian, runs after every package change. It finds services still using replaced libraries and restarts them, the app included. A few system helpers aren't safe to restart on a live server (`dbus`, `systemd-logind`, the network client). Those wait for the next reboot, and kernel updates bring one every week or two.

### The server reboots at night, only when an update asks for it

Kernel and `dbus` updates need a reboot. `unattended-upgrades` does it at `reboot_time` (04:00 UTC), after the nightly backup pull at 03:00. Updates install between 06:00 and 07:00 UTC, so a new kernel waits until the next night, about 22 hours. The site is away for about half a minute.

### Old kernels are removed

They pile up with every kernel update. The running one always stays.

### What Debian doesn't update is checked by hand

| What | Pinned in | Who notices |
|---|---|---|
| Django and the other Python packages | `uv.lock` | The weekly audit in CI turns red on a known vulnerability |
| uv | `uv_version` in `deploy/vars.yml` | Nobody automatically. Raise it along with the Python packages |

## Privacy and security

- **Worth protecting:** the server, because it holds every members-only experience.
- **Untrusted input:** none new. Packages come signed from Debian's archive.
- **What could leak:** nothing. No member data is read or logged.
- **Worst realistic outcome:** a bad update breaks the site at night and it stays down until someone looks. The uptime check in [backups and alerts](backups-and-alerts.md#downtime) is there to catch that. Running known holes for weeks is the bigger risk.

## Not now

- The backup server. It may also serve the steward's own use, so this repository doesn't decide when it reboots.
- Automatic pull requests for Python packages. The weekly audit covers the urgent ones.
- Patching the kernel without a reboot. Half a minute at night is fine at this size.

## Tests

Checked by hand, in a throwaway Debian 13 container running the same Ansible tasks:

1. Replace OpenSSL and libc under running services: nginx, SSH and the database restart on their own, and only the helpers named above keep the old library.
2. Mark a reboot as needed and run `unattended-upgrade`: a reboot gets scheduled for `reboot_time`.
3. Without that mark, no reboot is scheduled.

Then on the real server after the deploy: `needrestart -b` lists no service to restart, and the running kernel is the newest one installed.

## Result

2026-12-19, in the container:

- Before: after replacing OpenSSL, nginx kept running on the old one.
- After: nginx, SSH, PostgreSQL, fail2ban and cron restarted within seconds. `dbus`, `systemd-logind` and the unattended-upgrades helper waited, as designed.
- With the reboot mark, a reboot was scheduled for 04:00 UTC. Without it, none.

The same day, a reboot by hand of the real server took it offline for about 30 seconds.

After the first deploy, the same day: `needrestart -b` on the real server lists nothing to restart, and the running kernel (6.12.122) is the newest one installed.

Not seen yet: an update arriving on the real server and restarting things by itself.
