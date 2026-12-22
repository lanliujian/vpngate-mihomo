#!/usr/bin/env python3
"""Build a Mihomo subscription from the hourly VPNGate directory mirror."""
import base64
import hashlib
import ipaddress
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import yaml

INDEX_URL = "https://raw.githubusercontent.com/GeorgeXie2333/vpngate-list-mirror/main/latest.json"
RAW_BASE = "https://raw.githubusercontent.com/GeorgeXie2333/vpngate-list-mirror/{commit}/"
OUT = Path("dist/vpngate.yaml")

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "vpngate-mihomo-subscription/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def inline_block(config, tag):
    m = re.search(r"<" + re.escape(tag) + r">\s*(.*?)\s*</" + re.escape(tag) + r">", config, re.S | re.I)
    return m.group(1).strip() if m else None

def first_directive(config, name):
    m = re.search(r"(?im)^\s*" + re.escape(name) + r"\s+(.+?)\s*$", config)
    return m.group(1).split()[0] if m else None

def parse_ovpn(raw, node):
    try:
        cfg = base64.b64decode(raw, validate=True).decode("utf-8-sig")
    except Exception:
        return None

    remote = re.search(r"(?im)^\s*remote\s+(\S+)\s+(\d+)(?:\s+(\S+))?", cfg)
    if not remote:
        return None

    port = int(remote.group(2))
    proto = (remote.group(3) or first_directive(cfg, "proto") or "udp").lower()
    proto = "tcp" if proto.startswith("tcp") else "udp"
    ca = inline_block(cfg, "ca")
    if not ca or "BEGIN CERTIFICATE" not in ca:
        return None

    # VPN Gate's published OpenVPN profiles use the shared credentials vpn/vpn.
    item = {
        "name": f"VPNGate-{node.get('country_code') or 'XX'}-{node.get('ip')}",
        "type": "openvpn",
        "server": node.get("ip") or remote.group(1),
        "port": port,
        "proto": proto,
        "username": "vpn",
        "password": "vpn",
        "ca": ca,
    }

    cipher = first_directive(cfg, "cipher")
    if cipher:
        item["cipher"] = cipher.upper().replace("AES-128-CBC", "AES-128-CBC").replace("AES-256-CBC", "AES-256-CBC")
    auth = first_directive(cfg, "auth")
    if auth:
        item["auth"] = auth.upper()
    data_ciphers = re.search(r"(?im)^\s*data-ciphers\s+(.+?)\s*$", cfg)
    if data_ciphers:
        item["data-ciphers"] = [x.strip() for x in data_ciphers.group(1).split(":") if x.strip()]
    comp = first_directive(cfg, "comp-lzo")
    if comp:
        item["comp-lzo"] = comp.lower()
    tls_auth = inline_block(cfg, "tls-auth")
    tls_crypt = inline_block(cfg, "tls-crypt")
    if tls_auth and tls_crypt:
        return None
    if tls_auth:
        item["tls-auth"] = tls_auth
        kd = first_directive(cfg, "key-direction")
        if kd:
            item["key-direction"] = kd
    if tls_crypt:
        item["tls-crypt"] = tls_crypt

    # Retain upstream metrics as comments-free metadata in the node name only.
    return item

def main():
    country = os.getenv("COUNTRY", "ALL").upper()
    limit = int(os.getenv("MAX_NODES", "30"))
    min_speed = int(os.getenv("MIN_SPEED_BPS", "0"))

    index = json.loads(fetch(INDEX_URL))
    if index.get("schema_version") != 1:
        raise RuntimeError("Unsupported VPNGate mirror schema version")

    commit = index.get("data_commit", "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise RuntimeError("Invalid data_commit in mirror index")

    servers_url = RAW_BASE.format(commit=commit) + "data/servers.json"
    raw_json = fetch(servers_url)

    # Verify the exact published bytes against the mirror's manifest.
    desc = index.get("files", {}).get("data/servers.json", {})
    expected = desc.get("sha256")
    if expected and hashlib.sha256(raw_json).hexdigest() != expected:
        raise RuntimeError("servers.json SHA-256 mismatch")

    payload = json.loads(raw_json)
    if payload.get("schema_version") != 1:
        raise RuntimeError("Unsupported servers.json schema")

    servers = payload.get("servers", [])
    servers = [
        n for n in servers
        if (country == "ALL" or (n.get("country_code") or "").upper() == country)
        and (n.get("speed_bps") or 0) >= min_speed
    ]
    # Prefer low reported ping, then high reported throughput.
    servers.sort(key=lambda n: (
        n.get("ping_ms") if n.get("ping_ms") is not None else 10**12,
        -(n.get("speed_bps") or 0),
        n.get("ip") or ""
    ))

    proxies = []
    seen = set()
    for node in servers:
        p = parse_ovpn(node.get("openvpn_config_base64", ""), node)
        if not p:
            continue
        key = (p["server"], p["port"], p["proto"])
        if key in seen:
            continue
        seen.add(key)
        proxies.append(p)
        if len(proxies) >= limit:
            break

    if not proxies:
        raise RuntimeError("No compatible OpenVPN nodes found; refusing to publish an empty subscription")

    names = [p["name"] for p in proxies]
    config = {
        "mixed-port": 7890,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "warning",
        "ipv6": False,
        "dns": {
            "enable": True,
            "enhanced-mode": "fake-ip",
            "nameserver": ["1.1.1.1", "8.8.8.8"]
        },
        "proxies": proxies,
        "proxy-groups": [
            {
                "name": "VPNGate Auto",
                "type": "url-test",
                "proxies": names,
                "url": "https://www.gstatic.com/generate_204",
                "interval": 600,
                "tolerance": 150
            },
            {
                "name": "VPNGate Select",
                "type": "select",
                "proxies": ["VPNGate Auto"] + names
            }
        ],
        "rules": ["MATCH,VPNGate Auto"]
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        "# Generated from VPNGate public directory. Nodes are volunteer-operated; availability is not guaranteed.\n"
        + yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000),
        encoding="utf-8"
    )
    print(f"Generated {OUT}: {len(proxies)} OpenVPN nodes (country={country}, source commit={commit})")

if __name__ == "__main__":
    main()
