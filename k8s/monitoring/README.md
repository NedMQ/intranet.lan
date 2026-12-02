# Monitoring

kube-prometheus-stack in the `monitoring` namespace: Prometheus Operator, Prometheus, Alertmanager, Grafana,
node-exporter and kube-state-metrics. Release name `kps`, with `fullnameOverride: kps` for short resource names.
Next to it: snmp_exporter for the Cisco devices, alerts to Discord, and an external dead man's switch.

## Prerequisites

1. **k3s metrics endpoints.** k3s binds the controller-manager (10257), scheduler (10259), kube-proxy (10249) and
   etcd metrics (2381) to localhost. They are opened up in `ansible/group_vars/k3s_cluster/vars.yml`
   (`server_config_yaml`):
   - `kube-controller-manager-arg: bind-address=0.0.0.0`
   - `kube-scheduler-arg: bind-address=0.0.0.0`
   - `kube-proxy-arg: metrics-bind-address=0.0.0.0`
   - `etcd-expose-metrics: true`

   Check on a node:
   ```bash
   sudo ss -tlnp | grep -E ':10257|:10259|:10249|:2381'
   ```
2. **Longhorn** as the default StorageClass (Prometheus, Grafana and Alertmanager use Longhorn PVCs).
3. **A Discord webhook** for the alerts, and a **healthchecks.io check** (period 5 min, grace 5 min) with its own
   Discord integration, for the dead man's switch.

## Install

Three Secrets created by hand, never committed. Alertmanager mounts two of them, so its pods don't start until they
exist:

```bash
kubectl create namespace monitoring

read -rs GRAFANA_PW; echo
kubectl create secret generic grafana-admin -n monitoring \
  --from-literal=admin-user=<user> \
  --from-literal=admin-password="$GRAFANA_PW"
unset GRAFANA_PW

read -rs DISCORD_URL; echo
kubectl create secret generic alertmanager-discord -n monitoring --from-literal=webhook-url="$DISCORD_URL"
unset DISCORD_URL

read -rs WATCHDOG_URL; echo     # the check's ping URL, https://hc-ping.com/<uuid>
kubectl create secret generic alertmanager-watchdog -n monitoring --from-literal=webhook_url="$WATCHDOG_URL"
unset WATCHDOG_URL
```

Note the key names: `webhook-url` with a hyphen, `webhook_url` with an underscore. They have to match the paths in
`values.yml`.

Then the chart, the dashboards and the alert rules:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install kps prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --version 93.2.0 \
  --values k8s/monitoring/values.yml
kubectl apply -f k8s/monitoring/dashboards/
kubectl apply -f k8s/monitoring/alerts.yml
```

`values.yml` only holds the changes from the chart defaults. To see the defaults for this version:

```bash
helm show values prometheus-community/kube-prometheus-stack --version 93.2.0
```

Grafana is a subchart from an OCI registry; its version and source are listed under `dependencies` in
`helm show chart prometheus-community/kube-prometheus-stack --version 93.2.0`.

Always pass `--values` on `helm upgrade`; without it, Helm resets the release to the chart defaults.

## What `values.yml` changes

- **k3s control plane:** `endpoints` with the three node IPs for `kubeControllerManager`, `kubeScheduler`,
  `kubeProxy` and `kubeEtcd`. In k3s these components run inside the `k3s-server` process, so the chart's default
  pod selectors find nothing.
- **Prometheus:** 15 days retention, capped at 8 GiB, on a 10 Gi Longhorn volume. The `*SelectorNilUsesHelmValues`
  options are `false`, so Prometheus picks up ServiceMonitors and rules from other releases (e.g. Longhorn), not
  only its own. Not backed up.
- **Grafana:** admin login from the `grafana-admin` Secret, 1 Gi Longhorn volume, labelled for the daily backup
  (`persistence.extraPvcLabels`).
- **Alertmanager:** 2 replicas with hard pod anti-affinity, so they never share a node; 1 Gi Longhorn volume each,
  labelled for the daily backup (`volumeClaimTemplate.metadata.labels`); the two webhook Secrets mounted under
  `/etc/alertmanager/secrets/<name>/<key>`; the routing config, see [Alerting](#alerting).

The install prints `v1 Endpoints is deprecated` warnings for the four manual endpoint lists. They are harmless.

## Access

Nothing is exposed outside the cluster. From the laptop:

```bash
kubectl -n monitoring port-forward svc/kps-prometheus 9090:9090     # Status -> Targets
kubectl -n monitoring port-forward svc/kps-grafana 8080:80
kubectl -n monitoring port-forward svc/kps-alertmanager 9093:9093
```

These are plain HTTP; if the browser autocompletes `https://`, it fails with `SSL_ERROR_RX_RECORD_TOO_LONG`.

