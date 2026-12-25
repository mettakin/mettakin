# Deploy

Sets up a fresh Debian 13 server and deploys Mettakin with [Ansible](https://docs.ansible.com). Running it again deploys the latest `main`.

## Your own copy

1. Point your domain at the server and put your SSH key on it for `root`.
2. Change `domain`, `admin_email` and `repo` in `vars.yml`, and the host in `inventory.ini`.
3. Replace `vault.yml` with your own secret:
   ```sh
   echo "vault_secret_key: $(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')" > vault.yml
   ansible-vault encrypt vault.yml
   ```
   Keep the vault password in `~/.config/mettakin/vault-pass`, or change the path in `ansible.cfg`.
4. Run it from this directory:
   ```sh
   ansible-playbook site.yml
   ```

## Updates

Debian's updates install themselves every morning. Services restart when they need to, and the server reboots at `reboot_time` in `vars.yml` (04:00 UTC) only when an update asks for it. Design: [spec](../docs/specs/server-updates.md).

Python packages and uv are pinned, so you raise them by hand. The weekly audit in GitHub's checks turns red when a Python package has a known vulnerability:

```sh
uv lock --upgrade-package django   # from the repository root, then a pull request and a deploy
```

For uv itself, raise `uv_version` in `vars.yml` and deploy.

To see what's still running old code, or waiting for a reboot:

```sh
ssh <server> needrestart -b
ssh <server> ls /run/reboot-required
```

## Alerts

Server errors and notices of account and story deletions are emailed to `admin_email`, with no member content. Add the mailbox password to the vault and deploy:

```sh
ansible-vault edit vault.yml   # add: vault_email_password: ...
```

It sends on port 587 with STARTTLS, because Hetzner blocks outgoing 465 on new servers. A mail server that only takes 465 needs `EMAIL_PORT=465` in the env.

## Ideas to GitHub

The admin action "Send to builders" opens an issue per idea, and a webhook marks the idea shipped when the issue closes as completed. Design: [spec](../docs/specs/ideas-to-github.md). Skip this and the rest works as before.

1. Set `github_repo` in `vars.yml`, and create the `from-members` label there.
2. Create a fine-grained token: that repository only, Issues read and write.
3. Make a random secret: `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`.
4. `ansible-vault edit vault.yml` and add `vault_github_token: ...` and `vault_github_webhook_secret: ...`, then deploy.
5. In the repository's settings, add a webhook: URL `https://<domain>/ideas/github/`, content type JSON, the secret from step 3, events: Issues only. GitHub's first `ping` should get `204`.

## Backups

A second server pulls an encrypted dump every night and keeps 30 days. Design: [spec](../docs/specs/backups-and-alerts.md).

1. Make a key pair on your own computer: `age-keygen -o mettakin-backup.key`. Put the file in your password manager plus one offline copy, then delete it. Losing it makes every backup useless.
2. Put its public key (`age1...`) in `backup_age_recipient` in `vars.yml`.
3. Add the backup server under `[backup]` in `inventory.ini`, with root SSH access for you.
4. Optional: create a check at [healthchecks.io](https://healthchecks.io) (daily, 26 hours grace) that emails an address outside your domain, and add its ping URL as `vault_healthchecks_url`.
5. Run `ansible-playbook site.yml`. Test at once: `ssh <backup server> systemctl start mettakin-backup-pull`, then `journalctl -u mettakin-backup-pull`.

### Restore

The decrypted data only ever flows through a pipe, never onto disk.

1. New server: `ansible-playbook site.yml` creates the roles and an empty database.
2. `ssh <server> systemctl stop mettakin`, then from your own computer, where the private key is:
   ```sh
   ssh <backup server> cat /var/lib/mettakin-pull/dumps/<file>.dump.age \
     | age -d -i <private key> \
     | ssh <server> sudo -u postgres pg_restore --no-owner --role=mettakin -d mettakin
   ```
3. Before restarting, reapply deletions since the dump. Keep the two lists separate: a story number passed to the account command would delete a member.
   - "Member N deleted": `sudo -u mettakin mettakin-manage reapply_deletions <member numbers>`
   - "Story N deleted": `sudo -u mettakin mettakin-manage reapply_story_deletions <story numbers>`
4. `systemctl start mettakin`. Compare the counts with the dump's `.counts` file.

**Drill every 3 months** into local Podman with `postgres:17` or newer, on an encrypted disk only, then `podman volume rm`.

## On the server

```sh
sudo -u mettakin mettakin-manage createsuperuser
journalctl -u mettakin
```
