# Set up VM Panel

This guide assumes an existing Kubuntu guest on `qemu:///system`. The streaming workflow expects a file-backed system disk and a dedicated NVIDIA GPU with a separate audio function. The host must have its own display adapter.

If the VM does not have the GPU yet, follow [the guided passthrough setup](passthrough.md) first. Export the VM definition after the assignment is in place.

## 1. Check your tools

- **Host:** Plasma Wayland, LayerShellQt, PyQt6 Quick/QML and QtTest, Python libvirt, psutil, Pillow, `python3-dbus`, `python3-gi`, QEMU/KVM, virt-manager, OpenSSH, `jq`, `kscreen-doctor`, `lspci`, `fuser`, Konsole and KDialog.
- **Guest:** Plasma Wayland, a working NVIDIA driver, OpenSSH, QEMU guest agent and Sunshine.
- **Streaming:** A paired Moonlight AppImage on the host. Use the Desktop application in Sunshine.

## 2. Create a private configuration

From the repository root, run the following once. Replace `YOUR_DOMAIN` with the existing libvirt name. Keep this directory outside your checkout.

```bash
umask 077
config="$HOME/.config/linux-host-dev-env"
mkdir -p "$config"
cp -n settings.example "$config/settings.json"
virsh -c qemu:///system dumpxml --inactive YOUR_DOMAIN > "$config/domain.xml"
```

Review the XML before using it. **The launcher redefines the stopped VM from this file’s installed copy.** Check its disk, firmware, network, UUID and PCI assignments. Back up the powered-off VM separately. Never attach the same writable disk to another running VM.

Edit `settings.json`:

| Field | What to enter |
| --- | --- |
| `launcher` | A unique command name for the launcher and its services. Keep it stable across updates. |
| `guest_user`, `ssh_alias` | Guest login name and the host’s OpenSSH alias for it. |
| `guest_ip` | Stable private IPv4 address for SSH forwarding and Moonlight. The example uses an unroutable documentation address. |
| `bind_ip`, `bind_port` | An unused loopback address and unprivileged port for SSH. |
| `storage_uuid` | Filesystem UUID from `findmnt -no UUID -T /path/to/disk` on the host. |
| `gpu_pci` | Full PCI address from `lspci -D`, including the domain and function `.0`. |
| `gpu_id` | Hex device ID from `/sys/bus/pci/devices/<gpu_pci>/device`, including `0x`. |

The launcher expects exactly two managed PCI assignments: the GPU and its `.1` audio function. Both must be isolated together in one IOMMU group. Never detach an adapter driving the host display.

## 3. Validate and install

```bash
python3 panel/test_panel.py
./install --check
./install
```

The check validates local configuration and renders templates in memory. It does not probe hardware. Installation copies the panel, shortcuts, systemd user units, guest helpers and skills into your home directory. It starts the panel, SSH proxy and display timer. It does not boot the guest.

The installer replaces `@FIELD@` tokens with local values. Use the **installed** scripts for all commands below. Replace `<launcher>` with the name you chose.

- Put the executable Moonlight AppImage at `~/.local/share/<launcher>/Moonlight.AppImage`.
- Configure your SSH alias to use the selected loopback address, port, guest user and dedicated identity. Verify the server fingerprint through the VM console.
- The primary VM reports hardware usage through QEMU Guest Agent. The panel runs a fixed read-only probe as the configured guest user. It falls back to SSH if the agent is unavailable.
- Unlock your passphrase-protected key with `ssh-add` for display sync, automatic verification and SSH telemetry. Keep the matching `.pub` file beside the private key. Background SSH checks pause when the key is locked to avoid repeated login attempts.
- Additional guest labels and SSH aliases belong in `~/.local/share/vm-panel/profiles.json`, keyed by domain UUID.
- The two skills install under `~/.config/opencode/skills`. Avoid registering the repository as a second skill source.

## 4. Guest helpers

For a fresh setup, review the installed `guest-setup` script first. It installs packages and **replaces Sunshine settings**. Copy it, `sync-screen`, `gpu-defaults`, `kwin-gpu` and a verified `sunshine.deb` into the guest user’s home. Run `sudo bash guest-setup` there. Enable Sunshine in the desktop session and pair Moonlight.

