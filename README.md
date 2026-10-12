# Intranet lab

A small but realistic company intranet built on real hardware: a redundant Cisco network, a three-node Proxmox cluster running Kubernetes, and enterprise services on top. Everything is automated with Ansible (and Terraform for VMs) and lives in this repo.

## Hardware

| Device | Model | Role |
|---|---|---|
| R1, R2 | Cisco 1921 | Internet edge, NAT, OSPF |
| SW1, SW2 | Cisco Catalyst 3650-24 | Core: VLANs, inter-VLAN routing, HSRP, OSPF |
| Node 1-3 | HP EliteDesk 800 G4 Mini (i5-8500T, 16GB, 256GB NVMe) | Proxmox VE cluster |

## Phases

- [ ] **Phase 1 - Network:** VLANs, port-channel, SVIs + HSRP, OSPF, NAT. Automated with Ansible.
- [ ] **Phase 2 - Cluster:** Proxmox cluster, VMs via Terraform, k3s via Ansible, MetalLB + ingress, first service.
- [ ] **Phase 3 - Operations:** Prometheus/Grafana (incl. SNMP from network gear), Uptime Kuma, Longhorn, failover demo.
- [ ] **Phase 4 - Identity:** AD domain controllers, SSO, RADIUS for network device logins.
- [ ] **Phase 5 - Extras:** mail, GitOps, file shares, VPN.

## Docs

- [Topology and design decisions](docs/topology.md)
- [IP and VLAN plan](docs/ip-plan.md)
- [Cabling](docs/cabling.md)
- [Build log](docs/log.md)

## Repo layout

```
bootstrap/   hand-pasted minimal configs per device
ansible/     inventory, group_vars, roles, playbooks
terraform/   Proxmox VM definitions (phase 2)
k8s/         Kubernetes manifests (phase 2+)
docs/        design, plans, build log
```
