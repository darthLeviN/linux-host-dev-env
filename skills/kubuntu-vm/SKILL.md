---
name: kubuntu-vm
description: Operate the configured Kubuntu guest through VM Panel, SSH and Moonlight.
---

## Identify the guest

Use `virsh -c qemu:///system dominfo @UUID@` to confirm the configured domain `@DOMAIN@`. Reuse a running session. Distinguish the host from the guest before changing either.

## Start and connect

- Start a stopped guest with `~/.local/bin/@LAUNCHER@ start`. Respect the passthrough lock. Never stop a different guest without permission.
- Open the desktop with `~/.local/bin/@LAUNCHER@ launch` when requested. Check for an existing Moonlight stream first.
- Use `ssh -oBatchMode=yes -oConnectTimeout=5 @SSH_ALIAS@ hostname` to confirm access. If the agent is locked, have the user unlock the key locally. Keep host-key checking enabled.
- Run guest commands through `ssh @SSH_ALIAS@`. For graphical commands use the guest’s `systemd-run --user --wait --pipe` so the application inherits the Plasma environment.
- Transfer files with `scp` using the same alias. Never mount a running guest’s disk on the host.

## Monitor and stop

Open VM Panel’s **Host** tab to see the guest’s share of physical resources. Use **Virtual machines** for internal readings. Check `python3 ~/.local/share/@LAUNCHER@/verify` for graphics and display diagnostics.

Leave the guest running unless shutdown is requested. Save active work before `~/.local/bin/@LAUNCHER@ stop` and verify the domain state. Never force a shutdown to clear a timeout.
