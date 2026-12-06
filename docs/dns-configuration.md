# Local DNS configuration

Standalone mode requires a local DNS resolver capable
of overriding the original bootstrap hostnames.

Pi-hole is not mandatory.

Compatible alternatives may include:

- AdGuard Home
- dnsmasq
- Unbound
- Router-integrated DNS servers
- Other DNS resolvers supporting local overrides

## Required DNS overrides

For the tested European camera deployment:

| Hostname | Destination |
|----------|-------------|
| global.govicture.com | BOOTSTRAP_IP |
| eup2p01.govicture.com | BOOTSTRAP_IP |

Replace BOOTSTRAP_IP with the LAN address of
the bootstrap container.

Other camera regions or firmware versions may use
different hostnames.

## Optional domain blocking

The following cloud service domains can be blocked
for the camera:

- eu.govicture.com
- mqtteu.govicture.com
- mediaeu.govicture.com
- p2p10-eu.govicture.com

Do not block the entire govicture.com domain,
as the bootstrap hostnames must remain resolvable.

## Multiple DNS resolvers

Apply equivalent overrides to every DNS resolver
available to the camera.

Avoid advertising unrestricted external DNS resolvers
through DHCP.

## Verification

Query your local DNS resolver:

    nslookup global.govicture.com DNS_SERVER_IP
    nslookup eup2p01.govicture.com DNS_SERVER_IP

Both hostnames should resolve to the local
bootstrap IP address.

## DNS-specific examples

- [Pi-hole](examples/pihole.md)

## Security

DNS overrides redirect bootstrap communication.
They do not guarantee Internet isolation.

See [Router and firewall configuration](router-configuration.md)
for WAN access restrictions.

## Contributions

Configuration examples for additional DNS servers
are welcome.
