# Helping someone set up GPU passthrough

Use `./setup-gpu --check` from the checkout first. Read [the supported configuration](docs/passthrough.md) and resolve what you can locally. Do not ask the user to collect command output, edit XML, look up PCI addresses, or troubleshoot on your behalf.

- Identify the intended VM and card by inspection. If several are plausible, ask one short question using VM names and human-readable GPU models. Pass the answer via `--vm` or `--gpu`. Never pick the first card just to proceed.
- When authorized to attach the devices and start the VM, run `./setup-gpu --yes`. Add `--install-driver` only with permission to install guest packages. Never ask twice for permission already given. Keep password entry and Secure Boot enrollment local.
- Treat exit 2 as a decision point. Resolve missing tools, storage mounts, guest-agent readiness and configuration problems yourself where safe. Ask only when you need a decision, access, physical action or unsaved work protected. Explain what the person needs to do and why in one sentence, then resume from the check.
- For exit 1, inspect the private diagnostic and relevant libvirt logs yourself. Identify and address the cause before retrying. Never paste logs, credentials or machine settings into the repository. Never loop on a failing start.
- Preserve running work and isolation. Never force shutdown, detach active displays, bypass a lock, weaken IOMMU isolation, blacklist drivers or change the host bootloader to make a check pass.
- Verify the result with `./setup-gpu`. Distinguish the guest driver seeing the card from a working stream. Give a short factual result. If a genuine blocker remains, describe the specific action needed; never claim success based on configuration alone.
