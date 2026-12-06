import ssl
import os
import json
import time

from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs

HOST = "0.0.0.0"
PORT = 443
CAMERA_IP = os.environ["VICTURE_CAMERA_IP"]


class GlobalHandler(BaseHTTPRequestHandler):

    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass

    def reply(self, status, data):
        body = json.dumps(
            data, separators=(",", ":")
        ).encode()

        self.send_response(status)
        self.send_header(
            "Content-Type", "application/json; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def handle_api(self):
        url = urlsplit(self.path)

        print(f"\n[REQUEST] {self.command} {url.path}",
              flush=True)

        print(f"[QUERY KEYS] {list(parse_qs(url.query))}",
              flush=True)

        print(f"[HEADER NAMES] {list(self.headers.keys())}",
              flush=True)

        if (
            self.command == "GET"
            and url.path in ("/v2/global/time", "/v2/global/d-time")
        ):
            now = int(time.time())

            self.reply(200, {
                "code": 1000,
                "msg": "ok",
                "data": {"time": now}
            })

            print(f"[TIME] {now}", flush=True)
            return


        if (
            self.command == "GET"
            and url.path == "/v2/server/uid-baseurl"
        ):
            self.reply(200, {
                "code": 1000,
                "msg": "ok",
                "data": {
                    "web": "https://eu.govicture.com",
                    "p2p": "eup2p01.govicture.com",
                    "mq": "mqtteu.govicture.com",
                    "ms": "mediaeu.govicture.com",
                    "region": "en",
                    "s3": "https://storage.invalid",
                    "ss": "https://stream.invalid"
                }
            })

            print("[REGION] Local routing configuration sent",
                  flush=True)
            return

        print("[UNIMPLEMENTED]", flush=True)

        self.reply(501, {
            "msg": "Not implemented"
        })

    do_GET = handle_api
    do_POST = handle_api


class GlobalServer(HTTPServer):

    allow_reuse_address = True

    def verify_request(self, request, client_address):
        return client_address[0] == CAMERA_IP

    def get_request(self):
        conn, addr = super().get_request()

        conn.settimeout(5)

        try:
            if addr[0] != CAMERA_IP:
                raise OSError("Unexpected client")

            tls = context.wrap_socket(
                conn, server_side=True
            )

            print(f"[TLS] {addr[0]} {tls.version()}",
                  flush=True)

            return tls, addr

        except Exception:
            conn.close()
            raise


context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)

context.minimum_version = ssl.TLSVersion.TLSv1_2
context.maximum_version = ssl.TLSVersion.TLSv1_2

context.set_ciphers("ECDHE-RSA-AES128-GCM-SHA256")

context.load_cert_chain(
    "/app/private/cert.pem",
    "/app/private/key.pem"
)

with GlobalServer((HOST, PORT), GlobalHandler) as server:
    print(f"[LISTEN] {HOST}:{PORT}", flush=True)
    print("[MODE] Local diagnostics, no upstream", flush=True)

    server.serve_forever()
