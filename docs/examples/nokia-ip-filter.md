# Nokia router WAN filtering

The reference deployment uses a Nokia G-2425G-B router.

Menu names and available options may differ between
ISP-specific firmware versions.

## Reserve the camera IP

Configure a static DHCP lease for the camera.

The outbound firewall rule must always match
the camera's current IP address.

## Create an IP filter

Open the router administration interface.

Navigate to:

    Security > IP Filter

Configure an upstream drop rule:

| Setting | Value |
|---------|-------|
| Enable IP Filter | Enabled |
| Mode | Drop for upstream |
| Internal Client | Custom settings |
| Local IP Address | CAMERA_IP |
| Source Subnet Mask | 255.255.255.255 |
| Remote IP Address | 0.0.0.0 |
| Destination Subnet Mask | 0.0.0.0 |
| Protocol | ALL |

Replace CAMERA_IP with the reserved camera address.

The intended rule blocks all outbound IPv4 Internet
traffic from the camera, while preserving access
to services on its local network.

Apply and save the rule.

## IPv6

If IPv6 is enabled, configure equivalent IPv6 outbound
filtering or otherwise prevent camera IPv6 WAN access.

## Expected connectivity

Allowed:

- Camera to local DNS servers
- Camera to local bootstrap TCP 443 and 9000
- Camera to local bridge
- Required local network communication

Blocked:

- Camera to public Internet destinations

## Other routers

Use an equivalent firewall policy that denies
camera-originated WAN traffic while preserving
required local communication.

Configure explicit local-network exceptions if the
firewall does not distinguish LAN and WAN traffic.
