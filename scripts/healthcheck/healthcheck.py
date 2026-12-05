from netmiko import ConnectHandler
import os

dev = {
    "device_type": "cisco_ios",
    "host": "10.255.255.11",
    "username": os.environ["NET_USER"],
    "password": os.environ["NET_PASS"],
}
expected_hsrp = {
    "state": "Active",
}
with ConnectHandler(**dev) as conn:
    groups = conn.send_command("show standby brief", use_textfsm=True)

for hsrp in groups:
    if hsrp["state"] == expected_hsrp["state"]:
        print(hsrp["interface"], "HSRP = OK!")
    else:
        print(hsrp["interface"], "HSRP is", hsrp["state"])
