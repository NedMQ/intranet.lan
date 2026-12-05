from netmiko import ConnectHandler
import os

dev = {
    "device_type": "cisco_ios",
    "host": "10.255.255.2",
    "username": os.environ["NET_USER"],
    "password": os.environ["NET_PASS"],
}
with ConnectHandler(**dev) as conn:
    print(conn.send_command("show version"))
