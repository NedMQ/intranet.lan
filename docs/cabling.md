# Cabling

| # | From | Port | To | Port | Mode | Notes |
|---|---|---|---|---|---|---|
| 1 | Home router | LAN | R1 | Gi0/0 | Routed (WAN) | |
| 2 | Home router | LAN | R2 | Gi0/0 | Routed (WAN) | |
| 3 | R1 | Gi0/1 | SW1 | Gi1/0/24 | Routed p2p | 10.255.0.0/30 |
| 4 | R2 | Gi0/1 | SW2 | Gi1/0/24 | Routed p2p | 10.255.0.4/30 |
| 5 | SW1 | Gi1/0/21 | SW2 | Gi1/0/21 | Trunk, Po1 | LACP |
| 6 | SW1 | Gi1/0/22 | SW2 | Gi1/0/22 | Trunk, Po1 | LACP |
| 7 | SW1 | Gi1/0/1 | Node 1 | NIC1 | Trunk 10,20,30 | |
| 8 | SW1 | Gi1/0/2 | Node 2 | NIC1 | Trunk 10,20,30 | |
| 9 | SW2 | Gi1/0/1 | Node 3 | NIC1 | Trunk 10,20,30 | |
| 10 | SW1 | Gi1/0/20 | Laptop | - | Access VLAN 10 | Bootstrap / break-glass |

## Planned (second NIC per node)

| # | From | Port | To | Port | Mode |
|---|---|---|---|---|---|
| 11 | SW2 | Gi1/0/2 | Node 1 | NIC2 (USB) | Trunk, active-backup bond |
| 12 | SW2 | Gi1/0/3 | Node 2 | NIC2 (USB) | Trunk, active-backup bond |
| 13 | SW1 | Gi1/0/3 | Node 3 | NIC2 (USB) | Trunk, active-backup bond |

## Power

Single outlet / power strip for now (~300-450 W worst case). UPS planned.

## Device inventory

| Device | Model | Serial | IOS / firmware | License | Notes |
|---|---|---|---|---|
| R1 | CISCO1921/K9 | FGL200326TM | 15.7(3)M | | |
| R2 | CISCO1921/K9 | FCZ17296290 | 15.7(3)M | | |
| SW1 | WS-C3650-24TD | FDO1918E15V | 16.12.05b | | |
| SW2 | WS-C3650-24TD | FDO1936E0EH | 16.12.05b | | |
| Node 1 | | | - | |
| Node 2 | | | - | |
| Node 3 | | | - | |
