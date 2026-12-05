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

def check_hsrp(name, groups):
    results = []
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

with ConnectHandler(**dev) as conn:
    groups = conn.send_command("show standby brief", use_textfsm=True)

results = check_hsrp(name, groups)
for status, message in results:
    print(status, message)
