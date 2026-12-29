import ifaddr

VIRTUAL = ("virtual", "vethernet", "vmware", "vbox", "wsl", "hyper-v", "vpn", "tap-", "docker", "tailscale")


def local_addresses():
    """LAN IPv4 addresses, most likely hotspot / Wi-Fi address first."""
    found = []
    for adapter in ifaddr.get_adapters():
        for ip in adapter.ips:
            if not ip.is_IPv4 or ip.ip.startswith(("127.", "169.254.")):
                continue
            label = f"{adapter.nice_name} {ip.nice_name}".lower()
            # 172.20.10.x is an iPhone hotspot; 192.168.x.x is Android hotspot or a router
            rank = 0 if ip.ip.startswith(("192.168.", "172.20.10.")) else 1
            if any(word in label for word in VIRTUAL):
                rank += 5
            found.append((rank, ip.ip))
    return [ip for _, ip in sorted(found)] or ["127.0.0.1"]
