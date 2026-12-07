#include <stdio.h>
#include <enet/enet.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { ENetHost *host; ENetPeer *peer; int connected; } Local;

void vl_close(void *ptr) {
    Local *s = ptr;
    if (!s) return;
    if (s->connected) {
        ENetEvent event;
        enet_peer_disconnect_later(s->peer, 0);
        enet_host_flush(s->host);
        enet_uint32 start = enet_time_get();
        while (enet_time_get() - start < 500) {
            int rc = enet_host_service(s->host, &event, 20);
            if (rc < 0) break;
            if (rc > 0) {
                if (event.type == ENET_EVENT_TYPE_RECEIVE)
                    enet_packet_destroy(event.packet);
                if (event.type == ENET_EVENT_TYPE_DISCONNECT) break;
            }
        }
    }
    enet_host_destroy(s->host);
    free(s);
    enet_deinitialize();
}

void *vl_open(const char *local_ip, uint16_t local_port,
              const char *remote_ip, uint16_t remote_port, uint32_t timeout) {
    if (enet_initialize() != 0) return NULL;
    ENetAddress local = {0}, remote = {0};
    if (enet_address_set_host_ip(&local, local_ip) != 0 ||
        enet_address_set_host_ip(&remote, remote_ip) != 0) {
        enet_deinitialize(); return NULL;
    }
    local.port = local_port; remote.port = remote_port;
    Local *s = calloc(1, sizeof(*s));
    if (!s) { enet_deinitialize(); return NULL; }
    s->host = enet_host_create(&local, 2, 2, 0, 0);
    if (!s->host) { free(s); enet_deinitialize(); return NULL; }
    s->peer = enet_host_connect(s->host, &remote, 2, 0);
    if (!s->peer) { vl_close(s); return NULL; }
    ENetEvent event;
    enet_uint32 start = enet_time_get();
    while (enet_time_get() - start < timeout) {
        int rc = enet_host_service(s->host, &event, 50);
        if (rc < 0) break;
        if (!rc) continue;
        if (event.type == ENET_EVENT_TYPE_CONNECT && event.peer == s->peer) {
            
            enet_peer_timeout(s->peer, 32, 15000, 30000);

            const char *debug = getenv("VICTURE_ENET_DEBUG");
            if (debug && strcmp(debug, "true") == 0) {
                fprintf(stderr,
                    "ENet timeout: limit=%u min=%u max=%u\n",
                    s->peer->timeoutLimit,
                    s->peer->timeoutMinimum,
                    s->peer->timeoutMaximum);
            }

            s->connected = 1;
            return s;

        }
        if (event.type == ENET_EVENT_TYPE_RECEIVE) enet_packet_destroy(event.packet);
        if (event.type == ENET_EVENT_TYPE_DISCONNECT && event.peer == s->peer) break;
    }
    vl_close(s); return NULL;
}

int vl_send(void *ptr, const void *data, size_t n) {
    Local *s = ptr;
    if (!s || !s->connected) return -1;
    ENetPacket *packet = enet_packet_create(data, n, ENET_PACKET_FLAG_RELIABLE);
    if (!packet) return -1;
    if (enet_peer_send(s->peer, 1, packet) != 0) {
        enet_packet_destroy(packet); return -1;
    }
    enet_host_flush(s->host);
    return 0;
}

/* positive: bytes, 0: timeout, -1: connection error, -2: oversize */
int vl_recv(void *ptr, void *buffer, size_t capacity, uint32_t timeout) {
    Local *s = ptr;
    if (!s || !s->connected) return -4;
    ENetEvent event;
    enet_uint32 start = enet_time_get();
    for (;;) {
        enet_uint32 elapsed = enet_time_get() - start;
        enet_uint32 remaining = elapsed >= timeout ? 0 : timeout - elapsed;
        int rc = enet_host_service(s->host, &event, remaining);
        if (rc < 0) return -3;
        if (!rc) return 0;
        if (event.type == ENET_EVENT_TYPE_DISCONNECT && event.peer == s->peer) {
            s->connected = 0; return -1;
        }
        if (event.type == ENET_EVENT_TYPE_RECEIVE) {
            size_t n = event.packet->dataLength;
            if (event.peer != s->peer || event.channelID != 1 || !n) {
                enet_packet_destroy(event.packet);
            } else if (n > capacity) {
                enet_packet_destroy(event.packet); return -2;
            } else {
                memcpy(buffer, event.packet->data, n);
                enet_packet_destroy(event.packet); return (int)n;
            }
        }
        if (enet_time_get() - start >= timeout) return 0;
    }
}
