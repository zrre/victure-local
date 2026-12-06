import json
import argparse

from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from victure_config import load_config, api_url

config = load_config()

parser = argparse.ArgumentParser()
sub = parser.add_subparsers(dest="action", required=True)

sub.add_parser("health")

ptz = sub.add_parser("ptz")
ptz.add_argument(
    "direction",
    choices=["up", "down", "left", "right", "stop"]
)
ptz.add_argument("--duration", type=float, default=0.35)

ir = sub.add_parser("ir")
ir.add_argument(
    "mode",
    choices=["day", "night", "auto"]
)

args = parser.parse_args()
data = vars(args)
action = data.pop("action")

request = Request(
    f"{api_url()}/{action}",
    data=None if action == "health"
    else json.dumps(data).encode(),
    headers={
        "Authorization": "Bearer " + config["api_token"],
        "Content-Type": "application/json"
    },
    method="GET" if action == "health" else "POST"
)

try:
    with urlopen(request, timeout=5) as response:
        print(json.dumps(json.load(response), indent=2))

except HTTPError as exc:
    print(f"HTTP {exc.code}")
    print(exc.read().decode())
    raise SystemExit(1)

except URLError as exc:
    print(f"Service unavailable: {exc.reason}")
    raise SystemExit(1)
