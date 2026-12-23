---
name: gpu-passthrough
description: Check libvirt PCI passthrough, NVIDIA rendering, Sunshine capture, Moonlight playback and display sync.
---

## Before starting

For initial setup, use `./setup-gpu --check` in the project checkout. Follow `AGENTS.md` and `docs/passthrough.md` there. Inspect private logs and solve recoverable problems yourself. Only ask the user for choices, permissions or actions you cannot perform. Verify the guest driver with `./setup-gpu` before reporting success.

Check `virsh -c qemu:///system dominfo @UUID@`. The installed template is `~/.local/share/@LAUNCHER@/domain.xml`. Keep the private source XML outside Git. Verify the disk filesystem, GPU device ID, host display ownership and IOMMU group before changing hardware assignments.

Use `~/.local/bin/@LAUNCHER@ start` for a stopped guest. Do not bypass the shared lock, detach a host display, force resets or change host boot options. For devices with reset issues, prefer a clean shutdown followed by a host-initiated guest start.

## Diagnose in order

1. Check `lspci -nnk -s @GPU_PCI@` on the host and `ssh @SSH_ALIAS@ nvidia-smi` in the guest.
2. Run `python3 ~/.local/share/@LAUNCHER@/verify`. Check KWin’s own OpenGL renderer via `qdbus6 org.kde.KWin /KWin supportInformation` in the guest session. An NVIDIA GLX client or active NVENC stream can coexist with CPU desktop composition. Check Vulkan separately.
3. Compare the active modes from `kscreen-doctor -j` on both desktops. Check the `@LAUNCHER@-screen.timer` user unit and SSH agent if sync fails.
4. For black frames, compare the VM console with the decoded Moonlight picture. Check KWin buffer imports and Sunshine capture errors. Preserve the Plasma and Sunshine PRIME exceptions when the desktop uses a virtual monitor.
5. Verify a moving application and cursor in Moonlight. Encoder availability, negotiated refresh rate and delivered frames per second are separate measurements.

Keep SSH keys, Sunshine credentials, logs and screenshots private.