## Dashboards

Dashboards live in git as ConfigMaps in `dashboards/`. Grafana's sidecar loads every ConfigMap labelled
`grafana_dashboard: "1"`. Provisioned dashboards can't be saved from the UI.

To add or update one:

1. Build or edit the dashboard in Grafana, then copy the classic JSON from Settings -> JSON Model (not the v2
   resource export). Set `"id": null`; keep the `uid`.
2. Generate the ConfigMap and add the label:
   ```bash
   kubectl -n monitoring create configmap grafana-dashboard-<name> \
     --from-file=<name>.json=<file> --dry-run=client -o yaml \
     | kubectl label --local -f - grafana_dashboard=1 -o yaml > k8s/monitoring/dashboards/<name>.yml
   kubectl apply -f k8s/monitoring/dashboards/<name>.yml
   ```
3. Delete any hand-imported copy with the same `uid`.

Current dashboards:
- `longhorn.yml`: Longhorn Example v1.4.0 (grafana.com ID 17626), with the read IOPS panel's title corrected.
- `snmp.yml`: SNMP stats (grafana.com ID 11169), with the Kubernetes labels hidden.

## Longhorn metrics

Longhorn's ServiceMonitor is enabled in `k8s/longhorn/values.yml`. Longhorn's own NetworkPolicy on the manager
(port 9500, which also serves its unauthenticated API) only allows Longhorn components. Prometheus is added through
`networkPolicies.metricsScrapeSources`: one entry with both a `namespaceSelector` (`monitoring`) and a
`podSelector` (`prometheus: kps-prometheus`), so only that Prometheus is allowed.

## SNMP exporter

prometheus-snmp-exporter (chart 9.21.1, release `snmp`) polls the four Cisco devices over SNMPv3. The SNMPv3
passwords come from a Secret created by hand:

```bash
read -rs SNMP_AUTH; echo
read -rs SNMP_PRIV; echo
kubectl create secret generic snmp-exporter-auth -n monitoring \
  --from-literal=SNMP_AUTH_PASSWORD="$SNMP_AUTH" \
  --from-literal=SNMP_PRIV_PASSWORD="$SNMP_PRIV"
unset SNMP_AUTH SNMP_PRIV

helm install snmp prometheus-community/prometheus-snmp-exporter -n monitoring --version 9.21.1 \
  --values k8s/monitoring/snmp/values.yml
```

The device side (user, group, source ACL) is `ansible/playbooks/snmp.yml`. To test a single device:

```bash
kubectl -n monitoring port-forward svc/snmp-prometheus-snmp-exporter 9116:9116
# http://localhost:9116/snmp?target=10.255.255.12&module=if_mib&auth=network_v3_authpriv
```

The `if_mib` module puts `ifName`, `ifDescr` and `ifAlias` on every interface metric as **labels**; they aren't
metrics of their own. `ifAlias` is the interface description, set by `ansible/playbooks/interfaces.yml`. Changing a
description changes the label set, so the interface starts a new series and the old one stops.

## Alerting

