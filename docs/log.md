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
