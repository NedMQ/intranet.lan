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

## 2026-10-14

- SW2: SWITCH_IGNORE_STARTUP_CFG was also set to 1 in ROMMON (same as SW1, likely the same previous owner).
  Set to 0 before bootstrapping, so the config survives reloads.
- SW2: bootstrapped (VLAN 10/999, mgmt SVI 10.10.10.3, loopback 10.255.255.12, trunk to SW1 on Gi1/0/21,
  P2P to R2 on Gi1/0/24, static routes to the other loopbacks, SSHv2, `ip routing` enabled). SSH working.
- R2: bootstrapped, but SSH failed: it ran IOS 15.3(3)M6, which only offers CBC ciphers.
  Upgraded to 15.7(3)M to match R1: copied the image R1 → laptop → R2 over TFTP (tftpd-hpa on the laptop),
  verified MD5 on both ends, set boot order (15.7 first, 15.3 as fallback).
- R2 couldn't reach the TFTP server: pings from R2 source from its P2P address (10.255.0.5), and SW1 has no
  route back to that subnet. Fixed with `ip tftp source-interface Loopback0`.
- R2: locked out after upgrading 15.3(3)M6 → 15.7(3)M; both enable and user passwords rejected.
  Recovered via ROMMON (break only worked from Windows/PuTTY over the USB console, not Linux cdc_acm).
  Cause unconfirmed: suspected password hash incompatibility across the upgrade (old config overwritten
  before it could be checked).
