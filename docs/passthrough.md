# Give a VM a dedicated NVIDIA GPU

The VM takes exclusive control of the card until it shuts down. The host keeps its own graphics adapter. You can still use the VM’s regular graphical console.

## What you need

| Check | Requirement |
| --- | --- |
| Host computer | An x86-64 Linux desktop with KVM and system libvirt. Your account must be able to manage VMs in Virtual Machine Manager. |
| Firmware | Enable CPU virtualization (**SVM** or **VT-x**) and device isolation (**AMD-Vi/IOMMU** or **VT-d**). On dual-GPU laptops use hybrid graphics. |
| Host display | At least one monitor connected to a different adapter, usually integrated graphics. Move any external displays off the NVIDIA card. |
| Guest GPU | A spare NVIDIA GPU with its HDMI audio function. They must be the only two devices in their IOMMU group. The tool checks this automatically. |
| VM | An existing persistent x86-64 KVM guest with Q35, UEFI, Virtio video and a graphical console. Keep the virtual display. Start from a normal shutdown, not a saved session. |
| Guest software | Ubuntu or Kubuntu with QEMU Guest Agent and its libvirt channel for automatic verification. NVIDIA drivers must support the card. Guest internet access is needed to download drivers. |

The tool does not create a VM or change its CPU, RAM, disks or firmware. It expects a dedicated graphics function `.0` and audio function `.1`. Single-GPU hosts, shared isolation groups, headless hosts and VMs with unrelated passthrough devices are outside this workflow. Some laptop GPUs also have firmware or reset limitations that software cannot detect in advance.

## First run

1. Back up the VM. If you need to install the guest agent, run `sudo apt install qemu-guest-agent` **inside the guest**. In Virtual Machine Manager, check for the QEMU guest agent channel. Save your work and shut the guest down.
2. Open a terminal in the project directory **on the host**, using your regular desktop account.
3. Run `./setup-gpu --check` for a read-only compatibility check. On Ubuntu, `./setup-gpu` can offer to install missing Python libvirt bindings and `psmisc`.
4. Run `./setup-gpu`. Choose the VM or GPU if prompted. Confirm the handoff. The tool saves the old definition, attaches graphics and audio, and starts the VM. It hides the GPU option ROM and keeps the virtual console.
5. If the guest is missing NVIDIA tools, the installer can offer Ubuntu’s recommended driver. Allow time for downloads. Complete any Secure Boot enrollment in the guest console. After a driver change, shut down normally and run `./setup-gpu` again.

**How do I know it worked?** The tool checks both live PCI assignments, their host VFIO drivers and the NVIDIA device ID reported by the guest. You can also run `nvidia-smi` in the guest. Moonlight and display streaming are [separate setup steps](setup.md).

## Repeat runs and recovery

Running the command again on a configured, running VM checks the driver without restarting it. Setup never forces a shutdown. If libvirt rejects the start and the guest stays off, the tool attempts to restore the original definition. Private backups and diagnostics live in `~/.local/state/linux-host-dev-env/`.

If you already installed the panel, keep its private `domain.xml` consistent with the new assignment before starting the VM from the panel. Its launcher reapplies the installed template at startup.

## Automation

`--vm NAME` and `--gpu ADDRESS` select explicit targets. `--yes` authorizes the assignment and start. `--install-driver` separately authorizes installing a missing guest driver via `ubuntu-drivers`. Without a terminal the tool never guesses between candidates or grants itself permission.

Exit `0` means the requested check or verification completed, `2` means input or a prerequisite is needed, and `1` indicates a diagnostic was recorded. A declined prompt leaves the machine unchanged. Run `python3 -m unittest test_gpu_setup` for isolated tests.
