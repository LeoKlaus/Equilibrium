import os
import re
import socket
from collections.abc import Iterable

import ifaddr

ALLOWED_HOSTS_ENV = "CORS_ALLOWED_HOSTS"
_LOOPBACK = ("localhost", "127.0.0.1", "[::1]")


def configured_hosts() -> set[str]:
    return {host.strip().lower() for host in os.environ.get(ALLOWED_HOSTS_ENV, "").split(",") if host.strip()}


def own_hosts() -> set[str]:
    """The names and IPv4 addresses this machine can be reached at, as of now."""
    hostname = socket.gethostname().lower()
    short_name = hostname.split(".")[0]
    addresses = {ip.ip for adapter in ifaddr.get_adapters() for ip in adapter.ips if isinstance(ip.ip, str)}
    return {*_LOOPBACK, hostname, short_name, f"{short_name}.local", *addresses}


def allowed_origin_regex(hosts: Iterable[str]) -> str:
    """Matches http(s) origins on any of `hosts`, on any port."""
    return rf"(?i)https?://({'|'.join(re.escape(host) for host in sorted(hosts))})(:\d+)?"
