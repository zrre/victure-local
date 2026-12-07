# Standalone deployment

Standalone mode replaces the remote camera bootstrap
services with a local emulator.

An already provisioned camera can operate without
direct Internet access.

## Requirements

- Linux Docker host
- Docker Compose 2.17 or newer
- An already provisioned Victure camera
- Completed basic Victure Local setup
- Local DNS server, such as Pi-hole
- Router or firewall capable of blocking camera WAN access
- Dedicated LAN IP address for the bootstrap container
- Python 3, Twofish, tshark and OpenSSL for setup

## Architecture

The bootstrap container provides:

- Local HTTPS Global API on TCP port 443
- Local Getsrv RPC service on TCP port 9000
- Camera identity validation
- Dynamic RPC response encoding
- No upstream bootstrap connection

Streaming and camera controls continue to use
the existing Victure Local bridge.

## 1. Capture bootstrap communication

Before redirecting DNS or blocking WAN access,
capture a complete camera boot exchange.

Run the capture on a network device that can observe
traffic between your camera and the Internet.

Example:

    tcpdump -i INTERFACE -s 0 \
      -w camera-p2p-boot.pcap \
      'host CAMERA_IP and tcp port 9000'

Restart your camera and allow it to complete its
original bootstrap process.

Stop the capture and store it in the private directory.

Only capture traffic from your own authorized devices.

## 2. Prepare private configuration

Complete the credential and RPC suffix extraction
described in the main README first.

Install the setup dependency:

    pip install twofish==0.3.0

Generate the bootstrap configuration:

    python3 tools/setup_bootstrap.py \
      --pcap private/camera-p2p-boot.pcap \
      --camera-ip 192.168.1.100 \
      --bootstrap-ip 192.168.1.201

Generated files:

    private/bootstrap/getsrv-template.json
    private/bootstrap/cert.pem
    private/bootstrap/key.pem

These files must remain private.

## 3. Configure networking

Configure the optional bootstrap variables in .env:

    BOOTSTRAP_INTERFACE=eth0
    BOOTSTRAP_IP=192.168.1.201
    BOOTSTRAP_SUBNET=192.168.1.0/24
    BOOTSTRAP_GATEWAY=192.168.1.1
    BOOTSTRAP_IP_RANGE=192.168.1.200/29

Adjust these values for your network.

Reserve the bootstrap IP range outside the DHCP pool.

The camera must have a stable IP address.

Docker macvlan requires a compatible physical network
interface. The Docker host cannot normally access its
own macvlan containers directly.

## 4. Start the deployment

    docker compose \
      -f compose.yaml \
      -f compose.bootstrap.yaml \
      up -d --build

With optional Intel VAAPI:

    docker compose \
      -f compose.yaml \
      -f compose.bootstrap.yaml \
      -f compose.vaapi.yaml \
      up -d --build

View bootstrap logs:

    docker compose \
      -f compose.yaml \
      -f compose.bootstrap.yaml \
      logs -f bootstrap

## 5. Configure DNS

See [Local DNS configuration](dns-configuration.md).

## 6. Block camera Internet access

See [Router and firewall configuration](router-configuration.md).

Other router models can use equivalent outbound
firewall rules.

DNS blocking alone does not guarantee WAN isolation.

## 7. Restart the camera

The camera should contact the local Global API
and Getsrv service instead of the original cloud.

Expected bootstrap log messages include:

    [OK] Getsrv template loaded
    [OK] No upstream connection required
    [LISTEN] 0.0.0.0:443
    [LISTEN] 0.0.0.0:9000
    [RESPONSE] Getsrv ... upstream=none

The existing bridge should establish its local
P2P and ENet session.

Home Assistant configuration remains unchanged.

## Compatibility and limitations

Offline camera operation and cold boot were demonstrated
with a Victure PC530 running firmware 1.2.2 in the original
standalone deployment.

The SDK-free bootstrap deployment has been validated
on the reference PC530 camera with WAN access blocked.

Automatic session recovery has been observed during
extended operation without external power cycling.

The automated PCAP template extraction utility remains
experimental and has not yet been validated against
a real capture.

Initial camera pairing without the original application
is outside the scope of this release.

Other models, firmware versions and regional bootstrap
endpoints may require additional investigation.