- R2: SSH keys missing after password recovery (keys aren't restored by `copy startup-config running-config`).
  Regenerated with `crypto key generate rsa modulus 2048`, saved, and removed the old host key on the laptop
  with `ssh-keygen -R 10.255.255.2`.
- SW2: stopped at ROMMON after reload: MANUAL_BOOT had been left enabled from the earlier
  ROMMON fix. Booted manually, set `no boot manual`, saved.
- SW2's Vlan10 SVI was up/down: SW1's trunk port (Gi1/0/21) had been shut temporarily to stop log spam
  and the `no shutdown` was never saved, so it came back shut after SW1's reload. Re-enabled and saved.
- All four devices bootstrapped and reachable over SSH from the laptop.
- Lesson: before an IOS upgrade, check `show run | include secret` and test login after the reload
  while the console is still connected.

## 2026-10-15

- Ansible: installed with pipx on the laptop. Inventory with routers/switches groups, managed via loopback
  addresses. Shared connection settings in group_vars/all/vars.yml, device password in an encrypted
  ansible-vault file (group_vars/all/vault.yml).
- Ansible: connection failed with "no acceptable kex algorithm". paramiko 5.0.0 dropped the SHA-1 key exchange
  (diffie-hellman-group14-sha1) that the IOS/IOS-XE devices offer. Pinned paramiko to <4 inside the pipx
  Ansible environment (see ansible/requirements.txt). Connectivity to all four devices working.
- playbooks/backup.yml: saves the running config of all devices to ansible/backups/ (gitignored, configs
  contain password hashes), one file per host. Unchanged configs aren't rewritten (checksum compare), so the
  file timestamp shows the last config change, not the last run.
- playbooks/facts.yml: gathers minimal facts and prints a one-line summary per device (hostname, model,
  serial, version).
- ansible-core warned that top-level fact variables (ansible_net_*) are deprecated and removed in 2.24
  (INJECT_FACTS_AS_VARS). Switched to ansible_facts['net_*']. The cisco.ios module docs still show the old names.
- Lessons: module docs only show tasks, not the full play structure.

## 2026-10-16

- Ansible: playbooks/vlans.yml creates VLANs 10, 20, 30, 99 and 999 on both switches (ios_vlans, state: merged).
  Explored the module's data format first with an ad-hoc `state=gathered`. Checked the generated commands with
  `--check -v` before the real run. Re-run reports ok.
- playbooks/save.yml: copies running-config to startup only if they differ (save_when: modified). It reported
  changed on every run: on IOS-XE, running-config shows certificates in full, while startup-config only
  references the certificate files in NVRAM, so the two never match. Found with
  `show archive config differences nvram:startup-config system:running-config`. Fixed with diff_ignore_lines
  for the certificate, hex and quit lines.
- VLAN list moved to group_vars/switches/vlans.yml; the playbook now uses `config: "{{ vlans }}"`.
  Re-run reports ok, so the data moved over unchanged.
- Lessons:
  - Resource modules only change running-config. Saving is a separate, deliberate step after verifying.
  - `state: gathered` shows the exact data format a resource module expects.

## 2026-10-17

- Ansible: playbooks/ethchannel.yml configures Po1 (LACP) between the switches on Gi1/0/21-22. Trunk settings
  (native VLAN 999, allowed 10,20,30,99,999, nonegotiate) defined once with a YAML anchor in
  group_vars/switches/interfaces.yml and applied to both members and Po1 (ios_l2_interfaces). Channel membership
  via ios_lag_interfaces.
- Run with `serial: 1` and `order: reverse_inventory`, and split with `--limit sw2` then `--limit sw1`,
  so SW2 (reached through SW1) was changed and verified first.
- Built Po1 on the spare link (Gi1/0/22) first and verified it (SU)/(P), then moved Gi1/0/21 (the management
  link) into the bundle. Trunk VLANs were extended with `allowed vlan add`, so VLAN 10 never dropped.
- Failover test: continuous ping from the laptop to SW2's loopback while shutting Gi1/0/22 on SW1. 0 packets lost.
- Lessons:
  - Configure the far side first when the management path runs through the near side.
  - Build a new bundle on a spare link before moving the live one into it.
  - `serial` only stops on a failed task, not on a change that applies fine but breaks something. Use `--limit`
    to pause and verify by hand between devices.

## 2026-10-18

- Ansible: playbooks/gateways.yml configures the SVIs (ios_l3_interfaces) and HSRP (ios_hsrp_interfaces) on both
  switches. Per-switch data in host_vars/sw1.yml and host_vars/sw2.yml under the same variable names
  (svi_interfaces, hsrp_interfaces), so one playbook serves both switches.
- SVIs: Vlan20, Vlan30 and Vlan99 added (.2 on SW1, .3 on SW2); Vlan10 already existed and was left untouched.
- HSRP on VLANs 10, 20 and 30: group number = VLAN ID, virtual IP .1, preempt on both switches,
  SW1 priority 110 (active), SW2 priority 100 (standby). No HSRP on VLAN 99 (transit only, no hosts).
- Checked the data with `state: rendered` (the full command translation, without comparing against the device)
  before `--check -v` (only the commands that would actually change). Run SW2 first, then SW1.
- HSRP failover test: continuous ping from the laptop to the VIP 10.10.10.1, lowered SW1's Vlan10 priority to 90.
  SW2 took over as active, then SW1 preempted back after restoring 110. 0 packets lost.
- Lessons:
  - host_vars replace group_vars for the same variable, they don't merge. Per-host data goes entirely in host_vars.
  - Use the same variable name in every host's file, not the host's name in the variable.
  - `state: rendered` checks the data format; `--check` shows the real impact on the device.

## 2026-10-19

- Ansible: playbooks/ospf.yml configures OSPFv2 on all four devices (ios_ospfv2 for the process,
  ios_ospf_interfaces for the interfaces). Single area 0, process 10, router ID set explicitly to each
  device's loopback.
- `passive-interface default`, with exceptions only on the neighbor-facing links: Gi0/1 on R1/R2, Gi1/0/24 and
  Vlan99 on the switches. Network type point-to-point on those links (no DR/BDR election).
  Loopbacks and SVIs 10/20/30 are advertised but stay passive.
- Interfaces join OSPF per interface (`ip ospf 10 area 0`) instead of `network` statements.
- Found the modules' data format with `state: parsed` (IOS config text → module data).
- The process task reported changed on every run and only sent a bare `router ospf 10`: an area with no
  options never appears in the IOS config, so the `areas` entry for area 0 never matched. Removed it,
  since area membership comes from the interfaces. Re-run reports ok on all four devices.
- Verified: OSPF neighbors FULL, routes learned via OSPF. Static routes still in place (AD 1 beats OSPF's 110);
  removing them is the next step. Saved and backed up.
- Lessons:
  - `state: parsed` turns known IOS commands into the module's data structure.
  - In `ansible-doc`, `type` and `elements` are more reliable than the descriptions for working out
    whether something is a list.
  - Data that has no CLI equivalent on the device breaks idempotency.

## 2026-10-21

- Ansible: playbooks/remove_static_routes.yml removed the bootstrap static routes from all four devices
  (ios_static_routes, state: deleted). Routing now runs on OSPF only.
- Built each device's delete list from an ad-hoc `state=gathered` on that device.
- Checked with `--check -v` by counting the `no ip route` commands per device (R1 4, R2 4, SW1 3, SW2 3), then applied
  one device at a time: R2, SW2, R1, SW1 last, since all management traffic passes through SW1.
  After each one, `show ip route` showed the prefixes as O instead of S, and SSH stayed up.
- Prepared WAN, NAT and default-route data for R1/R2 (not applied yet, Gi0/0 not cabled to the home router):
  - Gi0/0 static 192.168.0.11 (R1) / .12 (R2), outside the home router's DHCP pool (.100 and up).
  - Default route fully specified (`0.0.0.0/0 GigabitEthernet0/0 192.168.0.1`), so it drops cleanly when Gi0/0 goes
    down instead of resolving recursively through another route.
  - NAT overload with a standard ACL NAT_INSIDE permitting 10.10.0.0/16 (all VLAN subnets).
    The ACL name is defined once in group_vars/routers/nat.yml and referenced from acl.yml.
  - OSPF `default-information originate` without `always`, metric 10 on R1 and 100 on R2 (E2), so R1 is the
    preferred exit and R2 only takes over when R1's default route disappears.
- Known limitation: both exits go to the same home router and ISP, and failover only reacts to Gi0/0 going down.
  IP SLA tracking would cover an upstream failure; planned for later.
- Lessons:
  - `state: deleted` without `config` deletes every static route on the device. Always pass the exact routes.
  - Each list item needs its own `- `. Duplicate keys in one item are silently overwritten (only the last one is kept).
  - The number of commands in `--check -v` is a quick sanity check against the data.
  - Values that equal an IOS default (e.g. metric 1, area 0 with no options) may not appear in the running config,
    so the module reports changed on every run. Use non-default values or leave them out.
  - Doc examples show syntax, not correct design: one `ios_acls` example uses a subnet mask as a wildcard.

## 2026-10-23

- Ansible: playbooks/edge.yml configures the internet edge on R1/R2: Gi0/0 description and `no shutdown`
  (ios_interfaces), Gi0/0 IP (ios_l3_interfaces), NAT ACL (ios_acls), `ip nat inside`/`outside` and the overload line
  (ios_config), default route (ios_static_routes). Shared data in group_vars/routers, the per-router IPs in host_vars.
- Run R2 first, then R1. Second run reports ok on every task, including the ios_config ones (the lines are written
  exactly as they appear in `show run`).
- ospf.yml re-run: `default-information originate` with metric 10 on R1 and 100 on R2. Switches unchanged (ok).
- Gi0/0 not cabled yet: the interface is down/down, so the fully specified default route isn't installed and nothing is
  originated into OSPF yet. Everything comes up on its own once the cable is in. Saved and backed up.
- Lessons:
  - Router interfaces are shut by default (unlike switch ports). The IP alone isn't enough; it needs `enabled: true`.
  - ios_config sends `lines` verbatim and isn't declarative. Quotes inside a line would go to the router as part of
    the command, and a line that differs from `show run` reports changed on every run.
  - The static default lives in edge.yml (how the router gets out); OSPF only decides whether it's advertised.
    Keeping it in ospf.yml would also break on the switches, where `default_route` isn't defined.

## 2026-10-24

- Home side: TP-Link LS1005G (unmanaged, gigabit) between the home router and Gi0/0 on R1/R2. Kept the lab physically
  separate from the home network's own ports.
- Security review: the lab sits behind the home router's NAT and isn't reachable from the internet (no port
  forwarding/DMZ). The real exposure is the home LAN (192.168.0.0/24). Decision: no direct permits from the home LAN;
  later a jump host VM in VLAN 10 (key-only SSH) becomes the only way in, with port forwarding/SOCKS for the
  Proxmox GUI (superseded on 2026-11-04: no jump host). The laptop on SW1 Gi1/0/20 stays the break-glass access.
- edge.yml: extended ACL WAN_IN inbound on Gi0/0 (deny any → 10.0.0.0/8, permit the rest, so NAT return traffic still
  works), and `no cdp enable` on Gi0/0. Both router ACLs now live in `router_acls`; the NAT ACL name is defined once
  (`nat_acl`) and referenced from the ACL and the NAT line.
- playbooks/hardening.yml: standard ACL VTY_IN (permit 10.10.10.0/24, `deny any log`) and `access-class VTY_IN in` on
  all VTY lines of all four devices. The 3650s show `line vty 0 4` and `line vty 5 15` as separate blocks in
  `show run`, so the task loops over a per-group list (`vty_lines`).
  Applied R2, SW2, R1, SW1 last, keeping an SSH session open and testing with a new one each time.
- Idempotency: IOS-XE 16.12 shows ACL sequence numbers in `show run`, IOS 15.7 doesn't. VTY ACL data split per
  platform: with `sequence` in group_vars/switches, without in group_vars/routers.
- Cabled Gi0/0 on R1/R2. Tests:
  - Gi0/0 up/up, home router reachable from both routers.
  - `S*` default on the routers; `O*E2` default on both switches via R1.
  - `ping 8.8.8.8 source vlan 20` from SW1 works, with the translation visible in `show ip nat translations` on R1.
  - Failover: continuous ping to 8.8.8.8, shut Gi0/0 on R1 → switches moved to R2's default (metric 100),
    2 pings lost. Restored after `no shutdown`.
  - SSH from the home LAN to 192.168.0.11 refused and logged by VTY_IN.
- Phase 1 (network) complete. Tagged `phase1-network`.
- Lessons:
  - Two IOS versions can store the same config differently (sequence numbers, VTY blocks). The second run shows it.
  - ios_config `parents` must match `show run` exactly.
  - `loop:` runs one task per list item; the list length can differ per group.
  - Never use `state: overridden` with ios_acls on the 3650s: IOS-XE has built-in system ACLs it would try to remove.
  - `access-class` doesn't drop existing sessions; always test with a new one.

## 2026-10-26

- Proxmox VE 9 (Debian 13 "trixie") installed on all three EliteDesks (graphical installer):
  pve1, pve2 and pve3 on 10.10.10.11-13, gateway 10.10.10.1 (HSRP VIP). Management IP initially untagged.

## 2026-10-27

- Ansible: playbooks/nodes.yml configures the node-facing switch ports (SW1 Gi1/0/1-2, SW2 Gi1/0/1) as trunks
  allowing VLAN 10, 20 and 30, with nonegotiate, `spanning-tree portfast trunk` and `spanning-tree bpduguard enable`.
  Per-switch data in host_vars (`node_interfaces`). The STP task (ios_config) loops over the same list and uses
  `item.name`, so the port names exist in one place only.
- VLAN 99 (switch transit) and 999 (native) are left off the node trunks: the nodes have no business in the transit
  VLAN, and untagged frames are dropped.
- Management moved to tagged VLAN 10 in two steps:
  - Native VLAN 10 on the node ports at first, so the installer's untagged management IP worked straight away.
  - Then per node: vmbr0 made VLAN-aware, the IP moved to `vmbr0.10`, Apply (node unreachable), then native VLAN 999
    via nodes.yml (node reachable again). pve3 first; both nodes on SW1 were switched before running SW1, since both
    ports share one host_vars file.
- Repos: enterprise repos (pve and ceph-squid) disabled, no-subscription repo added; all three nodes updated with
  `apt full-upgrade`. The GUI's update count stayed stale while one enterprise repo was still enabled: the 401 makes the
  Refresh task fail, so the cached list isn't updated.
- Time: pve1 booted with a wrong date (hardware clock off) while the lab was isolated from the home network, and
  chrony had no sources because the NTP pool name couldn't be resolved at boot. Chrony only retries with increasing
  intervals; `systemctl restart chrony` synced it straight away, then `hwclock --systohc`. pve2/pve3 had correct
  hardware clocks. If pve1's date is wrong again after a reboot, the CMOS battery is the suspect.
- DHCP snooping/DAI considered and postponed: no DHCP clients in the lab yet, and only static hosts in VLAN 10/20.
  Planned for VLAN 30 once the DHCP server and user access ports exist.
- Lessons:
  - Proxmox network changes are staged until Apply. Only one gateway per address family is allowed.
  - Repos are configured per node.
  - apt's exit code 100 means "something failed"; the cause is in the `E:` lines.
  - `item.name` reaches into the dict of the current loop item.
  - ios_l2_interfaces with `merged` only ever adds VLANs to an allowed list; removing one needs `replaced`.

## 2026-10-28

- Proxmox cluster "Intranet" created on pve1; pve2 and pve3 joined one at a time. Corosync (knet, secure auth) runs
  over the management VLAN 10. `pvecm status`: 3 nodes, 3 votes, quorate.
- Quorum test:
  - pve3 shut down: 2/3 votes, still quorate.
  - pve2 shut down too: 1/3 votes, not quorate ("Activity blocked"); `/etc/pve` read-only
    (`touch /etc/pve/test` → Permission denied).
  - Both nodes rejoined on their own after starting, back to 3/3.
- Design decision: each node has local storage only, so there's no Proxmox HA (that would need shared storage or
  ZFS replication). High availability comes from k3s instead: three VMs spread over the three nodes, with Longhorn
  replicating the data.
- Own admin user in the pve realm with the Administrator role on `/` (propagate). TOTP 2FA (Google Authenticator) on
  that user and on root, plus recovery keys. Root's 2FA only covers the GUI/API; console and SSH go through PAM and
  stay the break-glass access. TOTP depends on correct time on each node.
- Terraform 1.17.1 installed on the laptop (HashiCorp apt repo).
- terraform@pve user with an API token and a custom role "Terraform". The provider docs' example privilege list is
  effectively admin (includes Permissions.Modify, i.e. self-escalation), so the role is built up from the permission
  errors Terraform reports instead.
- terraform/example.tfvars committed with placeholders; the real terraform.tfvars is gitignored
  (checked with `git check-ignore`).
- Postponed until the next BIOS visit: Wake-on-LAN, and checking pve1's CMOS battery.
- Lessons:
  - Quorum = more than half the votes. 3 nodes survive one failure; without quorum the cluster config is read-only.
  - `pvecm expected 1` forces quorum: only for when the other nodes are known to be dead.
  - Propagate applies a permission to everything below the path.
  - Separate tools get separate users and minimal roles; the role limits what, the path limits where.

## 2026-10-29

- Tested the Terraform API token with curl before writing any Terraform:
  - `bash: !tf=: event not found`: inside double quotes, bash treats `!` as history expansion. Single quotes fix it
    (or `set +H`).
  - Then 401 with no output (curl hides the status; `-i` shows it). `journalctl -u pveproxy` on pve1 gave the reason:
    `invalid token value`. The pasted secret was off; checked it with `read -rs TOKEN` and its length (36 characters
    for the UUID), which also keeps it out of the bash history.
- Terraform: first working configuration in terraform/:
  - versions.tf: bpg/proxmox provider, pinned to 0.119.0
  - providers.tf: endpoint and API token from variables, `insecure = true` for the self-signed certificate
  - variables.tf: the two variables, the token marked `sensitive`
  - main.tf / outputs.tf: a read-only `proxmox_datastores` data source for pve1 as a connectivity test
  - `terraform plan` lists `local` and `local-lvm`: provider, token and permissions all work.
  - .terraform.lock.hcl committed (exact provider version and checksums); .terraform/ and terraform.tfvars stay
    ignored.
- Lessons:
  - Terraform variables must be declared (variables.tf); the values come from terraform.tfvars, which is loaded
    automatically.
  - In HCL, plain text needs quotes; references (`var.`, `data.`) don't. `${...}` only inside strings.
  - References follow `data.<type>.<name>.<attribute>`; `[*].id` takes a field from every list item.
  - Resource and data source names differ between provider versions: go by the docs for the version in use.
    The provider's GitHub `examples/` folder and `terraform console` help where the docs are thin.

## 2026-10-30

- Base image for the k3s VMs: Ubuntu 24.04 LTS (the most common base in Kubernetes/DevOps setups). A Rocky VM is
  planned later for another service, to cover the RHEL family as well.
- Terraform: `proxmox_download_file` makes pve1 download the Ubuntu **cloud image** (not the ISO) itself:
  - dated build URL instead of `current`, so the pinned sha256 checksum stays valid
  - content type `import` (already enabled on `local` on this Proxmox version), and the file renamed from `.img` to
    `.qcow2`, since import images need a known extension
- Permission for the download: the API check is Datastore.AllocateTemplate **and** (Sys.Audit + Sys.Modify on `/`
  **or** Sys.AccessNetwork on the node). The provider docs only mention Sys.Modify; chose the narrower
  Sys.AccessNetwork, found in the Proxmox API viewer.
- Separate ed25519 key pair for the VMs (`~/.ssh/intranet-vms`); key-only login, no password. Without a password
  there's no Proxmox console login, so recovery means rebuilding the VM from code.
- First VM: k3s-1 (VM ID 211 = VLAN 20, host .11) on pve1, using the legacy `proxmox_virtual_environment_vm` resource
  (the provider is mid-migration to new resource names, and the VM resource hasn't moved yet):
  - 2 cores (`host` CPU type), 4 GB RAM, 32 GB disk on local-lvm (scsi0, virtio-scsi-single, iothread, discard)
  - vmbr0 with VLAN tag 20; cloud-init: 10.10.20.11/24, gateway 10.10.20.1 (HSRP), DNS 1.1.1.1, user with the SSH key
  - guest agent off (not in the cloud image), `stop_on_destroy` so destroy works without it
- Tests: ping and SSH from the laptop, `cloud-init status --wait` → done, internet and DNS from the VM through NAT.
- Lessons:
  - The API's own permission check beats the provider docs, which can lag behind Proxmox.
  - Permission checks are an and/or tree: read which branch is enough.
  - A pinned checksum needs a pinned URL; `current` changes under it.
  - iothread gives a disk its own host thread instead of sharing QEMU's main loop; it's attached per controller,
    hence virtio-scsi-single.

## 2026-10-31

- Terraform: all three k3s VMs with `for_each`:
  - `locals` map `k3s_nodes`, keyed by VM name (the identity), with node, VM ID and IP as values, so a VM can later
    move to another node without changing its key
  - image download per node with `for_each = toset([for vm in local.k3s_nodes : vm.node])`: keyed by node, and
    each node downloads it only once even if it hosts several VMs
  - each VM imports the image from its own node (`[each.value.node]`), since local storage isn't shared
- `moved` blocks moved the existing VM and pve1's image to their new `for_each` addresses. Plan: 2 moved, 4 to add,
  0 to destroy, so k3s-1 wasn't rebuilt.
- k3s-2 (212, pve2, 10.10.20.12) and k3s-3 (213, pve3, 10.10.20.13) created; all three reachable over SSH.
- Lessons:
  - `for_each` over a map gives stable keys; `count` would shift indexes when an entry is removed.
  - The block is `locals`, the reference is `local.`.
  - `for_each` takes a map or a set of strings; `toset()` also removes duplicates.
  - A `for` expression's variable only exists inside the expression; in the resource, use `each`.
  - Key = who the VM is; `node` = where it runs. Keep them separate.

## 2026-11-01

- k3s will be installed with the official k3s-io/k3s-ansible collection. Chose k3s over kubeadm: lighter on RAM, with
  the services (DCs, mail, monitoring) still to come, and kubectl/manifests/Helm skills transfer 1:1. kubeadm stays an
  option later as a CKA-style exercise on rebuilt VMs.
- Dependencies pinned:
  - ansible/requirements.txt: paramiko<4 (SHA-1 kex for the Cisco devices) and netaddr (needed by the
    ansible.utils IP filters k3s-ansible uses), installed into the pipx environment with `pipx inject`
  - ansible/collections/requirements.yml: cisco.ios 11.6.0, ansible.netcommon 8.7.1, ansible.utils 6.1.1, and
    k3s-ansible 1.2.2 from git
- Inventory restructured: a parent group `network` (routers, switches) and `k3s_cluster` → `server` with the three VMs
  (names plus ansible_host). The group names `k3s_cluster`/`server` are required by k3s-ansible, whose plays target
  them; I had first used `k3s`, which wouldn't have matched anything.
- The Cisco connection vars and vault moved from group_vars/all to group_vars/network, so the VMs don't inherit
  network_cli. `git mv` first put them in network/all/, because network/ already existed; moved the files up.
- k3s version: v1.36.5+k3s1, from the stable channel (latest was already on 1.37).
- MetalLB planned for LoadBalancer IPs (pool 10.10.20.200-250), so k3s's built-in ServiceLB gets disabled.
- Lessons:
  - group_vars is a flat lookup by group name; it doesn't mirror the inventory tree.
  - With someone else's collection, read its README and example inventory first: it decides group and variable names.
  - Pin collections in requirements.yml; the ones bundled with the ansible package change with it.

## 2026-11-02

- Playbooks for the Cisco devices now use `hosts: network` instead of `all`, so they don't hit the VMs.
- group_vars/k3s_cluster: user and SSH key, `ansible_python_interpreter: /usr/bin/python3`, k3s version, the token
  from its own vault, api_endpoint, `--disable servicelb`. `ansible k3s_cluster -m ping`: pong from all three.
- k3s installed: three servers with embedded etcd, `failed=0`. The one ignored error was the playbook's check for
  kubectl on the control node (the laptop).
- k3s-ansible isn't idempotent: on every run it re-runs the install script and restarts k3s, with k3s-2 and k3s-3 in
  parallel, which briefly loses etcd quorum (1/3). Only use it for installs and upgrades, one node at a time with
  `--limit`.
- kubeconfig: the role only copies it to the control node when the server's kubeconfig has just changed (first
  install) and kubectl is already installed locally. Its `--tags kubeconfig` shortcut doesn't work, because the block
  that does the copying isn't tagged itself. Copied it by hand over SSH, changed the server address from 127.0.0.1 to
  10.10.20.11, chmod 600. kubectl 1.37.2 installed to /usr/local/bin (within the ±1 minor version skew of the 1.36
  cluster). `kubectl get nodes`: all three Ready (control-plane, etcd).
- `k3s_server_config_mode: "0640"` added to group_vars/k3s_cluster, so /etc/rancher/k3s/config.yaml (which can
  hold the token) isn't readable by every local user. Applied by hand with chmod on all three nodes for now; the
  playbook keeps it that way on future runs.
- Helm 4 on the laptop. MetalLB 0.16.1 via Helm, with an IPAddressPool (10.10.20.200-250) and an L2Advertisement in
  k8s/metallb/.
- Test: nginx deployment (2 replicas) plus a LoadBalancer service. Traefik (k3s ingress) had already taken .200, so the
  test got .201, announced from k3s-1 (layer 2). Reachable from the laptop after a slow first request (ARP resolution
  on SW1). A curl from a cluster node doesn't prove the L2 announcement, since kube-proxy handles LoadBalancer IPs
  locally. Test deployment and service removed afterwards.
- Next: kube-vip with a VIP for the Kubernetes API (10.10.20.10, outside the MetalLB pool, added to the API
  certificate with `--tls-san`), then the MetalLB failover test.
- Lessons:
  - Read the role's code when it doesn't behave as expected: the kubeconfig condition was visible in tasks/main.yml.
  - A third-party playbook's restart behaviour decides how you're allowed to run it.
  - kubectl may be at most one minor version off the cluster.

## 2026-11-03

- kube-vip planned for a Kubernetes API VIP. It consists of two manifests:
  - RBAC: a ServiceAccount, a ClusterRole and a ClusterRoleBinding. Reviewed before applying: no wildcards, no access
    to secrets; the core permission is leases (leader election). The service-related rules are only used in service
    mode.
  - A DaemonSet: one kube-vip pod per control-plane node. The leader (via a Lease object) adds the VIP as a second
    address on its interface and announces it with gratuitous ARP; the same pattern as HSRP.
- Manifests go in the repo (k8s/kube-vip/) and are applied with kubectl, rather than k3s's auto-deploy folder, which
  is only needed for clusters that don't exist yet.

## 2026-11-04

- `--tls-san 10.10.20.10` added to the k3s server args, so the API certificate also covers the VIP. Applied one
  node at a time with `--limit`. On k3s-3 the restart task reported a D-Bus "connection reset" error, but k3s was
  running afterwards; the response was lost, not the restart. The k3s-ansible authors themselves recommend
  `--forks=1` for this, for the same reason (etcd quorum).
- kube-vip v1.3.1: the DaemonSet manifest was generated with kube-vip's own `manifest daemonset` command
  (control-plane mode, ARP, leader election, **service mode off**, since MetalLB handles LoadBalancer services).
  The docs' sample manifest was outdated (v0.4.0, a 192.168.0.x example address, service mode on), so the manifest was
  generated for the pinned version instead. `vip_interface` set explicitly.
- Tests: all three kube-vip pods running, lease held by one node, VIP pingable, `10.10.20.10` in the API certificate.
  `curl` to the VIP gets 401, because k3s disables anonymous API access, which is expected. kubeconfig switched to
  the VIP; `kubectl get nodes` works without certificate errors. `api_endpoint` switched to the VIP for future joins.
- Failover test (clean shutdown of the VIP holder, with nginx test on a MetalLB IP):
  - API VIP: 1 failed request (~1-2 s). A clean shutdown releases the lease; a hard stop would have to wait for it to
    expire (up to 15 s with these lease values).
  - Service: intermittent errors until the failed node was detected, because the dead pod stayed in the service's
    endpoints during the node detection grace period. MetalLB itself was not the issue.
- Decisions:
  - No jump host: management only from the MGMT VLAN (laptop on SW1 Gi1/0/20). Nothing in the lab is reachable from the
    home LAN, which is a smaller attack surface than any secured way in. Remote access later (Phase 5): the ISP uses
    CGNAT, so no inbound connections are possible; WireGuard via a VPS hub (lab connects out) or Headscale.
  - Clean shutdown via a playbook later (Proxmox nodes over SSH; they stop their VMs first). Until then, by hand.
- BIOS on all three nodes: S5 Wake-on-LAN set to "Boot to Hard Drive", S5 Maximum Power Savings off, and After Power
  Loss = Power On, so the whole lab starts when the power strip is switched on. pve1's time held after a reboot;
  the real CMOS battery test (power cable unplugged) is still to do.
- The k3s VMs already start on boot: the bpg provider's `on_boot` defaults to true. To be set explicitly in Terraform.
- Phase 2 (platform) complete. Tagged `phase2-platform`.
- Lessons:
  - RBAC = who may do it; the DaemonSet = who does it.
  - A VIP must be in the API certificate (SAN), or clients reject it.
  - Shell variables never reach a container started with `ctr run`; the shell substitutes them into the flags first.
  - Losing a node: VIP failover is fast; pod endpoints only go away once the node is detected as failed.

## 2026-11-05

- pve1: CMOS battery confirmed dead (wrong date after the power cable was unplugged). Replaced the CR2032 and
  re-checked the BIOS settings (After Power Loss, WoL, boot order); BIOS clock now holds.
- Wake-on-LAN: MAC address stored per node in the Proxmox node options; a shut-down node starts from the GUI
  (Wake-on-LAN on the node, sent by one of the running nodes).
- Terraform: `on_boot = true` set explicitly on the k3s VMs (already the provider default), so the requirement is in
  the code. Plan: no changes.
- Cold start from the power strip: all three nodes power on by themselves, time synced, Proxmox 3/3 quorate,
  k3s VMs start on boot and all nodes Ready via the API VIP.
- Longhorn prerequisites: playbooks/longhorn_prereqs.yml on the k3s VMs, only `ansible.builtin` modules:
  - open-iscsi (already in the cloud image) and nfs-common installed; iscsid enabled and started
  - multipathd and multipathd.socket stopped and masked: Ubuntu runs it by default, and it can claim Longhorn's
    iSCSI devices
  - nfs and dm_crypt loaded at boot via /etc/modules-load.d/longhorn.conf; a handler restarts systemd-modules-load
    only when the file changes, so they load without a reboot
- `longhornctl check preflight` (v1.13.0, run from the laptop): all checks pass on all three nodes. The
  longhorn-system namespace was created by hand first, since the check runs its DaemonSet there.
- Known limitation: CoreDNS runs with a single replica (k3s default), a single point of failure for in-cluster DNS.
  To fix before the failover demo.
- Lessons:
  - A reboot doesn't test the CMOS battery; only cutting the power does.
  - Write down defaults you depend on: the code then shows the intent, and a provider update can't change it silently.
  - `ansible.builtin` covers most Linux tasks; collections are for devices without Python, product APIs or complete
    installs.
  - Handlers run at the end of the play and only when a notifying task reported changed.
  - Mask a socket-activated service together with its socket, socket first.

## 2026-11-08

- Longhorn storage plan: a dedicated 50 GB disk per k3s VM instead of growing the OS disk, so a full Longhorn disk
  can't take down the OS or etcd. Sized against the 150 GB thin pool per node, leaving room for the planned DC and
  mail VMs.
- Terraform: second disk (scsi1, local-lvm, iothread, discard) on all three VMs, `backup = false` since the data is
  already replicated and Longhorn has its own backups. Plan: 3 to change in-place, 0 to destroy. Applied one VM at a
  time with `-target`, in case a disk change forces a reboot (three at once would lose etcd quorum).
- Ansible: longhorn_prereqs.yml formats the disk as ext4 (community.general.filesystem) and mounts it at
  /var/lib/longhorn (ansible.posix.mount, `state: mounted` also writes fstab). The disk is addressed by its stable
  /dev/disk/by-id path, not /dev/sdb. community.general and ansible.posix pinned in collections/requirements.yml,
  although the ansible package bundles them.
- k3s: `--disable local-storage` added to the server args (rolled out one node at a time with `--limit`), so
  Longhorn is the only default StorageClass.
- Longhorn 1.13.0 via Helm with k8s/longhorn/values.yml, which only holds the changes from the chart defaults:
  - 2 replicas instead of 3: the cluster only survives one failed node anyway (etcd quorum), and 2 replicas give
    about 50% more usable space
  - default disk reserve 0% (dedicated disk), minimal available space 10%
  - upgrade checker and usage metrics off
- The values.yaml linked from the docs (longhorn/charts on `master`) was for Longhorn 1.4.0; used
  `helm show values --version 1.13.0` instead.
- Test: 1 Gi RWO PVC plus an nginx pod on k3s-3, wrote a file, recreated the pod on k3s-1 (which holds no replica)
  with `nodeName`: file intact. Test resources removed.
- Lessons:
  - Every Longhorn replica is a full copy; usable space is roughly (disk size × nodes) / replicas.
  - Replication isn't a backup: deletions and corruption are replicated instantly.
  - A values file should only hold what differs from the defaults, never image tags, or upgrades keep the old images.
  - Links to `master`, `latest` or `current` aren't pinned; the tool's own output for the pinned version is.
  - Disks can be grown later but hardly ever shrunk: start small.

## 2026-11-11

- k3s VMs raised from 4 to 6 GB RAM: about 52% used before Prometheus, which alone needs 1-1.5 GB. Budget per
  host (16 GB): Proxmox ~2-5 GB, k3s VM 6 GB, a planned DC/mail VM ~4 GB, leaving headroom. Terraform in-place change,
  one VM at a time with `-target` and `kubectl drain`/`uncordon` around each reboot. Afterwards 23-40%.
- Terraform hung on every refresh: `proxmox_download_file` (default `overwrite = true`) has Proxmox check the image
  URL each run, and cloud-images.ubuntu.com was unreachable from the home connection. DNS worked (checked against
  1.1.1.1), but even a direct connection to the IP timed out. `mtr` showed the path leaving the ISP fine (BALT-IX,
  handed to Cloudflare) and the packets dropping inside Cloudflare's network in front of Canonical; via mobile data it
  worked. Fixed with `overwrite = false` (the image is already on all nodes), applied once with `-refresh=false` since
  the refresh itself hung. Side findings: double NAT at home, and the ISP side confirms CGNAT.
- Monitoring prep: k3s binds controller-manager (10257), scheduler (10259), kube-proxy (10249) and etcd metrics
  (2381) to 127.0.0.1 (`ss -tlnp`), so Prometheus can't reach them. The k3s settings moved from `extra_server_args`
  to `server_config_yaml` (written to /etc/rancher/k3s/config.yaml, one setting per line), adding `bind-address` /
  `metrics-bind-address` 0.0.0.0 and `etcd-expose-metrics`. Rolled out one node at a time with `--limit`.
- CoreDNS scaled to 2 replicas (it was a single point of failure for in-cluster DNS). It stayed at 1/2: two nodes
  were still cordoned from the RAM upgrade, and CoreDNS's topology spread constraint keeps replicas on different
  nodes. `kubectl uncordon` fixed it. The scale survived the k3s restarts; to be rechecked after k3s upgrades, when
  k3s ships a new CoreDNS manifest.
- kube-prometheus-stack 93.2.0 (release `kps`, namespace `monitoring`, `fullnameOverride: kps`), values in
  k8s/monitoring/values.yml:
  - `endpoints` with the three node IPs for controller-manager, scheduler, proxy and etcd (in k3s they run inside
    the k3s process, so the chart's pod selectors find nothing); one YAML anchor for the list
  - Prometheus: 15d retention, `retentionSize` 8 GiB on a 10 Gi Longhorn PVC; `*SelectorNilUsesHelmValues: false` so
    ServiceMonitors from other releases are picked up
  - Grafana: admin login from a hand-made Secret (created via `read -rs`, never in git), 1 Gi PVC; Alertmanager 1 Gi
  - Grafana is a subchart pulled from an OCI registry (ghcr.io/grafana-community); its defaults read with
    `helm show values oci://...`
- All Prometheus targets UP, including the k3s control plane and etcd. The install warns that v1 Endpoints is
  deprecated (the chart's manual endpoint lists); harmless for now.
- Longhorn ServiceMonitor enabled (helm upgrade, same `--version`): all three targets down with "connection refused".
  Narrowed down step by step:
  - port-forward to 9500 refused: the manager binds only to its pod IP (`Listening on 10.42.0.46:9500`), not
    localhost, so that test was misleading
  - curl to the `longhorn-backend` service from a throwaway pod: refused too, while the Longhorn UI worked
  - `/proc/net/tcp` in the manager pod: 9500 in LISTEN on the pod IP, so the process was fine
  - cause: Longhorn's own NetworkPolicy on the manager (created by the chart, `restrictInternalTraffic: true` by
    default) only allows Longhorn components
- Known limitation: kube-proxy and etcd metrics are plain HTTP without authentication and reachable from VLAN 20.
  An ACL between the VLANs is needed once VLAN 30 has clients.
- Lessons:
  - Size the VMs before a heavy install: `kubectl top nodes` first.
  - `drain` has a second half: a forgotten `uncordon` silently leaves a node out of scheduling.
  - A hanging tool can be waiting on the network; Terraform only prints the warnings when it finishes or is stopped.
  - `mtr` shows where a path breaks; here it was neither my network nor my ISP.
  - k3s overrides upstream defaults: check what's actually listening with `ss` rather than trusting the docs.
  - Pin the chart version before reading its defaults, not just when installing.
  - In YAML, `<<:` merges mappings; for a list, use the alias directly as the value.
  - "Connection refused" with a live listener means something in between rejects the traffic.

## 2026-11-12

- Prometheus allowed through Longhorn's manager NetworkPolicy via `networkPolicies.metricsScrapeSources` in the
  Longhorn values, rather than disabling the policy: the manager's port 9500 also serves Longhorn's API, which has no
  authentication. One entry with both a `namespaceSelector` (`kubernetes.io/metadata.name: monitoring`) and a
  `podSelector` (`prometheus: kps-prometheus`), so only that Prometheus gets in. Longhorn target 3/3 up.
- Grafana dashboard for Longhorn: tried a community dashboard (16888), switched to Longhorn's own example dashboard
  (17626). Provisioned from git as a ConfigMap labelled `grafana_dashboard: "1"`, which Grafana's sidecar loads
  automatically:
  - exported as classic JSON (Settings → JSON Model), not Grafana's new v2 resource format
  - `"id": null`, so Grafana assigns its own; the `uid` identifies the dashboard, and the hand-imported copy with the
    same uid was deleted
  - fixed an upstream bug: the read IOPS panel was titled "Write IOPS"
- k8s/monitoring/README.md: install, Secret creation, k3s prerequisites, dashboards as ConfigMaps, Longhorn policy.
- Lessons:
  - In a NetworkPolicy peer, `namespaceSelector` and `podSelector` in one list item mean AND; as two items, OR.
  - A typo in a label selector (`metadata-name`) fails silently: it just matches nothing.
  - Keep a security control and add the one exception you need, rather than switching the control off.
  - Grafana UI changes live in Grafana's database; dashboards in git survive a reinstall.

## 2026-11-14

- k3s-2's higher memory usage comes from Prometheus (1.3 GB, the cluster's largest pod) running there. Normal for a
  single Prometheus instance.
- Found while checking: all Longhorn CSI controllers (attacher, provisioner, resizer, snapshotter), the global
  managers and the UI were on k3s-3. The drains during the RAM upgrade left only one node schedulable at a time, and
  the pods' anti-affinity is only "preferred", so nothing moved back. Losing k3s-3 would have stopped every volume
  attach/detach until rescheduling. Fixed with `kubectl rollout restart` on those Deployments; now spread over all
  three nodes.
- Lessons:
  - The scheduler places a pod once; after drains, check where things ended up and rebalance.
  - RESTARTS counts all containers in a pod: 50 on a 5-container pod is ~10 node reboots, not a crash loop.

## 2026-11-16

- SNMPv3 on all four Cisco devices via playbooks/snmp.yml, for the snmp_exporter (Prometheus) to poll:
  - dedicated read-only user `prometheus` in group `monitoring`, security level `priv` (authPriv): SHA
    authentication, AES-128 encryption, two separate passwords in the network vault. No write view, no traps: there
    is no trap receiver, and polling plus Prometheus alerts covers it.
  - standard ACL SNMP_IN on the group: only the three k3s nodes (pods leave the cluster NATed to the node IP), then
    `deny any log`. Standard, because an SNMP ACL only filters the source.
- Idempotency issues:
  - IOS 15.7 stores standard ACL host entries in its own hashed order, and `show run` has no sequence numbers, so
    the second run failed ("Cannot update existing sequence"). The routers' data is listed in the order IOS stores it
    (with a comment); the switches use sequence numbers, as with VTY_IN.
  - SNMPv3 users don't appear in `show run`, and IOS only stores keys derived from the passwords, so the module
    resends the user every run. Split into a group task (idempotent) and a user task that only runs when
    `show snmp user` doesn't list it yet, or when forced with `-e snmp_force_user=true` (password rotation).
  - ansible-core 2.19 requires conditions to evaluate to a real boolean; `-e key=value` gives a string, so the force
    variable needs `| bool`.
- Saving: save.yml only saves when `show run` and `show startup` differ, so a new or rotated SNMP user on its own
  would never be saved (it isn't in either). The user task notifies a handler that saves with `save_when: always`,
  so a user change is always written to NVRAM. ACL and group are covered by save.yml as usual. Saved and backed up.
- The module marks its password parameters as secret, so `-v` output shows them as `********`.
- Tests from k3s-1 with `snmpget`/`snmpwalk`: all four devices answer (sysName, sysDescr shows the k9 crypto images);
  a wrong password gives an authentication failure; a query from the laptop (not in SNMP_IN) times out, with 6 hits
  on the deny line (one request plus net-snmp's 5 retries). snmp tools removed from k3s-1 again; querying is the
  exporter's job.
- Known limitation: these IOS versions only offer HMAC-SHA1 for SNMPv3 authentication (SHA-2 arrived in IOS-XE 17).
- Lessons:
  - Traps need a receiver; polling doesn't. Decide on traps by asking whether polling could miss the event.
  - The device's storage format decides the data: ordering and sequence numbers can differ per platform.
  - Not everything a module configures is visible in `show run`; check with the matching `show` command and make
    the task conditional.
  - What `show run` doesn't show, a diff-based save doesn't see either: save explicitly when it changes.
  - Negative tests prove the security: wrong credentials and a wrong source must both fail, and differently.

## 2026-11-17

- snmp_exporter: prometheus-snmp-exporter chart 9.21.1 (release `snmp`, namespace `monitoring`), values in
  k8s/monitoring/snmp/values.yml:
  - credentials: the chart's `config:` only holds the `auths` block (SNMPv3 authPriv, user `prometheus`, SHA/AES)
    with `${SNMP_AUTH_PASSWORD}`/`${SNMP_PRIV_PASSWORD}` placeholders; the passwords are in a hand-made Secret
    (`snmp-exporter-auth`), passed in with `envFrom` and expanded by `--config.expand-environment-variables`. The
    structure is in git, the passwords aren't.
  - `config:` replaces the exporter's built-in config, modules included, so a second `--config.file` loads the
    built-in default as well; the exporter merges both. Checked the resulting args with `helm template` first.
  - one ServiceMonitor per device (r1, r2, sw1, sw2 → their loopbacks), module `if_mib`. No network changes needed:
    the exporter's queries leave the cluster NATed to the node IPs, which SNMP_IN allows.
- Caught before installing: the auth's username didn't match the device user, `--config-file` instead of
  `--config.file`, and `name` at the wrong indentation under `envFrom`/`secretRef`.
- Tests: the exporter's `/snmp?target=...&module=if_mib&auth=...` URL via port-forward returns the interface
  metrics; all four targets UP in Prometheus.
- Grafana: "SNMP Stats" dashboard (grafana.com 11169) for if_mib, provisioned as a ConfigMap. Shows per-port traffic,
  e.g. the trunks to pve1/pve2 and Po1 at 2 Gb/s (both LACP members). The scrape's Kubernetes labels (pod,
  container, service, ...) hidden from the table with an "Organize fields" transformation.
- Grafana via port-forward failed with SSL_ERROR_RX_RECORD_TOO_LONG: the browser had autocompleted `https://` on a
  plain-HTTP port.
- To do: interface descriptions on the node ports, Po1 and p2p links (Ansible), so the dashboard's Alias column says
  what each port is.
- Lessons:
  - Keep a secret's structure in git and only the values in a Secret: environment-variable expansion makes that
    possible.
  - A chart's `config:` usually replaces the defaults; load them alongside explicitly.
  - `helm template` shows exactly what a chart will run, args included, before anything is installed.
  - Kubernetes object names are lowercase with hyphens; Secret keys used with `envFrom` become variable names.
  - SSL_ERROR_RX_RECORD_TOO_LONG means HTTPS was spoken to a plain-HTTP port.

## 2026-11-19

- Alerting: Alertmanager had no real receiver. kube-prometheus-stack's default config sends everything to a `null`
  receiver, so alerts fired but reached no one. Now a Discord receiver in `alertmanager.config` in
  k8s/monitoring/values.yml:
  - copied the chart's default config as the base (inhibit rules, routes), changed the default receiver to Discord,
    kept `null` for the always-firing Watchdog alert
  - webhook URL in a hand-made Secret (`alertmanager-discord`), listed in `alertmanagerSpec.secrets`; the operator
    mounts it as a file, and the receiver reads it via `webhook_url_file`. The URL never appears in git.
  - `send_resolved: true` set explicitly (the Discord default), for the all-clear messages
- Tests:
  - a fake alert via Alertmanager's API (`/api/v2/alerts`) reached Discord: Secret, receiver and webhook work
  - Watchdog visible in Alertmanager: Prometheus delivers alerts
  - a test PrometheusRule (`expr: vector(1)`, `for: 1m`) went pending → firing → Discord, then removed
  - scaling kube-state-metrics to 0 fired nothing: with no pod, the target disappears instead of going down, so
    `up == 0` rules never match
- Lessons:
  - A monitoring stack without a receiver only looks like alerting.
  - "Absent" isn't "down": a target that vanishes produces no `up` series at all.
  - Test a chain in layers, so a failure points to one link.
  - A chart's defaults file belongs to that chart only; sub-components deployed by an operator are configured
    elsewhere.

## 2026-11-21

- Backup design: config already lives in git, so what needs backing up is data and state: Grafana and
  Alertmanager volumes, the etcd state, and later the DCs. Decisions:
  - Longhorn volumes and etcd snapshots to S3 offsite (Backblaze B2), PBS later for whole-VM backups of the DCs
  - Prometheus excluded: 15 days of metrics are low-value, and its 10 Gi volume would quickly exceed B2's free 10 GB
- B2: EU region (eu-central-003), private bucket, application key restricted to that bucket and the `longhorn/`
  prefix (prefix with the slash, otherwise `longhorn-anything` would match too), no expiry.
- Longhorn backup target: since 1.8 a BackupTarget object; the `default` one is set via `defaultBackupStore` in
  k8s/longhorn/values.yml (`s3://<bucket>@eu-central-003/longhorn/`). Credentials in a hand-made Secret
  (`b2-longhorn-backup`: access key, secret key and the B2 endpoint as `AWS_ENDPOINTS`). The docs' ConfigMap method
  wasn't used: with a Helm install, the chart owns that ConfigMap.
- Volumes join the backup by label, not by name (`pvc-...` names change when a volume is recreated):
  `recurring-job.longhorn.io/source: enabled` + `recurring-job-group.longhorn.io/backup-daily: enabled` on the PVCs.
  - Grafana: `persistence.extraPvcLabels` in the kps values; Helm updates the existing PVC
  - Alertmanager: `volumeClaimTemplate.metadata.labels`, which only applies to new PVCs, so the two existing ones
    were labelled with `kubectl label`
- Alertmanager raised to 2 replicas with `podAntiAffinity: hard`, so they never share a node (one replica was a
  single point of failure for alert delivery). Changed through the kps values, since the operator owns the
  StatefulSet and would revert a `kubectl scale`.
- RecurringJob `backup-daily` (k8s/longhorn/backups.yml): `task: backup`, group `backup-daily`, count-based
  retention keeping 7, cron `8 21 * * *`. The CronJob has no time zone set, so it runs in the nodes' UTC: 23:08
  local in winter, an hour later during summer time.
- Manual backup of the Grafana volume landed in B2. Restore test: restored into a new volume with a new PV/PVC
  ("use previous PVC" left off, which would have collided with the live PVC), mounted in a busybox pod: grafana.db
  present with the backup's timestamp, owner 472 (Grafana's user) preserved. Test pod, PVC and volume removed.
- To do: verify the first scheduled run (three volumes in B2, not Prometheus); etcd snapshots to the same bucket.
- Lessons:
  - Back up what can't be rebuilt from git; for everything else, the repo is the backup.
  - A backup only counts after a restore test.
  - Select by labels, not generated names.
  - One owner per setting: Helm values for Helm-managed objects, the custom resource for operator-managed ones.

## 2026-11-22

- First scheduled run of `backup-daily` (21:08 UTC / 23:08 local): backups of the Grafana and both Alertmanager
  volumes in B2, none of Prometheus, so the label-based group selection works.

## 2026-11-23

- B2 hit its daily cap for Class C (list) calls: 2,515 of 2,500 free. Cause: Longhorn polls the backup store every
  300 s by default, listing the backup volumes and their backups, which adds up to ~2,500 calls a day. Polling only
  serves to notice backups written by something else, and this cluster is the only writer, so
  `defaultBackupStore.pollInterval: 3600` in the Longhorn values.

## 2026-11-24

- etcd snapshots to B2 via k3s's `etcd-s3` settings in `server_config_yaml`, with a second B2 key restricted to
  the `etcd/` prefix (credentials in the k3s_cluster vault):
  - endpoint as host name only; k3s adds HTTPS itself (unlike Longhorn's `AWS_ENDPOINTS`, which takes the full URL)
  - bucket, region and folder as separate settings (the `s3://bucket@region/path` form is Longhorn's notation)
  - daily at 21:38 UTC (`38 21 * * *`), half an hour after the Longhorn job
  - retention: `etcd-snapshot-retention: 7` counts per node (local disk); `etcd-s3-retention: 21` counts across the
    whole bucket, so 3 nodes × 7 days
- Rolled out one node at a time. `k3s etcd-snapshot save` uploaded fine, but `list` failed with "not entitled"
  (B2's access denied): a prefix-restricted key may only list with a prefix that starts with its own (`etcd/`), and
  with `etcd-s3-folder: etcd` k3s listed with `etcd`. Fixed with `etcd-s3-folder: etcd/`: k3s uses the value as
  given for listing, and still writes single-slash object names. Commented in the config, since pruning old
  snapshots depends on listing too.
- Alert for overdue backups: `longhorn_volume_last_backup_at` is a Unix timestamp (0 = never backed up).
  PrometheusRule `LonghornBackupOverdue` (k8s/monitoring/alerts.yml): more than 26 h since the last backup, for 30
  minutes, severity warning, with the PVC and the actual age in the message. Prometheus's volume is excluded by its
  `pvc` label rather than by `> 0`, which would also hide a volume whose first backup never happened. Tested with a
  60-second threshold: three alerts (Grafana, both Alertmanagers), arriving as one grouped Discord message;
  threshold restored.
- Lessons:
  - Free tiers also count API calls; the provider's usage page shows what a tool really does.
  - Settings with similar names can differ in format and scope: check each one, not the pattern.
  - "Not entitled" means authenticated but not permitted; a prefix-restricted key limits listing as well as writing.
  - Test read and write paths separately: here the save worked and only the list failed.
  - Alert on the age of the last success, not only on failure events: that also catches a job that stopped running.
  - A label selector belongs in the PromQL expression, not in the rule object's metadata.

## 2026-11-25

- Longhorn alert rules from Longhorn's own example added to k8s/monitoring/alerts.yml as a second group: volume
  degraded/faulted, node and disk storage, node down, CPU pressure. Cleaned up: values rounded with `humanize`,
  the descriptive `issue:` labels dropped, the volume space threshold raised to 95%.
- Failure analysis: pve1 and pve2 both hang off SW1, so losing SW1 isolates two of three nodes: etcd loses quorum,
  and Prometheus (one replica) may be among the unreachable pods, so no alert would be raised at all. A third
  Alertmanager replica wouldn't help. Known limitation; fix planned: a second NIC per node, cross-connected
  (active-backup bonds), plus an external dead man's switch.
- Interface alerts for the Cisco devices (Po1 members, p2p links, WAN, node ports) are still worth adding before
  the second NICs: they catch lost redundancy (a Po1 member, R1's WAN), where nothing else fails visibly.
- Failover test: k3s-3 stopped in Proxmox at 00:50 (API VIP on k3s-1; VIP failover already tested 2026-11-04).
  - Timeline in Discord: `LonghornNodeDown` 00:56 (6 min); `KubeAggregatedAPIDown` 00:58 (metrics-server was on
    k3s-3; resolved 01:08 once it was rescheduled); `TargetDown` for node-exporter, kubelet, control plane, etcd and
    Longhorn 01:01–01:02; `KubeNodeNotReady`/`KubeNodeUnreachable`/`etcdMembersDown` 01:11.
  - Some alerts arrived later than their `for:` because a group that has already notified waits `group_interval`
    (5 min) before sending new alerts. About 60 alerts for one failed node: many default rules report the same
    failure from different angles. Inhibit rules keyed on `KubeNodeUnreachable` would cut that down (later).
  - The API kept working on 2/3 etcd members. In-cluster DNS kept working on the remaining CoreDNS replica
    (`nslookup kubernetes.default.svc.cluster.local`; busybox's nslookup doesn't apply search domains, so the short
    name gives NXDOMAIN), so the second CoreDNS replica did its job.
  - Longhorn: all four volumes healthy again on k3s-1/k3s-2 by 01:38.
  - k3s-3 started at 01:40; most alerts resolved 01:41–01:42. `LonghornNodeDown` briefly resolved → fired →
    resolved: a short race between the two Alertmanager replicas while the alert changed state (both peers present
    in the cluster), harmless.
  - `rollout restart` per namespace afterwards to spread the Deployments again (CSI controllers and global
    managers now one per node, CoreDNS on two nodes).
- `LonghornVolumeActualSpaceUsedWarning` fired for Prometheus at 96%, but `kubelet_volume_stats_used_bytes` showed
  the filesystem inside at ~59%. Longhorn's "actual size" counts snapshot data and blocks freed but never trimmed,
  and Prometheus rewrites its data constantly. A rebuilt replica copies those blocks too. Removed the rule
  (`KubePersistentVolumeFillingUp` and `LonghornDiskStorageWarning` cover the real risks).
- Finding after the test: k3s-1 now carries Prometheus, Grafana, alertmanager-0 and the operator. If k3s-1 failed,
  Prometheus (a StatefulSet with a Longhorn volume) would stay stuck until the node returned, since Kubernetes
  doesn't recreate StatefulSet pods on a node it can't confirm as dead, and Longhorn's default is to do nothing.
- Lessons:
  - Test the node that matters most, not just one: what runs where decides what a failure takes down.
  - A monitoring stack can't report its own failure.
  - Default alert rules are noisy during a real failure; grouping and inhibition decide how readable it is.
  - Longhorn's "actual size" isn't the filesystem's fill level; measure the filesystem from the kubelet.
  - DaemonSet pods stay with their node; Deployments need rebalancing after every failure, not only after drains.

## 2026-11-26

- Longhorn: `nodeDownPodDeletionPolicy: delete-both-statefulset-and-deployment-pod` (a string value, not a map), so
  pods with Longhorn volumes on a down node are force-deleted and StatefulSets like Prometheus can restart
  elsewhere. Verified with `kubectl get settings.longhorn.io node-down-pod-deletion-policy`.
- Dead man's switch: the always-firing Watchdog alert now pings healthchecks.io (EU-based, free tier) once a
  minute, and healthchecks.io alerts through its own Discord integration if the pings stop:
  - check with a 5-minute period and 5-minute grace
  - ping URL in a hand-made Secret (`alertmanager-watchdog`), mounted via `alertmanagerSpec.secrets`, read with
    `url_file` in a webhook receiver `DeadmansSwitch` (`send_resolved: false`)
  - Watchdog route with its own timing (`group_wait: 0s`, `group_interval: 1m`, `repeat_interval: 1m`); without
    it, the route would inherit the 12 h `repeat_interval`
- One ping per minute with two Alertmanager replicas; only the very first was duplicated, right after the `helm
  upgrade` restarted both pods with empty notification logs.
- Test: Watchdog route set to `null` → healthchecks.io alerted on Discord after ~10 minutes, without the cluster
  involved; route restored, check back up.
- Planned shutdowns would trigger it too: pause the check first (it resumes by itself with the next ping). Shutdown
  playbook designed (pause via the healthchecks.io API from localhost, shut down the k3s VMs, wait for SSH to go
  away, shut down the Proxmox nodes as a new inventory group), not built yet.
- Lessons:
  - Only something outside the cluster can tell you the whole cluster is gone.
  - HA Alertmanager deduplicates through a shared notification log; right after a restart or a state change, an
    occasional duplicate is expected.
  - Settings with fixed options take the option as a plain string.

## 2026-11-28

- Created an SSH key for Ansible on the Proxmox nodes (`~/.ssh/intranet-pve`) and copied it to pve1–3
- Added a `proxmox` group to `ansible/inventory.yml` (pve1–3) with its own vars in
  `group_vars/proxmox/vars.yml`: root, the new key, `ansible_python_interpreter: /usr/bin/python3`
  - Lesson: hosts go under the group's `hosts:`; `children:` is only for nested groups
  - Lesson: setting the interpreter explicitly removes the discovery warning on `ansible -m ping`
- Grafana came up twice: the new pod hung on Multi-Attach because the old one still held the RWO
  volume; cleared once the old pod was gone
  - Lesson: RWO volumes allow one node at a time, so a replacement pod waits until the old
    attachment is released
- Started `ansible/playbooks/shutdown.yml`

## 2026-11-29

- Finished `ansible/playbooks/shutdown.yml`, four plays in order:
  1. shut down the k3s VMs (`community.general.shutdown`)
  2. on localhost, wait until port 22 on each VM is closed (`wait_for`, `state: stopped`)
  3. pause the healthchecks.io check over its API (`uri` POST, key and UUID in the vault)
  4. shut down the Proxmox nodes
  - The pause comes after the VMs are down, because the check resumes on the next ping: paused
    earlier, the next Watchdog ping would undo it
  - It comes before the Proxmox nodes: a failed play is visible in the playbook output, and the dead
    man's switch stays for unplanned outages only
  - Lesson: `community.general.shutdown` has no `timeout` option; `vars_files` is plural, and a value
    starting with `{{` has to be quoted as a whole
  - Lesson: the check's UUID is the one in the hc-ping.com URL; pausing needs a read-write API key
  - Tested: all VMs and nodes went down from one command, the check showed paused, no alert; after
    power-on the first Watchdog ping resumed it
- Added `k8s/longhorn/filesystem-trim.yml`: weekly `filesystem-trim` RecurringJob, Sundays 21:58 UTC,
  groups `default` and `backup-daily`
  - Manual trim of the Prometheus volume: actual size 10 GB → 6.86 GB
  - Lesson: the `default` group only applies to volumes with no recurring-job labels, so the labelled
    volumes (Grafana, Alertmanager) need their group on the job too
  - Lesson: trim only frees blocks in the live data; blocks held by snapshots stay used
  - Lesson: cron's third field is day of month, the fifth is day of week

## 2026-11-30

- Interface descriptions for all four devices with `cisco.ios.ios_interfaces` (`state: merged`), new
  playbook `ansible/playbooks/interfaces.yml`; data per device in `host_vars` (`interfaces`, and on the
  switches `unused_ports`)
  - Naming: `ROLE-PEER-PORT`, e.g. `PO1-SW2-G1/0/21`, `TRUNK-PVE1`, `P2P-R1-G0/1`, `OSPF-TRANSIT-SW2`;
    the Po1 members were renamed from `TRUNK-...` so an alert shows they are half of the port-channel
  - SVIs (Vlan10/20/30/99) and Loopback0 got descriptions too
  - Descriptions show up over SNMP as `ifAlias`, filling the Alias column on the SNMP dashboard
  - Lesson: `ios_interfaces` has no interface ranges, every port is its own entry; `interface range`
    via `ios_config` would never be idempotent, since IOS doesn't keep it in the running config
  - Lesson: `merged`, never `overridden`, which would reset every interface not in the list
  - Lesson: the routers have no `unused_ports`, so the task uses `interfaces + (unused_ports | default([]))`
  - Lesson: `{ }` in YAML is a flow mapping, the same dict as block style on one line
- Shut down unused ports: sw1 Gi1/0/3–19, 1/0/23; sw2 Gi1/0/2–20, 1/0/23; on both the uplinks
  (Gi1/1/1–2, Te1/1/3–4), Vlan1 and the OOB port Gi0/0, all with description `UNUSED`
  - Ran `--check -v` first and read the `commands` list per device, then backup, real run, `save.yml`;
    a second run gave `changed=0`
  - Management stays in-band; the console cable is the recovery path, so the OOB port isn't needed
  - Lesson: Gi0/0 is the OOB port on the 3650 but the WAN port on the 1921, so never exclude by
    `ifName` alone
- Noticed Po1 carries almost everything on one member (162 vs 6.7 kB/s on sw1): EtherChannel picks
  the link per flow with a hash, so a few large flows can land on the same member
- New PrometheusRule group `snmp-alerts` with `InterfaceNotUp`: `ifAdminStatus == 1 and
  ifOperStatus != 1` for 5m, critical, description with `ifName`, `ifAlias` and `target`
  - Renamed the CR from `longhorn-alerts` to `alerts`, since it now holds more than Longhorn; deleted
    the old CR so the Longhorn rules don't exist twice
  - Tested: `no shutdown` by hand on an unused port → Discord alert after 5 minutes; re-running
    `interfaces.yml` shut it again and the alert resolved, so the playbook also corrects drift
  - Lesson: `ifAlias`, `ifName` and `ifDescr` aren't metrics in snmp_exporter's `if_mib`, only labels
    on the other metrics; an interface without a description has no `ifAlias` label at all
  - Lesson: changing a description changes the label set, so it starts a new series; Grafana showed
    every port twice until the old series fell out of the time range
  - Lesson: `ifOperStatus` has more states than up/down (e.g. 7 = lowerLayerDown), so the rule uses
    `!= 1` and not `== 2`

## 2026-12-01

- Dropped Uptime Kuma from the plan: Alertmanager plus the dead man's switch already cover alerting, and its
  config lives in its own UI and SQLite, outside git. Service probes come in Phase 4 with blackbox_exporter
  (probes as YAML, alerts through the same Alertmanager), once there are services to probe.
- WAN description was set in two places (`group_vars/routers/interfaces.yml` and `host_vars/r1|r2.yml`); removed
  it from host_vars, so `edge.yml` owns the WAN port and `interfaces.yml` the rest
  - Lesson: one owner per setting, also within Ansible
- Docs for Phase 3: main README (stack, failover tests, automation, rebuild order, limitations), Longhorn README
  (settings, backups, recurring jobs, restore), monitoring README (Secrets, alerting, dead man's switch, alert
  rules); `topology.md` rows for in-band management and the port hardening
- Secrets stored in a password manager, readable without the laptop (checked from another device)
- Before going public:
  - gitleaks over the full history (82 commits) and the working folder: no leaks found
  - commit author: one name and email, fine to be public
  - only private addresses in the repo (lab ranges, home LAN, the ISP's CGNAT range)
- Phase 3 done: tag `phase3-operations`, repo made public, GitHub secret scanning and push protection on

## 2026-12-05

- Network healthcheck script (`scripts/healthcheck/`), Python with Netmiko and TextFSM, run from the laptop:
  - checks against an expected state: HSRP state and peer (sw1 Active, sw2 Standby), OSPF neighbours per device
    (FULL), Po1 (in use, 2 members, every member bundled), SSH reachability
  - devices read from `ansible/inventory.yml`, credentials from `NET_USER`/`NET_PASS`; exit code 0 = healthy,
    1 = a check failed, 2 = couldn't run
  - own venv with `paramiko<4` pinned (SHA-1 key exchange on IOS 15.7 / IOS-XE 16.12)
- Tested every FAIL branch, mostly with hand-written data fed into the check functions (OSPF neighbour in INIT,
  missing neighbour, Po1 member D, wrong member count, no HSRP groups); for real: wrong password (all four FAIL,
  summary still printed) and Vlan30 shut on sw2
  - The Vlan30 test raised no Prometheus alert (`InterfaceNotUp` only watches admin-up interfaces), but the
    healthcheck caught the lost HSRP peer (`unknown`)
- Still open: `enabled: true` for the used interfaces in host_vars, so `interfaces.yml` also brings an
  accidentally shut port back up
- Lessons:
  - Compare against what's expected, not against what was found: a missing neighbour or group isn't listed as down,
    it just isn't there
  - Keep the check logic separate from the connection, so it can be tested with made-up data
  - Exit codes make a script usable by other tools; separate "unhealthy" from "couldn't run"
  - `export`: a shell variable without it isn't passed to the programs the shell starts
