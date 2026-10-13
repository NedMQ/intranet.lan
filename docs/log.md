# Build log

Short entries: what was done, what broke, how it was fixed.

## 2026-10-11

- Initial design: topology, IP/VLAN plan, cabling plan.
- Hardware: 2x Cisco 1921, 2x Catalyst 3650-24, 3x HP EliteDesk 800 G4 Mini (i5-8500T, 16GB, 256GB NVMe)

## 2026-10-12

- GitHub repo configured.
- SW1: bootstrapped, SSHv2 working.
- IOS-XE 16.12 only offers SHA-1 key exchange (diffie-hellman-group14-sha1), which modern OpenSSH disables.
  Fixed on the laptop by re-enabling group14-sha1 and ssh-rsa for lab IPs only (see tools/ssh_config).
  
## 2026-10-13

- SW1: came up with an empty running config after reboot. Config register was 0x142 (ignore startup-config),
  likely left over from a previous owner's password recovery.
- Restored with `copy startup-config running-config` and set `config-register 0x102`, but it came back
  as 0x142 after the next reload.
- Root cause: ROMMON variable SWITCH_IGNORE_STARTUP_CFG was set to 1, which overrides the config
  register on the 3650. Booted to ROMMON (`boot manual` + reload), set SWITCH_IGNORE_STARTUP_CFG=0,
  booted the image manually, then `no boot manual` and saved. SW1 now boots with its config.
- SSH keys were lost as a result of the config being ignored at boot. Regenerated with
  `crypto key generate rsa modulus 2048`, saved, and removed the old host key on the laptop
  with `ssh-keygen -R 10.10.10.2`.
- R1: bootstrapped (loopback, P2P to SW1, static routes, SSHv2 with aes-ctr ciphers only).
- Laptop: added a persistent route for the lab via NetworkManager (`10.0.0.0/8 via 10.10.10.2`,
  `never-default` so internet stays on WiFi).
- Laptop couldn't reach R1's loopback although SW1 itself could. `ip routing` was off on SW1 as a
  result of the config being ignored at boot, so SW1 wasn't forwarding traffic between VLAN 10 and
  the P2P link. Enabled and saved. Laptop now reaches R1.
- R1: SSH from the laptop working via loopback (10.255.255.1). IOS 15.7 offers the same SHA-1 key
  exchange as the switch, so it's covered by the same legacy algorithm settings in tools/ssh_config.
- Lessons:
  - Check `show version | include register` on every device during bootstrap
    (normal: 0x2102 on IOS, 0x102 on IOS-XE). On the 3650, also check SWITCH_IGNORE_STARTUP_CFG in ROMMON.
  - A ping *from* a device tests its own routes; a ping *through* it tests forwarding.
