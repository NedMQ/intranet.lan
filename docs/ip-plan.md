# IP and VLAN plan

## VLANs

| VLAN | Name | Subnet | Gateway (HSRP VIP) | SW1 | SW2 | Purpose |
|---|---|---|---|---|---|---|
| 10 | MGMT | 10.10.10.0/24 | 10.10.10.1 | .2 | .3 | Proxmox hosts, device management, Ansible host |
| 20 | SERVERS | 10.10.20.0/24 | 10.10.20.1 | .2 | .3 | k8s VMs, DCs, mail, MetalLB pool |
| 30 | USERS | 10.10.30.0/24 | 10.10.30.1 | .2 | .3 | Clients (DHCP) |
| 99 | TRANSIT | 10.10.99.0/29 | - | .2 | .3 | OSPF between switches |
| 999 | UNUSED | - | - | - | - | Native VLAN on trunks |

HSRP: SW1 active (priority 110, preempt), SW2 standby (priority 100).

## Point-to-point links

| Link | Subnet | Addresses |
|---|---|---|
| R1 Gi0/1 - SW1 Gi1/0/24 | 10.255.0.0/30 | R1 .1, SW1 .2 |
| R2 Gi0/1 - SW2 Gi1/0/24 | 10.255.0.4/30 | R2 .5, SW2 .6 |

## Loopbacks (management + OSPF router-ID)

| Device | Loopback0 |
|---|---|
| R1 | 10.255.255.1/32 |
| R2 | 10.255.255.2/32 |
| SW1 | 10.255.255.11/32 |
| SW2 | 10.255.255.12/32 |

## VLAN 10 - management hosts

| Host | IP |
|---|---|
| HSRP VIP | 10.10.10.1 |
| SW1 SVI | 10.10.10.2 |
| SW2 SVI | 10.10.10.3 |
| Node 1 (Proxmox) | 10.10.10.11 |
| Node 2 (Proxmox) | 10.10.10.12 |
| Node 3 (Proxmox) | 10.10.10.13 |
| Ansible / management box | 10.10.10.20 |
| Laptop (static, bootstrap) | 10.10.10.50 |

## VLAN 20 - servers

| Range | Use |
|---|---|
| .1-.3 | Gateway, SW1, SW2 |
| .10 | Kubernetes API VIP (kube-vip) |
| .11-.13 | k8s node VMs |
| .21-.22 | Domain controllers |
| .31 | Mail server |
| .200-.250 | MetalLB load balancer pool (.200 = Traefik ingress) |

## VLAN 30 - users

| Range | Use |
|---|---|
| .1-.3 | Gateway, SW1, SW2 |
| .100-.199 | DHCP pool |

## WAN (home network)

| Host | IP |
|---|---|
| Home router (gateway) | 192.168.0.1 |
| R1 Gi0/0 | 192.168.0.11 |
| R2 Gi0/0 | 192.168.0.12 |
| Home router DHCP pool | .100 and up |

## Kubernetes internal networks (k3s defaults)

| Network | Use |
|---|---|
| 10.42.0.0/16 | Pod network |
| 10.43.0.0/16 | Service (ClusterIP) network |

## Internal DNS

- Zone: `intranet.home.arpa` (moves to AD-integrated DNS in phase 4)
