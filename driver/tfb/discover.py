"""Find a Switch running sys-botbase on the home network, so nobody has to type its address."""

from __future__ import annotations

import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor


def local_networks() -> list[ipaddress.IPv4Network]:
    """This computer's home network(s), at most a /24 each: the ones with a broadcast address (Wi-Fi and
    Ethernet, not VPN tunnels). Falls back to the address the default route uses, and on Windows to every address the PC
    has: with a VPN on, the route goes through that and the home network isn't on it."""
    import os
    import re
    import subprocess

    nets: list[ipaddress.IPv4Network] = []

    def add(ip: str, prefix: int) -> None:
        addr = ipaddress.ip_address(ip)
        if addr.is_private and not addr.is_loopback and not addr.is_link_local:
            net = ipaddress.ip_network(f"{ip}/{max(prefix, 24)}", strict=False)
            if net not in nets:
                nets.append(net)

    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
        for ip, mask in re.findall(r"inet (\d+\.\d+\.\d+\.\d+) netmask 0x([0-9a-f]{8}) broadcast", out):
            add(ip, bin(int(mask, 16)).count("1"))
    except (OSError, subprocess.SubprocessError):
        pass
    if not nets:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.168.0.1", 9))  # sends nothing; only picks a route
                add(s.getsockname()[0], 24)
        except OSError:
            pass
        if os.name == "nt":
            try:
                for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
                    add(ip, 24)
            except OSError:
                pass
    return nets


# macOS answers "No route to host" at once for every address on the home network while it hasn't allowed the app
# on the local network (its first-run prompt not yet answered, or Don't Allow). Allowed, an empty address times out
# instead. Seen with a freshly built app on 2 December: the Switch answered the terminal in 13 ms and the app got
# [Errno 65] for it.
# With Face Builder's switch already on, the app was still refused until the switch went off and on (4 December).
LOCAL_NETWORK = ("macOS is stopping Face Builder from reaching devices on your network. If it asked whether Face "
                 "Builder may find devices on your local network, click Allow. Otherwise open System Settings › "
                 "Privacy & Security › Local Network, turn Face Builder on, then click Check again. If it's on "
                 "already, turn it off and on again: macOS can show it on while still refusing it.")


def blocked(exc: BaseException | None) -> bool:
    """True when this error is macOS keeping the app off the local network (see LOCAL_NETWORK)."""
    import errno
    import sys

    while exc is not None:
        if sys.platform == "darwin" and (getattr(exc, "errno", None) == errno.EHOSTUNREACH or "[Errno 65]" in str(exc)):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def answers(host: str, port: int = 6000, timeout: float = 0.6, errors: list | None = None) -> str | None:
    """sys-botbase's version if `host` runs it, else None. Only asks its version: nothing is pressed. A connection
    that fails is added to `errors` when one is given."""
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(1.5)
            s.sendall(b"getVersion\r\n")
            reply = b""
            while not reply.endswith(b"\n") and len(reply) < 64:
                chunk = s.recv(64)
                if not chunk:
                    break
                reply += chunk
    except OSError as exc:
        if errors is not None:
            errors.append(exc)
        return None
    text = reply.decode(errors="replace").strip()
    return text if text and len(text) < 20 and any(c.isdigit() for c in text) else None


def find(port: int = 6000, networks: list | None = None, skip: set[str] | None = None, errors: list | None = None) -> list[dict]:
    """Every address on the home network that answers like sys-botbase: [{"host", "version"}]. Failed connections
    go into `errors` when one is given."""
    hosts = [str(h) for net in (networks if networks is not None else local_networks()) for h in net.hosts()]
    hosts = [h for h in hosts if h not in (skip or set())]
    with ThreadPoolExecutor(max_workers=64) as pool:
        found = list(pool.map(lambda h: (h, answers(h, port, errors=errors)), hosts))
    return [{"host": h, "version": v} for h, v in found if v]


def network_blocked(errors: list, tried: int) -> bool:
    """Most of a search's connections failed as macOS does when it keeps the app off the local network."""
    return tried > 0 and sum(blocked(e) for e in errors) >= 0.9 * tried
