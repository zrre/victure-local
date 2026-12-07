# Automatic camera recovery

The recovery watchdog is an optional host-side service
for Linux systems running Docker and systemd.

The bridge already reconnects automatically after
communication failures. This watchdog provides an
additional recovery layer for prolonged outages.

## Recovery sequence

1. Check bridge health every 30 seconds.
2. Monitor unhealthy status for at least 180 seconds.
3. Restart the bridge container.
4. Wait up to 90 seconds for recovery.
5. If necessary, stop the bridge and invoke the
   Home Assistant power-cycle webhook.
6. Wait 90 seconds for camera initialization.
7. Start the bridge and verify its health.

Recovery attempts are rate-limited. Hard recovery is
limited to three attempts per hour, with a minimum
15-minute cooldown between hard recovery attempts.

State persists across watchdog executions and host
restarts.

The watchdog respects manually stopped containers,
except when completing an interrupted hard recovery.

The bridge health policy is respected, including
VICTURE_REQUIRE_AUDIO=false.

## Requirements

- Linux with systemd
- Docker
- Python 3.11 or compatible Python 3
- A configured Home Assistant power-cycle automation
- A smart plug controlling the camera power supply

The watchdog uses only the Python standard library.

## Installation

Run these commands from the repository root on a
new recovery host:

```bash
sudo install -D -m 0755 recovery/watchdog.py \
  /usr/local/lib/victure-recovery/watchdog.py

sudo install -m 0644 recovery/victure-recovery.service \
  /etc/systemd/system/victure-recovery.service

sudo install -m 0644 recovery/victure-recovery.timer \
  /etc/systemd/system/victure-recovery.timer

if ! sudo test -e /etc/victure-recovery.env; then
  sudo install -m 0600 recovery/recovery.env.example \
    /etc/victure-recovery.env
fi
```

Edit the configuration:

```bash
sudoedit /etc/victure-recovery.env
```

Configure the Home Assistant webhook automation from
home-assistant/power-cycle.yaml before enabling recovery.

Verify that the webhook controls only the intended
camera power supply.

Enable the timer:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now victure-recovery.timer
```

## Monitoring

```bash
systemctl status victure-recovery.timer

journalctl -u victure-recovery.service -f
```

Show recovery events without routine systemd messages:

```bash
journalctl -u victure-recovery.service \
  --since today --no-pager |
  grep -vE 'systemd\[1\]: (Starting|Finished|.*Deactivated successfully)'
```

## Disable recovery

```bash
sudo systemctl disable --now victure-recovery.timer
```

## Security

The watchdog runs as root because it manages Docker
containers and must be installed only on a trusted host.

Keep /etc/victure-recovery.env private with mode 0600.

Never commit real webhook IDs or private configuration.

Use HTTPS for Home Assistant when traffic crosses an
untrusted network.

Do not configure multiple independent power-cycle
watchdogs for the same camera.

## Recovery safety checks

Recovery requires an explicit offline or degraded status
from the authenticated bridge API.

Authentication errors, API timeouts, invalid responses
and Docker execution failures are treated as unknown
camera status and do not trigger camera recovery.

Before hard recovery, the watchdog checks camera status
again. A failed Docker restart does not trigger a
camera power cycle.
