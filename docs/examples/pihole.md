# Pi-hole configuration

The following configuration was used for the European
Victure PC530 deployment.

## Local DNS records

Navigate to Local DNS Records and create:

| Domain | Address |
|--------|---------|
| global.govicture.com | BOOTSTRAP_IP |
| eup2p01.govicture.com | BOOTSTRAP_IP |

Replace BOOTSTRAP_IP with the local bootstrap
container address.

Local DNS records may affect all clients using
the same DNS server.

## Camera group

Create a dedicated group:

    Victure-Offline

Add your camera as a client using its reserved IP address
and assign it to this group.

## Domain blocking

Add the following exact deny entries to the camera group:

    eu.govicture.com
    mqtteu.govicture.com
    mediaeu.govicture.com
    p2p10-eu.govicture.com

Do not block the entire govicture.com domain, because
the local bootstrap hostnames must remain resolvable.

## Multiple DNS servers

Apply equivalent configuration on every DNS server
advertised to the camera through DHCP.

The camera should not receive an unrestricted public
DNS server as a secondary resolver.

## Expected results

From a client using the configured DNS server:

    nslookup global.govicture.com PIHOLE_IP
    nslookup eup2p01.govicture.com PIHOLE_IP

Both hostnames should resolve to BOOTSTRAP_IP.

The denied domains should return the configured
Pi-hole blocking response for the camera client.

## Important

DNS configuration redirects bootstrap traffic.
It does not replace router-level WAN filtering.

IPv4 and IPv6 Internet access must be considered
when isolating the camera.

## Allowlist bootstrap hostnames

If the camera belongs to a dedicated filtering group,
add the following domains as exact allow entries:

- global.govicture.com
- eup2p01.govicture.com

Assign these entries to the camera's group.

A conflicting deny rule or blocklist may cause the
camera to receive 0.0.0.0 even when a local DNS
record exists.

After changing DNS settings, reload the Pi-hole resolver.

For Docker deployments:

    docker exec pihole pihole reloaddns

Check the Pi-hole query log for the camera itself.
A successful DNS lookup from another client does not
guarantee that the camera receives the same response.