On the next Plasma Wayland login, `kwin-gpu` puts NVIDIA first for desktop composition and keeps Virtio for the virtual monitor. Check `qdbus6 org.kde.KWin /KWin supportInformation | grep 'OpenGL renderer string'` in the guest. If the screen stays blank, use SSH or a text console to remove `/etc/systemd/user/plasma-kwin_wayland.service.d/90-rtx.conf` and start a fresh desktop session.

For optional single-key SSH access, test your dedicated key first. Keep console access open. Install only its public key as `/etc/ssh/kubuntu-vm.pub` (root-owned, mode `0644`) and the rendered `00-vm-key.conf` under `/etc/ssh/sshd_config.d/`. Validate with `sudo sshd -t`, inspect `sudo sshd -T`, reload SSH and test a separate connection before closing the console.

## 5. Check the result

Run `<launcher> status`, then `<launcher> start` if the guest is off. Use `<launcher> launch` to connect. Run `python3 ~/.local/share/<launcher>/verify` to check the display mode, guest picture and graphics stack. Confirm moving windows and the cursor in Moonlight separately.

## Laptop sleep

While your desktop session is active, `vm-panel-sleep.service` asks logind to inhibit automatic idle actions when the configured VM runs. KDE can also keep the screen lit. Explicit sleep still follows the host’s power settings and any independent inhibitors. Check `systemd-inhibit --list` for `idle` in block mode and `sleep` in delay mode.

For passthrough, the service uses QEMU Guest Agent to request guest suspend-to-RAM before host sleep. The guest needs ACPI S3, a working guest agent and the NVIDIA suspend/resume hooks. It waits up to 25 seconds, subject to logind’s deadline. Host sleep can proceed even if the guest does not respond.

After laptop resume, the guest stays **Suspended** until you select **Virtual machines → Wake**. Restarting the coordinator also leaves it suspended. Suspend-to-RAM retains the guest’s RAM and GPU assignment. Use the panel’s **Sleep** button before laptop sleep if you want to release those resources.

GPU recovery depends on hardware and firmware. Save your work before testing a sleep cycle. Check `journalctl --user -u vm-panel-sleep.service` and the guest’s `nvidia-smi` afterward. The service never resets a GPU or powers off a guest.

For a stricter host check, review `host/install-suspend-check` and run `sudo bash host/install-suspend-check "$(virsh -c qemu:///system domuuid VM_NAME)"` with your VM name. This adds a systemd precondition for normal host suspend. An active PCI guest with that UUID must reach ACPI S3 first. A failed check cancels suspend, including lid-triggered suspend. Check that the laptop actually sleeps before packing it. This check does not cover other sleep modes or direct kernel requests.

### Sleep and release the GPU

Use a guest kernel with Virtio GPU freeze and restore support (Linux 7.3 or a backport) and matching NVIDIA modules. Without those callbacks, applications can survive hibernation while the display stops responding. Check for `virtgpu_restore` in the guest’s `/proc/kallsyms`. The setup script uses ACPI platform hibernation, sets the swap file offset before the initramfs attempts to load the image, and sets `pm_async=0` inside the VM to serialize device power transitions after a Virtio GPU control queue timeout.

For Sunshine on Plasma, run `sudo bash setup-stream-sleep "$USER"` in the guest from the desktop account. This stops Sunshine before NVIDIA saves GPU state and starts it again after NVIDIA resumes if it was active. Reconnect Moonlight after waking. The user unit also stops before KWin during session shutdown.

For the primary Kubuntu VM, run `bash setup-vm-sleep` as root **inside the guest** after reviewing the script from `workflow/`. It targets initramfs-tools with a single active ext4 `/swapfile`, a matching current boot kernel and NVIDIA sleep services. It rebuilds the current initramfs and requires NVIDIA preparation to succeed before guest suspend or hibernation. Reconfigure after replacing swap. Hibernation writes sensitive memory contents to guest storage; protect the VM disk accordingly.

Choose **Sleep** and confirm to hibernate. Wait for inactivity before starting another VM. **Wake** uses the standard guarded GPU start. The Sleeping label records a requested hibernation followed by power-off; it cannot verify the saved image. Keep the same VM hardware and disk, avoid fallback boots, and save work before testing. A failed driver check, insufficient free swap or a kernel change can prevent hibernation.
