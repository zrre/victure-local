# Home Assistant integration

Victure Local provides video and audio streaming through
go2rtc, together with an authenticated REST API for camera
controls and health monitoring.

## Requirements

- A running Victure Local Docker deployment.
- Home Assistant.
- WebRTC Camera integration by AlexxIT, available through HACS.
- Network connectivity between Home Assistant and the Docker host.

## 1. Configure WebRTC Camera

Install WebRTC Camera through HACS:

https://github.com/AlexxIT/WebRTC

Add the integration and configure it to use the external
go2rtc instance included with Victure Local.

Example server URL:

    http://victure:API_PASSWORD@DOCKER_HOST_IP:1984

Use GO2RTC_USERNAME and GO2RTC_API_PASSWORD from your
Victure Local .env file.

Do not use the RTSP password for the go2rtc HTTP API.

Available streams:

| Stream | Video codec |
|--------|-------------|
| camera | H.265 |
| camera_h264 | H.264 |

The H.264 stream provides broader browser compatibility.

## 2. Enable Home Assistant packages

Add the following to configuration.yaml if packages
are not already enabled:

    homeassistant:
      packages: !include_dir_named packages

Merge this setting into your existing homeassistant section.

Copy victure.yaml into your Home Assistant packages directory:

    /config/packages/victure.yaml

## 3. Configure secrets

Copy the relevant entries from secrets.example.yaml into
your existing Home Assistant secrets.yaml.

Replace the example IP address with the Docker host IP.

Use the api_token from private/camera.json and retain
the Bearer prefix in victure_auth.

Do not overwrite your existing secrets.yaml.

Validate your Home Assistant configuration and restart
Home Assistant.

## 4. Add the dashboard

Copy dashboard.yaml into a manual dashboard card.

The example includes:

- Live video and audio.
- Pan and tilt controls.
- Day, night and automatic infrared modes.
- Camera connectivity status.
- Session uptime.
- Heartbeat age.
- Video and audio packet counters.

Session uptime refers to the active bridge session,
not the camera's physical power-on time.

## 5. Optional power recovery

A Home Assistant controlled smart plug can be used
to recover an unresponsive camera.

Copy power-cycle.yaml to your packages directory
and configure the corresponding secrets.

Generate a unique webhook ID:

    python3 -c 'import secrets; print(secrets.token_hex(32))'

Set victure_power_switch to the entity ID of the smart
plug powering the camera.

The automation switches off the camera for 30 seconds
and then restores power.

A 15-minute cooldown prevents frequent power cycles.

This feature is optional and experimental.
Automatic hard recovery has not yet been fully validated.

If Home Assistant stops during the power cycle,
the smart plug may remain switched off.

## Security

- Keep API tokens, passwords and webhook IDs private.
- Do not expose the bridge API or go2rtc directly to the Internet.
- Use a trusted local network or a VPN.
- Keep recovery webhooks restricted to local requests.
- Ensure reverse proxies do not expose recovery webhook endpoints.

## Troubleshooting

If the camera is unavailable, check the bridge status:

    docker compose exec bridge python victure_cli.py health

Check the bridge logs:

    docker compose logs --tail 100 bridge

The health endpoint monitors incoming media and heartbeat
packets. It does not independently verify video playback
in the browser.

The Home Assistant REST sensor uses the authenticated
/status endpoint, which remains available during camera
reconnection attempts.

Camera status values:

- healthy: required media and heartbeat checks pass.
- degraded: a session exists but health checks fail.
- offline: no active camera session.

Home Assistant reports unavailable when the bridge API
cannot be reached.

Existing installations must update their package and add
victure_status_url to secrets.yaml, pointing to /status
instead of /health.

The /health endpoint retains HTTP 200/503 semantics for
Docker health checks and external recovery services.

For playback issues, test the camera_h264 stream
in the go2rtc web interface.

