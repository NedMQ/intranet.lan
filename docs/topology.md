# Topology and design decisions

## Physical layout

```
                 Home router (internet)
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
| Static management routes kept until OSPF is proven | Prevents locking the Ansible host out during network changes. |

## To verify before building

- [ ] 3650 license level (LAN Base / IP Base / IP Services) - affects routing features.
- [ ] IOS / IOS-XE versions on all four devices.
- [ ] 1921 SSH algorithm support with Ansible (may need paramiko / legacy algorithms).
