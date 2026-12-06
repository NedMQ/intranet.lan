# Network healthcheck

A Python script that logs into the four Cisco devices over SSH and checks that the network is not only up, but
redundant: HSRP, OSPF and the LACP port-channel are compared against the expected state. Run it on demand, for
example before and after a change.

Built with Netmiko (SSH) and TextFSM (the `ntc_templates` parsers that turn `show` output into structured data).

## What it checks

| Check | Command | Devices | FAIL when |
|---|---|---|---|
| HSRP state | `show standby brief` | sw1, sw2 | A group is not in the expected state (sw1 Active, sw2 Standby) |
| HSRP peer | `show standby brief` | sw1, sw2 | A group has no standby/active peer (`unknown`): the gateway still works, the redundancy is gone |
| OSPF | `show ip ospf neighbor` | all four | An expected neighbour is missing, or not `FULL` |
| LACP | `show etherchannel summary` | sw1, sw2 | Po1 is missing or not in use, has the wrong number of members, or a member is not bundled (`P`) |
| Reachability | SSH login | all four | The device times out or rejects the login |

The expected state is at the top of `healthcheck.py` (`expected_hsrp`, `expected_ospf`, `expected_lacp`). A check
only runs on devices that have an entry there. Missing neighbours and members are checked from the expected list,
not from the device output: a neighbour that is gone doesn't show up as "down", it just isn't listed.

Devices and their addresses come from `ansible/inventory.yml` (`network` group), so Ansible and the healthcheck
use one list.

## Setup

Run from the Ansible control machine (the MGMT VLAN; the devices' VTY ACLs allow it).

```bash
cd scripts/healthcheck
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` pins `paramiko<4`: paramiko 4 dropped the SHA-1 key exchange that IOS 15.7 / IOS-XE 16.12 need
(the same reason as in `ansible/requirements.txt`).

## Usage

Credentials come from environment variables, never from the code:

```bash
export NET_USER=<user>
read -rs NET_PASS; export NET_PASS
python healthcheck.py; echo "exit: $?"
```

| Exit code | Meaning |
|---|---|
| 0 | All checks OK |
| 1 | At least one check failed (or a device couldn't be reached) |
| 2 | Couldn't run: `NET_USER` / `NET_PASS` not set |

The exit code makes it usable from other tools: cron, CI, or an Ansible task after a change.

## Example output

Healthy:

```
OK r1 OSPF neighbor 10.255.255.11: FULL
OK r2 OSPF neighbor 10.255.255.12: FULL
OK sw1 Vl10: Active
OK sw1 Vl10: peer is 10.10.10.3
...
OK sw2 OSPF neighbor 10.255.255.11: FULL
OK sw2 Po1 is SU
20 checks 20 OK 0 FAILED
```

Vlan30's SVI shut on sw2 (gateway still up on sw1, no standby left):

```
OK sw1 Vl30: Active
FAIL sw1 Vl30: BAD PEER! Return was unknown
```

A Po1 member down (bundle still up on the other link):

```
FAIL sw1 Po1 interface Gi1/0/22 is D
```

## Why next to Prometheus

Prometheus and the SNMP alerts watch continuously; this answers "is the network healthy right now" on demand and
checks protocol state, not just interfaces. Example from testing: a `shutdown` on sw2's Vlan30 SVI raised no alert,
because `InterfaceNotUp` only watches interfaces that are admin up, but the healthcheck caught the lost HSRP peer.

## Testing

Every FAIL branch was tested, most without touching the network: the check functions only take parsed data, so
hand-written output can be fed in (an OSPF neighbour in `INIT`, a Po1 member with flag `D`, an expected neighbour
that doesn't exist, a wrong member count). Real tests: Vlan30 shut on sw2 (lost HSRP peer), wrong password (all four
devices FAIL, summary still printed).

## Limitations and ideas

- The expected state is a second copy of what the Ansible `host_vars` already say (e.g. HSRP priorities); reading it
  from there would keep one source.
- Devices are checked one after another; Netmiko can run them in parallel with threads.
- No interface error/drop checks yet.
