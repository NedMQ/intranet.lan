# Intranet lab

A small but realistic company intranet built on real hardware: a redundant Cisco network, a three-node Proxmox
cluster running highly available Kubernetes (k3s), and enterprise services on top. Network config, VMs, the
Kubernetes install, storage, monitoring and backups are automated with Ansible, Terraform, Helm and Kubernetes
manifests; versions, values and all design decisions live in this repo.

```
                 Home router (internet, CGNAT)
                          |
                   [TP-Link LS1005G]
                  |                 |
             [R1 - 1921]       [R2 - 1921]        edge: NAT, default route, OSPF
                  |                 |
             [SW1 - 3650] ===== [SW2 - 3650]      core: VLANs, SVIs, HSRP, OSPF
               |      |      Po1     |
            Node 1  Node 2         Node 3         Proxmox VE cluster -> 3 k3s VMs
```

## Hardware

| Device | Model | Role |
|---|---|---|
| R1, R2 | Cisco 1921 | Internet edge, NAT, OSPF |
| SW1, SW2 | Cisco Catalyst 3650-24TD | Core: VLANs, inter-VLAN routing, HSRP, OSPF |
| Node 1-3 | HP EliteDesk 800 G4 Mini (i5-8500T, 16GB, 256GB NVMe) | Proxmox VE cluster |
| Home switch | TP-Link LS1005G | Unmanaged, connects both routers to the home router |

## Stack

| Layer | Tooling |
|---|---|
| Network | Ansible (cisco.ios resource modules), IOS 15.7 / IOS-XE 16.12 |
| Virtualisation | Proxmox VE 9, 3-node cluster |
| VMs | Terraform 1.17 with the bpg/proxmox provider, Ubuntu 24.04 cloud image, cloud-init |
| Kubernetes | k3s v1.36 (3 servers, embedded etcd) via k3s-io/k3s-ansible |
| Load balancing | kube-vip (API VIP), MetalLB L2 (services), Traefik (ingress) |
| Storage | Longhorn 1.13 (2 replicas, dedicated 50 GB disk per VM) |
| Monitoring | kube-prometheus-stack 93.2 (Prometheus, Grafana, Alertmanager), snmp_exporter (SNMPv3 from the Cisco gear) |
| Alerting | Alertmanager to Discord, external dead man's switch (healthchecks.io) |
| Backups | Longhorn volumes and etcd snapshots to S3 (Backblaze B2, EU region) |
| Scripting | Python 3 with Netmiko and TextFSM (network healthcheck) |

## Phases

- [x] **Phase 1 - Network:** VLANs, LACP port-channel, SVIs + HSRP, OSPF, NAT, edge ACLs, VTY hardening. Automated
  with Ansible. (tag: `phase1-network`)
- [x] **Phase 2 - Platform:** Proxmox cluster, k3s VMs via Terraform, k3s HA via Ansible, kube-vip API VIP,
  MetalLB + Traefik ingress. (tag: `phase2-platform`)
- [x] **Phase 3 - Operations:** Longhorn storage, Prometheus/Grafana/Alertmanager incl. SNMPv3 from the network gear,
  Discord alerts and a dead man's switch, offsite backups with a tested restore, node failover test, interface
  descriptions and unused ports shut down, shutdown playbook. (tag: `phase3-operations`)
- [ ] **Phase 4 - Identity:** AD domain controllers, SSO, RADIUS for network device logins, service probes
  (blackbox_exporter), whole-VM backups (PBS) for the DCs.
- [ ] **Phase 5 - Extras:** mail, GitOps, file shares, remote access VPN (WireGuard via a VPS, since the ISP uses CGNAT).

## Tested failover

| Test | Method | Result |
|---|---|---|
| Inter-switch link (Po1) | Continuous ping, shut one member link | 0 packets lost |
| Gateway (HSRP) | Continuous ping to the VIP, lower SW1's priority | 0 lost, SW1 preempts back |
| Internet exit (OSPF default) | Continuous ping to 8.8.8.8, shut R1's WAN interface | 2 lost, traffic moves to R2 |
| Proxmox quorum | Shut down nodes one at a time | 2/3 quorate; 1/3 blocks cluster config (read-only) |
| Kubernetes API VIP (kube-vip) | Clean shutdown of the VIP holder | 1 failed request (~1-2 s) |
| MetalLB service | Clean shutdown of the announcing node | Intermittent errors until the node is detected as failed |
| k3s node | k3s-3 stopped in Proxmox for 50 minutes | API on 2/3 etcd members, DNS on the second CoreDNS replica, all Longhorn volumes healthy on two nodes; alerts in Discord after 6-21 min, most resolved within 2 min of the restart |
| Cisco interface | `no shutdown` on an unused port (admin up, no link) | `InterfaceNotUp` in Discord after 5 min; the next `interfaces.yml` run shut it again and the alert resolved |
| Whole monitoring stack | Watchdog alert routed to `null` | healthchecks.io alerted on Discord after ~10 min, with the cluster not involved |
| Backup restore | Grafana volume restored from B2 into a new volume | Data and file ownership intact |
| Planned shutdown | `shutdown.yml` | All VMs and nodes off, dead man's switch paused, no alert; resumed by itself after power-on |

