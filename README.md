# VM Panel for KDE

Start a virtual machine, open its desktop and see how much of your computer it’s using. VM Panel lives on the right edge of KDE Plasma and collapses to a small tab when you’re done.

The panel discovers machines from libvirt. You can also set up one Kubuntu guest with NVIDIA passthrough, Moonlight streaming and SSH access.

<p align="center">
  <a href="docs/images/host.png"><img src="docs/images/host.png" width="320" alt="Host tab showing CPU and memory split between desktop apps and a VM, plus temperatures, disks and network activity"></a>
  &nbsp;
  <a href="docs/images/virtual-machines.png"><img src="docs/images/virtual-machines.png" width="320" alt="Virtual machines tab showing Moonlight and shutdown controls, an NVIDIA GPU load graph and guest resource usage"></a>
</p>
<p align="center"><em>Host and Virtual machines tabs with sample data. Select an image to view it at full size.</em></p>

## Want to give a VM your NVIDIA GPU?

You need **two graphics adapters**: one to keep your desktop visible and a spare NVIDIA card for the VM. You also need CPU virtualization and IOMMU enabled in firmware, plus an existing Q35/UEFI Linux VM.

```bash
./setup-gpu --check
./setup-gpu
```

The first command checks compatibility. The second guides you through attaching the card and its audio device, starting the VM and checking the guest driver. You can use it independently of the panel.

See [GPU requirements and setup](docs/passthrough.md) before buying hardware or changing firmware.

## Getting started

You’ll need a Plasma Wayland desktop and an existing libvirt VM. The installer reads your machine settings from a private directory outside the repository.

1. For the panel and streaming features, follow the [setup guide](docs/setup.md) to prepare your local settings and VM definition.
2. Run `./install --check` to validate the templates without changing your desktop.
3. Run `./install` as your desktop user. Open **VM Panel** from KDE’s application menu.

## Everyday controls

| To… | In the panel |
| --- | --- |
| Boot a guest | Open **Virtual machines**, select its name and click **Start VM**. |
| Open a desktop | Choose **Moonlight** for the streaming guest or **Console** for a local view. |
| Open a terminal | Choose **SSH** for a guest with a configured SSH alias. |
| Shut down | Save your work, click **Stop** and confirm **Shut down**. |

To leave Moonlight without shutting down the VM, press **Ctrl + Alt + Shift + Q**.

The panel and launcher use a shared lock to allow one passthrough VM at a time. Direct libvirt commands and Virtual Machine Manager bypass that lock.

## Laptop sleep

The primary VM keeps the desktop busy while it runs. You can still request Sleep or close the lid according to your KDE settings. For GPU passthrough, the panel asks the guest to suspend first. It stays suspended when the laptop resumes. Select **Virtual machines → Wake** to resume it. [Check the requirements and limitations](docs/setup.md#laptop-sleep) before relying on this with unsaved work.

## Why do the memory readings differ?

**Host** shows how much memory each VM holds on your computer. **Virtual machines** shows how much memory the guest OS is using internally. A guest can have plenty of free RAM while the host has very little left.

The host view also shows CPU threads, temperatures, integrated graphics, storage, swap, network and battery. The primary VM reports guest readings through QEMU Guest Agent, with SSH as a fallback. GPU readings require a working NVIDIA driver.

## Repository guide

| Directory | Contents |
| --- | --- |
| [panel](panel/) | KDE interface, host monitoring and VM controls |
| [host](host/) | Launcher, desktop shortcuts and user service templates |
| [workflow](workflow/) | Guest setup, display sync, SSH policy and diagnostics |
| [skills](skills/) | Optional OpenCode instructions for daily use and troubleshooting |

**Keep your settings private.** Never commit a VM definition, keys, credentials, pairing data, diagnostic reports or disk images. The values in [settings.example](settings.example) are placeholders.
