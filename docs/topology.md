# Topology and design decisions

## Physical layout

```
                 Home router (internet)
                          |
                   [TP-Link LS1005G]
                  |                 |
             [R1 - 1921]       [R2 - 1921]        edge: NAT, default route, OSPF
                  |                 |
             [SW1 - 3650] ===== [SW2 - 3650]      core: VLANs, SVIs, HSRP, OSPF
               |      |      Po1     |
            Node 1  Node 2         Node 3         Proxmox VE cluster
```

- Node 1 and Node 2 connect to SW1, Node 3 to SW2, so losing either switch still leaves at least one node reachable.
- Later: a USB 2.5GbE NIC per node, cross-connected to the other switch.

## Design decisions

| Decision | Reason |
|---|---|
| Inter-VLAN routing on the 3650s, not the 1921s | 3650 routes in hardware at line rate; the 1921 forwards in software and would bottleneck east-west traffic. |
| 1921s only as internet edge (NAT + default route) | Matches their strengths; two routers give a redundant exit. |
| OSPF between switches and routers | Both routers inject a default route; R1 preferred (better metric), R2 takes over on failure. |
| HSRP for gateways (.1 virtual, .2 SW1, .3 SW2) | First-hop redundancy: hosts keep their gateway if a switch dies. |
| Two separate switches, not stacked | Demonstrates HSRP and port-channel design; a stack would hide those. |
| LACP port-channel (Po1) between switches | Redundant, aggregated inter-switch trunk. |
| Active-backup bonds on nodes (once 2nd NIC added) | Switches are not stacked, so no cross-switch LACP is possible. |
| Native VLAN 999 (unused) on trunks | Avoids untagged traffic landing in a real VLAN. |
| Three nodes | etcd and Proxmox quorum: 3 is the smallest cluster that survives one node failure. |
| Static management routes kept until OSPF was proven (removed 2026-10-21) | Prevents locking the Ansible host out during network changes. |
| Local storage per node, no Proxmox HA | HA comes from k3s (3 VMs on 3 nodes) and Longhorn replication; shared storage would add a single point of failure. |
| k3s instead of kubeadm | Lighter on RAM for the services still to come; skills transfer 1:1. |
| Three k3s servers with embedded etcd, no agents | etcd quorum survives one failed node. |
| MetalLB (L2) for services, kube-vip for the API VIP | Dedicated IPs from VLAN 20 instead of node IPs; the same ARP-based VIP pattern as HSRP. ServiceLB disabled. |
| Management access only from the MGMT VLAN (no jump host, no inbound from the home LAN) | Nothing to attack from the home network; the laptop on SW1 Gi1/0/20 is the management box. Remote access later via WireGuard. |
| Longhorn with 2 replicas on a dedicated disk per VM | The cluster survives one node failure (etcd), so a third copy only costs space; a separate disk keeps a full Longhorn disk from affecting the OS. |
| 6 GB RAM per k3s VM | Room for the monitoring stack next to k3s, etcd and Longhorn, while leaving space on each 16 GB host for a further VM. |
| kube-prometheus-stack via Helm, everything internal (port-forward only) | One chart for Prometheus, Grafana, Alertmanager and the exporters; Grafana and the Longhorn UI have no exposure until an authenticated ingress exists. |
| Longhorn's manager NetworkPolicy kept, Prometheus allowed explicitly | Port 9500 also serves Longhorn's unauthenticated API; only Longhorn components and the one Prometheus instance may reach it. |
| Backups: Longhorn and etcd to S3 (Backblaze B2, EU), Prometheus excluded; PBS later for the DCs | Offsite copy of what git can't rebuild; metrics are low-value and too big for the free tier; whole-VM backups only for pets. |
| External dead man's switch (healthchecks.io) for the Watchdog alert | The monitoring stack can't report its own failure; only something outside the lab notices when everything is down. |
| Longhorn force-deletes pods on a down node | Otherwise StatefulSets with Longhorn volumes (Prometheus, Alertmanager) stay stuck until the node returns, and alerting can go blind exactly when it's needed. |
| Management in-band (MGMT VLAN, loopbacks), console cable as recovery path, OOB ports (Gi0/0) shut down | A separate OOB network would need its own switch and host for a single management laptop; the console works without any config, even when a change locks out SSH. An unused OOB port left admin up would also trip the interface alert. |
| Unused switch ports and Vlan1 shut down, every used port described (`ROLE-PEER-PORT`) | Nothing can be plugged in unnoticed. Only ports that should be up are admin up, so one generic "admin up, oper down" alert covers all of them, and the description names the link in alerts and dashboards. |
