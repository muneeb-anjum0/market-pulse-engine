# A spare Razer, with a second job

[Back to the project](../README.md) · [Run the stack](operations-and-api.md#first-start) · [AI budget](ai-and-rag.md#1-neural-networks-five-models-one-older-gpu)

This started with a laptop that still worked perfectly well, but no longer needed
to be the everyday machine. The Core i7-8750H, 16 GB DDR4 and GTX 1060 6 GB made it
a good little local compute node. Ubuntu Server took over the quiet background
work; Fedora stayed the machine I actually sit in front of.

The reference host is `gpu-node`, running headless Ubuntu 24.04.5 LTS. NVIDIA
identifies its card as a **GTX 1060 with Max-Q Design**. The driver currently reports
580.196.07 and 6,144 MiB of device memory. These notes describe that installation,
not a promise that every Razer model exposes the same firmware controls.

## Start with a machine you can reach

A practical order is to install Ubuntu Server, get SSH working, and confirm you
can log in from Fedora before putting the laptop out of the way. Keep a way back
in if a network or lid setting turns out differently than expected.

The reference addresses are:

| Path | Address | Use |
|---|---|---|
| Home LAN | `192.168.100.10` | SSH and dashboard on the local network |
| Tailscale | `100.126.159.102` | Private access away from the home LAN |
| Dashboard listener | `0.0.0.0:8000` | FastAPI listens on the server's interfaces |

A router DHCP reservation is an easy way to keep the LAN address stable. If you
use static host configuration instead, choose an unused address and the correct
local gateway. The addresses above belong to this installation, not a universal
network recipe.

After enrolling the server and Fedora client in the same tailnet, these read-only
checks help confirm the route:

```bash
ip -brief address
tailscale status
tailscale ip -4
curl -fsS http://192.168.100.10:8000/health
curl -fsS http://100.126.159.102:8000/health
```

The app has no public login layer. Keep it on trusted LAN/Tailscale paths unless
you add appropriate authentication and TLS in front of it. PostgreSQL, Redis and
the worker's internal inference port are not published by Compose.

## Keep the laptop comfortable

The closed-lid, light-load target is around **41 to 48 C**; a read-only check during
this documentation pass showed **43 C**. The GPU has also reached the low-to-mid
60s during recorded inference checks. Those observations describe different loads,
not one flat temperature promise. Room temperature, dust and lid position matter.

The machine needs clear intake and exhaust space. A closed lid should not block
hinge ventilation or trap the base against fabric. Watch an actual scrape and
inference cycle before leaving it unattended, and let the fans do their job.

On the reference host, `/etc/systemd/logind.conf` contains:

```ini
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
```

That keeps the host available when the lid closes. It does not improve cooling by
itself. Review changes with local access available; this repository does not
install or change your logind configuration.

The application pauses enrichment at 95 C. Generation also has thermal and memory
guards. Its target is below 5.2 GiB total VRAM, with a 4.8 GiB PyTorch allocator cap.
Default batches are 64 and shrink after an OOM. These are the controls implemented
by the application, independent of optional host tuning.

## Persistence and clock tuning: check the actual result

The repository includes optional templates in `infra/systemd/`. They are not
installed or enabled automatically. The reference host has a locally configured
`nvidia-tune.service`, shown here to explain its limits:

```ini
[Unit]
Description=GTX 1060 85% Sustained Tuning
After=nvidia-persistenced.service

[Service]
Type=oneshot
ExecStart=/usr/bin/nvidia-smi -pm 1
ExecStart=/usr/bin/nvidia-smi -pl 60
ExecStart=/usr/bin/nvidia-smi -lgc 200,1506
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
```

There is an important catch on this Max-Q: the driver reports that changing the
power limit and locking GPU clocks are **not supported**. The commands return
warnings, and the oneshot unit can still show success. Persistence mode is enabled,
but a 60 W limit or 1506 MHz clock ceiling must not be presented as enforced here.
The reported maximum graphics clock is 1670 MHz; that is a hardware-reported maximum,
not proof of an active clock lock.

These checks show the difference between the unit configuration and the device:

```bash
systemctl cat nvidia-tune.service
systemctl status nvidia-tune.service --no-pager
journalctl -u nvidia-tune.service -b --no-pager
nvidia-smi --query-gpu=temperature.gpu,persistence_mode,power.limit,clocks.gr,clocks.max.gr --format=csv
```

On another GPU, supported tuning controls may differ. Confirm support and the
measured result before relying on a clock or power setting for thermal planning.
No host settings were changed while writing these guides.

## Give Docker access to CUDA

Install Docker Engine, the Compose plugin, a working NVIDIA driver and NVIDIA
Container Toolkit before starting the project. Check the host first, then the same
runtime image used by the worker:

```bash
nvidia-smi
docker compose version
docker run --rm --gpus all pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime nvidia-smi
```

If the host sees the GPU and the container does not, inspect the toolkit/runtime
configuration before debugging the Python models. The GPU overlay reserves one NVIDIA GPU for `gpu-worker`. The API sends query
embeddings and reranking requests to that worker, which also owns CPU fallback models.

The driver advertises CUDA 13 compatibility, while the worker deliberately uses
PyTorch 2.5.1 with a CUDA 12.4 runtime for Pascal compatibility. The worker base
provides Python 3.11. API and scraper containers use Python 3.12.

The RAM budget leaves space for the rest of the laptop:

| Container | Memory cap |
|---|---:|
| postgres | 3 GiB |
| redis | 512 MiB |
| scraper | 1.5 GiB |
| gpu-worker | 10 GiB |
| api | 2 GiB |
| Combined | 17 GiB in configured limits |

Compose also sets swap limits equal to those caps. Persistent volumes keep the
database and model downloads across restarts. Start the stack with the
[operations guide](operations-and-api.md#first-start), then inspect actual memory
and temperatures instead of assuming the caps make every workload comfortable.

## The Fedora `pulse` workflow

The everyday goal is simple: type `pulse`, open the browser, read. The server
normally stays up, so this is mostly a convenient shortcut.

The Fedora client's personal script is not part of this checkout and cannot be
verified from the Ubuntu host. Here is a small example you can adapt on Fedora.
First give SSH an alias in `~/.ssh/config`:

```sshconfig
Host gpu-node
    HostName 192.168.100.10
    User muneeb
```

Then put this example in `~/.local/bin/pulse` and make it executable:

```bash
#!/usr/bin/env bash
set -euo pipefail
server="${PULSE_HOST:-gpu-node}"
address="${PULSE_URL:-http://192.168.100.10:8000}"
ssh -o ConnectTimeout=5 "$server" 'cd ~/vantage && docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d'
xdg-open "$address" >/dev/null 2>&1 &
```

```bash
chmod +x ~/.local/bin/pulse
pulse
PULSE_HOST=muneeb@100.126.159.102 PULSE_URL=http://100.126.159.102:8000 pulse
```

Use your own SSH user and local path. Docker must already be usable by that server
account. The launcher starts existing images without rebuilding them or touching
article data; planned code upgrades still belong in the explicit
[operating workflow](operations-and-api.md#everyday-commands).
