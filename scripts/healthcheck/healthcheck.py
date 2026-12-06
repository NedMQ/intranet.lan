from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException
from pathlib import Path
import os
import ipaddress
import yaml
import sys

expected_hsrp = {
    "sw1": "Active",
    "sw2": "Standby",
}
expected_ospf = {
    "sw1": ["10.255.255.1", "10.255.255.12"],
    "sw2": ["10.255.255.2", "10.255.255.11"],
    "r1": ["10.255.255.11"],
    "r2": ["10.255.255.12"],
}
expected_lacp = {
    "sw1": {"Po1": 2},
    "sw2": {"Po1": 2},
}
def load_devices():
    inventory = Path(__file__).resolve().parents[2] / "ansible" / "inventory.yml"
    with open(inventory) as f:
        data = yaml.safe_load(f)
    groups = data["all"]["children"]["network"]["children"]
    devices = {}
    for group in groups.values():
        for host, hostvars in group["hosts"].items():
            devices[host] = hostvars["ansible_host"]
    return devices

def check_hsrp(name, standby):
    results = []
    if isinstance(standby, str):
        results.append(("FAIL", f"{name} HSRP: could not parse output"))
        return results
    if not standby:
        results.append(("FAIL", f"{name} HSRP: no groups found"))
        return results
    expected = expected_hsrp[name]
    for hsrp in standby:
        if hsrp["active"] == "local":
            peer = hsrp["standby"]
        else:
            peer = hsrp["active"]
        if hsrp["state"] == expected:
            results.append(("OK", f"{name} {hsrp['interface']}: {hsrp['state']}"))
        else:
            results.append(("FAIL", f"{name} {hsrp['interface']}: {hsrp['state']}, expected {expected}"))
        try:
            ipaddress.ip_address(peer)
            results.append(("OK", f"{name} {hsrp['interface']}: peer is {peer}"))
        except ValueError:
            results.append(("FAIL", f"{name} {hsrp['interface']}: BAD PEER! Return was {peer}"))
    return results

def check_ospf(name, neighbors):
    results = []
    if isinstance(neighbors, str):
        results.append(("FAIL", f"{name} OSPF: could not parse output"))
        return results
    found = {}
    expected = expected_ospf[name]
    for ospf in neighbors:
        found[ospf["neighbor_id"]] = ospf["state"]
    for neighbor_id in expected:
        if neighbor_id not in found:
            results.append(("FAIL", f"{name} missing peer {neighbor_id}"))
        elif not found[neighbor_id].startswith("FULL"):
            results.append(("FAIL", f"{name} OSPF neighbor {neighbor_id} in state {found[neighbor_id]}"))
        else:
            results.append(("OK", f"{name} OSPF neighbor {neighbor_id}: FULL"))
    return results

def check_lacp(name, portchannel):
    results = []
    if isinstance(portchannel, str):
        results.append(("FAIL", f"{name} LACP: could not parse output"))
        return results
    found = {}
    expected = expected_lacp[name]
    for lacp in portchannel:
        found[lacp["bundle_name"]] = lacp
    for po, count in expected.items():
        if po not in  found:
            results.append(("FAIL", f"{name} missing port-channel {po}"))
            continue
        before = len(results)
        if "U" not in found[po]["bundle_status"]:
            results.append(("FAIL", f"{name} {po} is not in the up state. Current state {found[po]['bundle_status']}"))
        if len(found[po]["member_interface"]) != count:
            results.append(("FAIL", f"{name} {po} wrong member count {len(found[po]['member_interface'])}/{count}"))
        for port, flag in zip(found[po]["member_interface"], found[po]["member_interface_status"]):
            if flag != "P":
                results.append(("FAIL", f"{name} {po} interface {port} is {flag}"))
        if len(results) == before:
            results.append(("OK", f"{name} {po} is {found[po]['bundle_status']}"))
    return results

all_results = []
user = os.environ.get("NET_USER")
password = os.environ.get("NET_PASS")
if not user or not password:
    print("Set NET_USER and NET_PASS first (export them)")
    sys.exit(2)
for name, host in load_devices().items():
    dev = {
        "device_type": "cisco_ios",
        "host": host,
        "username": user,
        "password": password,
    }
    try:
        with ConnectHandler(**dev) as conn:
            if name in expected_hsrp:
                standby = conn.send_command("show standby brief", use_textfsm=True)
                all_results += check_hsrp(name, standby)
            if name in expected_ospf:
                neighbors = conn.send_command("show ip ospf neighbor", use_textfsm=True)
                all_results += check_ospf(name, neighbors)
            if name in expected_lacp:
                portchannel = conn.send_command("show etherchannel summary", use_textfsm=True)
                all_results += check_lacp(name, portchannel)
    except(NetmikoTimeoutException, NetmikoAuthenticationException) as e:
        all_results.append(("FAIL", f"{name}: connection failed ({type(e).__name__})"))

failed = 0
for status, message in all_results:
    print(status, message)
    if status == "FAIL":
        failed += 1

print(len(all_results), "checks", len(all_results)-failed, "OK", failed, "FAILED")

if failed > 0:
    sys.exit(1)
