# Intranet lab

A small but realistic company intranet built on real hardware: a redundant Cisco network, a three-node Proxmox
cluster running highly available Kubernetes (k3s), and enterprise services on top. Network config, VMs and the
Kubernetes install are automated with Ansible and Terraform; manifests, Helm versions and all design decisions live
in this repo.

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

## Phases

- [x] **Phase 1 - Network:** VLANs, LACP port-channel, SVIs + HSRP, OSPF, NAT, edge ACLs, VTY hardening. Automated
  with Ansible. (tag: `phase1-network`)
- [x] **Phase 2 - Platform:** Proxmox cluster, k3s VMs via Terraform, k3s HA via Ansible, kube-vip API VIP,
  MetalLB + Traefik ingress. (tag: `phase2-platform`)
- [ ] **Phase 3 - Operations:** Longhorn, Prometheus/Grafana (incl. SNMP from network gear), Uptime Kuma, first
  services, full failover demo.
- [ ] **Phase 4 - Identity:** AD domain controllers, SSO, RADIUS for network device logins.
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

Details for each test are in the [build log](docs/log.md).

## What's automated and what isn't

| Step | How |
|---|---|
| Device bootstrap (mgmt IP, SSH, loopback) | Hand-pasted, see `bootstrap/` |
| All further Cisco config | Ansible playbooks |
| Proxmox install, cluster join, users and API token | By hand (GUI/CLI), documented in the build log |
| k3s VMs and cloud image | Terraform |
| k3s install | Ansible (k3s-ansible collection) |
| kube-vip, MetalLB | kubectl / Helm, manifests in `k8s/` |

## Usage

Requirements on the control machine: Ansible (installed with pipx), Terraform, kubectl, Helm.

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
5. Install k3s with the k3s-ansible playbook (installs and upgrades only, one node at a time, see limitations).
6. Apply kube-vip and MetalLB from `k8s/` (see `k8s/metallb/README.md`).

Secrets (vault password, `terraform.tfvars`, kubeconfig, Terraform state) are never committed.

## Known limitations

- The Cisco devices run EOL IOS versions that only offer SHA-1 key exchange; legacy algorithms are enabled for the lab
  IPs only (`tools/ssh_config`, paramiko<4).
- Both internet exits go to the same home router and ISP. Failover only reacts to the WAN interface going down; IP SLA
  tracking is planned.
- k3s-ansible restarts k3s on every run, so it's only used for installs and upgrades, one node at a time.
- The ISP uses CGNAT, so no inbound remote access is possible without a relay (planned for Phase 5).
- Management access only from the MGMT VLAN (laptop on SW1); nothing in the lab is reachable from the home LAN.

## Docs

- [Topology and design decisions](docs/topology.md)
- [IP and VLAN plan](docs/ip-plan.md)
- [Cabling and device inventory](docs/cabling.md)
- [Build log](docs/log.md)

## Repo layout

```
bootstrap/   hand-pasted minimal configs per device
ansible/     inventory, group_vars, host_vars, playbooks, Python and collection requirements
terraform/   Proxmox VMs and cloud image (bpg/proxmox)
k8s/         kube-vip and MetalLB manifests
tools/       SSH client config for the legacy Cisco algorithms
docs/        design, plans, cabling, build log
```