Alertmanager (`alertmanager.config` in `values.yml`, based on the chart's default config with its inhibit rules):

| Route | Receiver | Where it goes |
|---|---|---|
| default | `Discord` | Discord webhook from `alertmanager-discord` (`webhook_url_file`), with resolved messages |
| `alertname = "Watchdog"` | `DeadmansSwitch` | healthchecks.io ping URL from `alertmanager-watchdog` (`url_file`), every minute |

Alerts are grouped by namespace and repeated every 12 hours while firing. The Watchdog route has its own timing
(`group_wait: 0s`, `group_interval` and `repeat_interval` 1 minute); without it, it would inherit the 12 hours.

### Dead man's switch

`Watchdog` always fires. As long as Prometheus evaluates rules and Alertmanager sends notifications, healthchecks.io
gets a ping every minute. If the pings stop (cluster down, Prometheus or Alertmanager broken, network down),
healthchecks.io alerts through its own Discord integration after period plus grace, ~10 minutes. With two
Alertmanager replicas, an occasional duplicate ping right after a restart is expected.

Planned shutdowns: `ansible/playbooks/shutdown.yml` pauses the check through the healthchecks.io API after the VMs
are off (API key and check UUID in the k3s_cluster vault). A paused check resumes by itself with the first ping
after power-on.

### Testing

- A test PrometheusRule with `expr: vector(1)` and `for: 1m` tests the whole chain (rule → Prometheus →
  Alertmanager → Discord). Delete it afterwards.
- Dead man's switch: point the Watchdog route at the `null` receiver; healthchecks.io should alert after ~10 minutes.
- An alert on a target that disappears needs care: `up == 0` only matches a target that exists and is down. Scaling a
  Deployment to 0 removes the target instead, and nothing fires.

## Alert rules

Besides the chart's default rules, `alerts.yml` holds one PrometheusRule (`alerts`) with three groups:

| Group | Alert | Fires when |
|---|---|---|
| `snmp-alerts` | `InterfaceNotUp` (critical) | An interface is admin up but not oper up, for 5 min |
| `longhorn-backups` | `LonghornBackupOverdue` (warning) | A labelled volume has had no backup for 26 hours, for 30 min |
| `longhorn-rules` | Longhorn's example rules | Volume degraded/faulted, node or disk storage over 70%, Longhorn node down, CPU pressure |

`InterfaceNotUp` (`ifAdminStatus == 1 and ifOperStatus != 1`) only works because the network side is clean: every
unused port, Vlan1 and the switches' OOB port (Gi0/0) are shut down by `interfaces.yml`, so only ports that should
be up are admin up. A new port only needs an entry in the host's `interfaces`; no change to the rule. It uses
`!= 1` because `ifOperStatus` has more states than up/down (e.g. 7 = lowerLayerDown). The description shows
`ifName`, `ifAlias` and `target`, so the message names the link.

Not included on purpose: Longhorn's `LonghornVolumeActualSpaceUsedWarning`. Longhorn's "actual size" counts snapshot
data and untrimmed blocks, so it fired for Prometheus while its filesystem was ~60% full.
`KubePersistentVolumeFillingUp` and `LonghornDiskStorageWarning` cover the real risks.

## Upgrade

```bash
diff <(helm show values prometheus-community/kube-prometheus-stack --version 93.2.0) \
     <(helm show values prometheus-community/kube-prometheus-stack --version <new>)
helm upgrade kps prometheus-community/kube-prometheus-stack -n monitoring --version <new> \
  --values k8s/monitoring/values.yml
```

Major chart versions can need CRD updates first; check the chart's upgrade notes.

## Known limitations

- kube-proxy (10249) and etcd (2381) metrics are plain HTTP without authentication and reachable from VLAN 20.
  An ACL between the VLANs is planned once VLAN 30 has clients.
- Prometheus runs as one replica. After a node failure it is force-deleted and restarts elsewhere
  (`nodeDownPodDeletionPolicy` in Longhorn), so metrics have a gap. If it doesn't come back within ~10 minutes,
  the dead man's switch alerts.
- A failed node produces many alerts (about 60 in the failover test): many default rules report the same failure
  from different angles. Inhibit rules keyed on `KubeNodeUnreachable` are planned.
- SNMPv3 authentication is HMAC-SHA1; these IOS versions don't offer SHA-2.
