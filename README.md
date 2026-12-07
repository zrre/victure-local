# Victure Local

[![Tests](https://github.com/zrre/victure-local/actions/workflows/tests.yaml/badge.svg)](https://github.com/zrre/victure-local/actions/workflows/tests.yaml)

Local streaming and Home Assistant integration for Victure IP cameras,
without camera firmware modifications or a vendor SDK runtime dependency.

Victure Local implements the camera's local communication protocol
and provides a Docker-based bridge for video, audio and camera controls.

## Features

- Local LAN discovery and P2P communication
- ENet transport
- H.265 video streaming
- G.711 A-law audio
- RTSP and WebRTC through go2rtc
- Optional H.264 transcoding for browser compatibility
- Intel VAAPI hardware acceleration
- Pan and tilt (PTZ) controls
- Infrared day, night and automatic modes
- Authenticated REST API
- Automatic session reconnection
- Media watchdog and health monitoring
- Home Assistant dashboard and configuration examples
- Optional smart plug recovery automation
- Camera credential extraction and setup utilities

## Compatibility

| Camera | Firmware | Status |
|--------|----------|--------|
| Victure PC530 | 1.2.2 | Tested |
| Other Victure models | Various | Unverified |

The reference deployment runs on a Linux x86-64 Docker host.

This is an experimental project and is not affiliated with
Victure or Nooie.

## Architecture

```mermaid
flowchart LR
    A[Victure Camera] <-->|LAN P2P / ENet| B[Victure Local Bridge]
    B -->|RTSP| C[go2rtc]
    C -->|WebRTC / RTSP| D[Home Assistant]
    D -->|Authenticated REST API| B
    D -.->|Optional power recovery| E[Smart Plug]
    E -.-> A
```

The bridge communicates directly with the camera over the local
network. go2rtc provides streaming and optional transcoding.

The vendor SDK is not required at runtime.

## Requirements

- Linux host
- Docker Engine and Docker Compose
- Python 3 for the setup utilities
- An already provisioned Victure camera
- Camera and Docker host on a reachable local network
- Credentials belonging to your own camera
- A compatible vendor SDK library for one-time RPC suffix extraction

Initial camera pairing and Wi-Fi provisioning are outside
the scope of this release.

Ethernet and already configured Wi-Fi cameras can be used.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/zrre/victure-local.git
cd victure-local

umask 077
mkdir -p private
cp .env.example .env
chmod 600 .env
```

### 2. Obtain camera credentials

The repository includes a mitmproxy addon that extracts device
credentials from the official application's device-list response.

Only capture traffic and credentials from devices and accounts
that you own or are authorized to administer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install mitmproxy
```

Start the extraction addon:

```bash
mitmdump -s tools/extract_credentials.py \
  --listen-host 0.0.0.0 \
  --listen-port 8080 \
  --set flow_detail=0
```

Configure your own mobile device to use the proxy and open
the official camera application.

The extractor processes the device-list response and stores
the extracted credentials under:

    private/credentials/

Stop the proxy after extraction. Remove the temporary proxy
configuration and trusted interception certificate from your device.

Never publish the extracted credentials.

### 3. Extract the RPC suffix

Obtain the compatible original libnooie.so from your own
authorized application or SDK copy.

```bash
python3 tools/extract_rpc_suffix.py \
  /path/to/libnooie.so \
  --output private/rpc-suffix.bin
```

The extraction utility supports the library format used
during development. Other library builds may be incompatible.

The extracted suffix is used by the Python implementation.
The original library is not required by the running bridge
and is not distributed with this project.

### 4. Generate the camera configuration

```bash
python3 tools/setup_camera.py
```

The setup utility prepares:

    private/camera.json

It generates the required protocol payloads and a random
camera control API token.

Keep the entire private directory confidential.

### 5. Configure Docker

Edit .env and configure the following variables:

| Variable | Description |
|----------|-------------|
| VICTURE_CAMERA_IP | Camera IP address |
| VICTURE_LOCAL_IP | Docker host LAN IP address |
| VICTURE_DISCOVERY_PORT | LAN discovery port |
| LOCAL_UID | Linux user ID |
| LOCAL_GID | Linux group ID |
| API_PORT | Camera control API port |
| VICTURE_REQUIRE_AUDIO | Require audio for healthy status (default: true) |
| GO2RTC_USERNAME | go2rtc username |
| GO2RTC_API_PASSWORD | go2rtc HTTP API password |
| GO2RTC_RTSP_PASSWORD | RTSP password |
| TZ | Timezone |

Obtain your Linux user and group IDs:

```bash
id -u
id -g
```

Generate separate random passwords:

```bash
openssl rand -hex 32
openssl rand -hex 32
```

Ensure that the configured container UID and GID can read
the private configuration files.

```bash
chmod 600 private/camera.json
chmod 600 private/rpc-suffix.bin
```

### 6. Start the deployment

```bash
docker compose build
docker compose up -d
docker compose ps
```

Check camera health:

```bash
docker compose exec bridge python victure_cli.py health
```

View logs:

```bash
docker compose logs -f bridge
```

## Streaming

Open the go2rtc web interface:

    http://DOCKER_HOST_IP:1984

Authenticate using the configured go2rtc username and API password.

Available streams:

| Stream | Description |
|--------|-------------|
| camera | Original H.265 video and audio |
| camera_h264 | On-demand H.264 transcoding |

RTSP endpoints:

    rtsp://DOCKER_HOST_IP:8554/camera
    rtsp://DOCKER_HOST_IP:8554/camera_h264

Use the configured RTSP credentials.

The H.264 stream provides broader browser compatibility.

## Optional hardware acceleration

For a compatible Intel GPU with VAAPI support and an available
/dev/dri/renderD128 device:

```bash
docker compose \
  -f compose.yaml \
  -f compose.vaapi.yaml \
  up -d
```

Without the override, H.264 transcoding uses software encoding.

## Home Assistant

Home Assistant integration is documented separately:

[Home Assistant installation and configuration](home-assistant/README.md)

The repository includes:

- WebRTC camera dashboard
- PTZ controls
- Infrared controls
- Camera availability monitoring
- Heartbeat monitoring
- Session uptime
- Video and audio packet counters
- Optional smart plug power recovery

## Recovery and health monitoring

The bridge automatically attempts to reconnect after
a camera communication failure.

A video watchdog detects stalled video streams.

The authenticated HTTP API remains available during
camera reconnect attempts.

| Endpoint | Purpose |
|----------|---------|
| GET /health | Readiness check (HTTP 200 or 503) |
| GET /status | Camera and bridge status (HTTP 200) |
| GET /live | HTTP API liveness |
| POST /ptz | Pan and tilt controls |
| POST /ir | Infrared controls |

All endpoints require Bearer authentication.

Set VICTURE_REQUIRE_AUDIO=false when audio packets should
not be required for a healthy status. This setting does
not disable audio streaming.

The video watchdog reconnects when video packets stop
arriving for more than 20 seconds, even if audio continues.

Health monitoring does not independently verify end-to-end
video playback in a client.

An optional Home Assistant automation can power-cycle
an unresponsive camera using a smart plug.

## Network ports

| Port | Protocol | Purpose |
|------|----------|---------|
| 1984 | TCP | go2rtc HTTP API and web interface |
| 8554 | TCP | RTSP |
| 8555 | TCP/UDP | WebRTC |
| 8765 | TCP | Camera control API |

The bridge uses host networking for local camera communication.

Restrict access to authorized local clients.

## Project structure

    bridge/              Camera bridge and Docker image
    config/              go2rtc configuration
    home-assistant/      Home Assistant integration examples
    tests/               Unit tests
    tools/               Camera setup and extraction utilities
    compose.yaml         Default Docker deployment
    compose.vaapi.yaml   Optional VAAPI configuration

## Known limitations

- Only the Victure PC530 with firmware 1.2.2 has been verified.
- Initial camera pairing is not implemented.
- Complete cloud-independent initial provisioning is not supported.
- Offline cold boot requires the optional Standalone deployment.
- Motion detection is not implemented.
- Two-way audio is not implemented.
- Recovery after camera restart may take several minutes.
- Automatic power recovery is experimental.
- Long-term stability and independent installations remain unverified.

## Security

This project is intended for authorized use on trusted local networks.

- Never expose the camera control API or go2rtc directly to the Internet.
- Use a VPN for remote access.
- Keep camera credentials, API tokens and passwords private.
- Do not share unredacted packet captures or diagnostic logs.
- Do not commit private configuration or vendor binaries.
- HTTP and RTSP endpoints do not provide TLS by default.

See [SECURITY.md](SECURITY.md) for additional information.

## Contributing

Contributions, compatibility reports and bug reports are welcome.

When reporting an issue, include the camera model, firmware version
and sanitized diagnostic information.

Do not include credentials, device secrets or private media.

## License

MIT. See [LICENSE](LICENSE).

Third-party components retain their respective licenses.

No vendor application, SDK library, private credentials
or packet captures are distributed with this project.

## Standalone mode (v0.2.0)

An optional local bootstrap emulator replaces the
original remote Global API and Getsrv services.

This enables previously provisioned cameras to operate
with their WAN access blocked.

- [Standalone installation](docs/standalone.md)
- [Local DNS configuration](docs/dns-configuration.md)
- [Router and firewall configuration](docs/router-configuration.md)

The standard deployment remains available without
the bootstrap container.

## Development and testing

Python 3.11 is required for local development and testing.
The current Twofish dependency is not compatible with
Python 3.12 or newer because it uses the removed imp module.

Create a virtual environment and install the test dependencies:

```bash
python3.11 -m venv .venv-tests
source .venv-tests/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

The test suite does not require a physical camera,
vendor SDK, private credentials or an RPC suffix file.

Tests cover configuration, logging, payload generation,
protobuf serialization, Twofish RPC encryption and
fragmented protocol frames.

GitHub Actions runs the test suite on pushes and pull requests.

## Automatic camera recovery

An optional systemd watchdog provides additional recovery
for prolonged camera outages, including bridge restarts
and Home Assistant-controlled power cycling.

See [Recovery watchdog documentation](recovery/README.md).