Details for each test are in the [build log](docs/log.md).

## What's automated and what isn't

| Step | How |
|---|---|
| Device bootstrap (mgmt IP, SSH, loopback) | Hand-pasted, see `bootstrap/` |
| All further Cisco config (incl. SNMPv3, interface descriptions, unused ports shut) | Ansible playbooks |
| Proxmox install, cluster join, users and API token | By hand (GUI/CLI), documented in the build log |
| k3s VMs, their Longhorn disks and the cloud image | Terraform |
| k3s install (incl. metrics endpoints and etcd snapshots to S3) | Ansible (k3s-ansible collection) |
| Longhorn node prerequisites | Ansible (`longhorn_prereqs.yml`) |
| kube-vip, MetalLB, Longhorn, kube-prometheus-stack, snmp_exporter | kubectl / Helm, manifests and values in `k8s/` |
| Backup jobs, alert rules, Grafana dashboards | Kubernetes manifests in `k8s/` |
| Kubernetes Secrets (Grafana, SNMP, Discord, dead man's switch, B2) | By hand, commands in the component READMEs; values never in git |
| B2 bucket and keys, healthchecks.io check | By hand |
| Shutting the lab down | Ansible (`shutdown.yml`) |
| Network health check (HSRP, OSPF, LACP, reachability) | Python script, `scripts/healthcheck/` |

## Usage

Requirements on the control machine: Ansible (installed with pipx), Terraform, kubectl, Helm, Python 3 (for the healthcheck).

```bash
# Ansible dependencies (paramiko<4 for the SHA-1 kex on the Cisco gear, netaddr for k3s-ansible)
pipx runpip ansible install -r ansible/requirements.txt
ansible-galaxy collection install -r ansible/collections/requirements.yml
```

Rough order to rebuild everything:

1. Paste the bootstrap config on each device (`bootstrap/`, fill in the placeholders).
2. Run the network playbooks from `ansible/` (vault password required), then `save.yml` and `backup.yml`.
3. Install Proxmox on the nodes, create the cluster and the Terraform API token.
4. `cd terraform && cp example.tfvars terraform.tfvars`, fill in the token, then `terraform init && terraform apply`.
5. `longhorn_prereqs.yml`, then k3s with the k3s-ansible playbook (installs and upgrades only, one node at a time, see
   limitations).
6. Apply kube-vip and MetalLB from `k8s/` (see `k8s/metallb/README.md`).
7. Longhorn, including the backup target and jobs (`k8s/longhorn/README.md`).
8. Monitoring, SNMP exporter and alerting (`k8s/monitoring/README.md`).
9. Restore the Longhorn volumes from B2 where needed. etcd snapshots are in the same bucket (restore not tested yet).

To switch the whole lab off (pauses the dead man's switch so the shutdown doesn't alert):

```bash
cd ansible && ansible-playbook playbooks/shutdown.yml -J
```

To check that the network is healthy and redundant (HSRP, OSPF, LACP), e.g. before and after a change(setup and credentials: see its [README](scripts/healthcheck/README.md)):

```bash
cd scripts/healthcheck && source .venv/bin/activate && python healthcheck.py
```

Secrets (vault password, `terraform.tfvars`, kubeconfig, Terraform state, the values of the hand-made Kubernetes
Secrets) are never committed.

## Known limitations

- The Cisco devices run EOL IOS versions that only offer SHA-1 key exchange; legacy algorithms are enabled for the lab
  IPs only (`tools/ssh_config`, paramiko<4). SNMPv3 authentication is HMAC-SHA1 for the same reason.
- Both internet exits go to the same home router and ISP. Failover only reacts to the WAN interface going down; IP SLA
  tracking is planned.
- Node 1 and Node 2 both hang off SW1, so losing SW1 isolates two of three nodes: Proxmox and etcd lose quorum. A
  second NIC per node, cross-connected to the other switch, is planned.
- k3s-ansible restarts k3s on every run, so it's only used for installs and upgrades, one node at a time.
- Prometheus runs as a single replica; after a node failure it restarts on another node, with a gap in the metrics.
- The ISP uses CGNAT, so no inbound remote access is possible without a relay (planned for Phase 5).
- Management access only from the MGMT VLAN (laptop on SW1); nothing in the lab is reachable from the home LAN. The
  console cable is the recovery path; the switches' OOB ports are shut down.

## Docs

- [Topology and design decisions](docs/topology.md)
- [IP and VLAN plan](docs/ip-plan.md)
- [Cabling and device inventory](docs/cabling.md)
- [Build log](docs/log.md)
- Components: [MetalLB](k8s/metallb/README.md), [Longhorn](k8s/longhorn/README.md),
  [Monitoring](k8s/monitoring/README.md), [Network healthcheck](scripts/healthcheck/README.md)

## Repo layout

```
bootstrap/   hand-pasted minimal configs per device
ansible/     inventory, group_vars, host_vars, playbooks, Python and collection requirements
terraform/   Proxmox VMs and cloud image (bpg/proxmox)
k8s/         kube-vip, MetalLB, Longhorn and monitoring: manifests and Helm values
scripts/     Python tools, e.g. the network healthcheck (Netmiko)
tools/       SSH client config for the legacy Cisco algorithms
docs/        design, plans, cabling, build log
```
