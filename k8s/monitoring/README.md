# Monitoring

kube-prometheus-stack in the `monitoring` namespace: Prometheus Operator, Prometheus, Alertmanager, Grafana,
node-exporter and kube-state-metrics. Release name `kps`, with `fullnameOverride: kps` for short resource names.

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

## Install

The Grafana admin login comes from a Secret that is created by hand and never committed:

```bash
kubectl create namespace monitoring
read -rs GRAFANA_PW
kubectl create secret generic grafana-admin -n monitoring \
  --from-literal=admin-user=<user> \
  --from-literal=admin-password="$GRAFANA_PW"
unset GRAFANA_PW
```

Then the chart:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install kps prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --version 93.2.0 \
  --values k8s/monitoring/values.yml
kubectl apply -f k8s/monitoring/dashboards/
```

`values.yml` only holds the changes from the chart defaults. To see the defaults for this version:

```bash
helm show values prometheus-community/kube-prometheus-stack --version 93.2.0
```

Grafana is a subchart from an OCI registry; its version and source are listed under `dependencies` in
`helm show chart prometheus-community/kube-prometheus-stack --version 93.2.0`.

## What `values.yml` changes

- **k3s control plane:** `endpoints` with the three node IPs for `kubeControllerManager`, `kubeScheduler`,
  `kubeProxy` and `kubeEtcd`. In k3s these components run inside the `k3s-server` process, so the chart's default
  pod selectors find nothing.
- **Prometheus:** 15 days retention, capped at 8 GiB, on a 10 Gi Longhorn volume. The `*SelectorNilUsesHelmValues`
  options are `false`, so Prometheus picks up ServiceMonitors from other releases (e.g. Longhorn), not only its own.
- **Grafana:** admin login from the `grafana-admin` Secret, 1 Gi Longhorn volume.
- **Alertmanager:** 1 Gi Longhorn volume.

The install prints `v1 Endpoints is deprecated` warnings for the four manual endpoint lists. They are harmless.

## Access

Nothing is exposed outside the cluster. From the laptop:

```bash
kubectl -n monitoring port-forward svc/kps-prometheus 9090:9090     # Status -> Targets
kubectl -n monitoring port-forward svc/kps-grafana 8080:80
kubectl -n monitoring port-forward svc/kps-alertmanager 9093:9093
```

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

## Alerting

Alertmanager sends to Discord. The webhook URL is a Secret created by hand:

```bash
read -rs DISCORD_URL; echo
kubectl create secret generic alertmanager-discord -n monitoring --from-literal=webhook-url="$DISCORD_URL"
unset DISCORD_URL
```

The config in `values.yml` is based on the chart's default `alertmanager.config` (inhibit rules, routes); the
always-firing Watchdog alert goes to the `null` receiver. To test the chain without breaking anything, apply a
PrometheusRule with `expr: vector(1)` and `for: 1m`, then delete it.
Custom alert rules are in `alerts.yml` (PrometheusRule, applied with `kubectl apply -f`)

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
