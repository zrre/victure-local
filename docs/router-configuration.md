# Router and firewall configuration

Victure Local Standalone does not require a specific
router manufacturer or firmware.

Any router or firewall capable of blocking outbound
Internet traffic from the camera can be used.

## Requirements

- A reserved or static IP address for the camera.
- A dedicated LAN IP address for the bootstrap container.
- A firewall capable of filtering camera WAN traffic.
- Local DNS resolution for bootstrap hostnames.

## Firewall policy

Configure the equivalent of the following rules:

| Source | Destination | Protocol | Action |
|--------|-------------|----------|--------|
| Camera | Local DNS server | TCP/UDP 53 | Allow |
| Camera | Bootstrap server | TCP 443 | Allow |
| Camera | Bootstrap server | TCP 9000 | Allow |
| Camera | Local bridge | Required LAN traffic | Allow |
| Camera | Internet (WAN) | ALL | Deny |

Preserve required local network communication,
including LAN discovery, DHCP and P2P/ENet traffic.

If the firewall uses ordered rules, place the required
local allow rules before the general deny rule.

On a flat LAN, local traffic may not traverse the router.

Do not block communication between the camera,
bootstrap server and local bridge.

## IPv6

An IPv4 firewall rule does not block IPv6 traffic.

Apply equivalent IPv6 restrictions or otherwise
prevent the camera from accessing the Internet over IPv6.

## DNS filtering

DNS blocking alone is not sufficient to guarantee
Internet isolation.

The router must block direct WAN connections,
including connections to hardcoded public IP addresses.

## Port forwarding

No inbound Internet port forwarding is required.

Do not expose the bootstrap, camera control API,
RTSP or go2rtc services directly to the Internet.

## Router-specific examples

- [Nokia G-2425G-B](examples/nokia-ip-filter.md)

## Contributions

Router-specific configuration guides are welcome.

Please include the router model, firmware version,
required firewall rules and sanitized screenshots.

Do not include public IP addresses, credentials
or other private information.
