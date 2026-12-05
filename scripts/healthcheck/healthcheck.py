from netmiko import ConnectHandler
import os
import ipaddress

name = "sw1"
dev = {
    "device_type": "cisco_ios",
    "host": "10.255.255.11",
    "username": os.environ["NET_USER"],
    "password": os.environ["NET_PASS"],
}
expected_hsrp = {
    "sw1": "Active",
    "sw2": "Standby",
}
expected_ospf = {
    "sw1": ["10.255.255.1", "10.255.255.12"],
}
def check_hsrp(name, groups):
    results = []
    if isinstance(groups, str):
        results.append(("FAIL", f"{name} HSRP: could not parse output"))
        return results
    expected = expected_hsrp[name]
    for hsrp in groups:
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

with ConnectHandler(**dev) as conn:
    groups = conn.send_command("show standby brief", use_textfsm=True)
    neighbors = conn.send_command("show ip ospf neighbor", use_textfsm=True)

results = check_hsrp(name, groups) + check_ospf(name, neighbors)
for status, message in results:
    print(status, message)
