# Longhorn

Distributed block storage for the k3s cluster. Each volume is replicated to 2 of the 3 nodes and stored on a
dedicated 50 GB disk per VM, mounted at `/var/lib/longhorn`. Volumes that can't be rebuilt from git are backed up
daily to S3 (Backblaze B2).

## Prerequisites

Done before the install, in this order:

1. Terraform: second disk (scsi1) on each k3s VM (`terraform/main.tf`).
2. Ansible: `ansible/playbooks/longhorn_prereqs.yml` on `k3s_cluster`:
   - open-iscsi and nfs-common installed, iscsid running
   - multipathd and its socket masked
   - nfs and dm_crypt kernel modules loaded at boot
   - the data disk formatted (ext4) and mounted at `/var/lib/longhorn`
3. k3s: `local-storage` in the `disable:` list of `server_config_yaml` (`ansible/group_vars/k3s_cluster/vars.yml`),
   so Longhorn is the only default StorageClass.
4. Preflight check from the laptop, with `longhornctl` in the same version as the chart. It runs its check
   DaemonSet in `longhorn-system`, so create the namespace first:
   ```bash
   kubectl create namespace longhorn-system
   longhornctl check preflight
   ```
5. The B2 credentials for the backup target, as a Secret created by hand (see [Backups](#backups)). The chart
   references it, so it has to exist before the install.

## Install

```bash
helm repo add longhorn https://charts.longhorn.io
helm repo update
helm install longhorn longhorn/longhorn \
  --namespace longhorn-system --create-namespace \
  --version 1.13.0 \
  --values k8s/longhorn/values.yml
kubectl apply -f k8s/longhorn/backups.yml -f k8s/longhorn/filesystem-trim.yml
```

`values.yml` only holds the changes from the chart defaults. To see the defaults for this version:

```bash
helm show values longhorn/longhorn --version 1.13.0
```

## What `values.yml` changes

- **Replicas:** 2 per volume (StorageClass and default setting). The cluster survives one node failure, so a third
  copy would only cost space.
- **Disk:** data on the dedicated disk at `/var/lib/longhorn/`, 0% reserved (nothing else lives on that disk), 10%
  minimum free before Longhorn stops scheduling replicas there.
- **Phoning home off:** upgrade checker and usage metrics disabled.
- **Node failure:** `nodeDownPodDeletionPolicy: delete-both-statefulset-and-deployment-pod`. Pods with a Longhorn
  volume on a down node are force-deleted, so StatefulSets like Prometheus and Alertmanager restart on another node
  instead of waiting for the failed one to return.
- **Metrics:** ServiceMonitor enabled. Longhorn's own NetworkPolicy on the manager only lets Longhorn components in,
  so `networkPolicies.metricsScrapeSources` adds the one Prometheus (see the monitoring README).
- **Backup target:** `defaultBackupStore`, see below.

## Backups

The backup target is a private B2 bucket in the EU region (`eu-central-003`), under the `longhorn/` prefix. The
application key is restricted to that bucket and prefix.

Credentials as a Secret created by hand, never committed:

```bash
read -rs B2_KEY_ID; echo
read -rs B2_APP_KEY; echo
kubectl create secret generic b2-longhorn-backup -n longhorn-system \
  --from-literal=AWS_ACCESS_KEY_ID="$B2_KEY_ID" \
  --from-literal=AWS_SECRET_ACCESS_KEY="$B2_APP_KEY" \
  --from-literal=AWS_ENDPOINTS=https://s3.eu-central-003.backblazeb2.com
unset B2_KEY_ID B2_APP_KEY
```

`defaultBackupStore` in `values.yml` sets the `default` BackupTarget to `s3://<bucket>@eu-central-003/longhorn/`
with that Secret. `pollInterval: 3600`: the default of 300 s lists the bucket so often that it exceeds B2's free
daily quota for list calls. Polling only notices backups written by someone else, and this cluster is the only
writer.

### Which volumes are backed up

Volumes join by PVC label, not by name (generated `pvc-...` names change when a volume is recreated):

```yaml
recurring-job.longhorn.io/source: enabled
recurring-job-group.longhorn.io/backup-daily: enabled
```

Currently Grafana (`grafana.persistence.extraPvcLabels` in the monitoring values) and both Alertmanager volumes
(`volumeClaimTemplate.metadata.labels`). Prometheus is deliberately left out: 15 days of metrics are low-value and
would quickly exceed B2's free 10 GB. `volumeClaimTemplate` labels only apply to new PVCs; existing ones need a
`kubectl label pvc`.

### Recurring jobs

| Job | File | Schedule (UTC) | Volumes | What it does |
|---|---|---|---|---|
| `backup-daily` | `backups.yml` | daily 21:08 | group `backup-daily` | Backup to B2, keeps 7 |
| `filesystem-trim-weekly` | `filesystem-trim.yml` | Sundays 21:58 | groups `default` and `backup-daily` | Frees blocks the filesystem has deleted |

The CronJobs run in the nodes' time zone (UTC), so local time shifts by an hour with summer time. The etcd snapshots
(k3s, `server_config_yaml`) go to the same bucket at 21:38 UTC under `etcd/`, with their own B2 key.

Notes:
- The `default` group only applies to volumes **without any** recurring-job labels. That's why the trim job lists
  `backup-daily` too, otherwise the backed-up volumes would never be trimmed. The group name now really means "volumes
  with backups and maintenance".
- Trim only frees blocks in the live data. Blocks still held by snapshots stay used until those snapshots are
  removed. Longhorn's "actual size" counts both, so it can be far above what the filesystem inside reports
  (measure that with `kubelet_volume_stats_used_bytes`).

### Check

- Longhorn UI → Backup: one backup volume per labelled PVC, with a new backup each night.
- Prometheus alert `LonghornBackupOverdue` (`k8s/monitoring/alerts.yml`) fires if a labelled volume has had no
  backup for 26 hours.

### Restore

Tested with the Grafana volume:

1. Longhorn UI → Backup → the backup volume → pick a backup → **Restore**, into a new volume name. Leave
   "use previous PVC" off when the original PVC still exists; it would collide with it.
2. On the restored volume: **Create PV/PVC** with a new name.
3. Mount that PVC in a test pod (e.g. busybox) and check the data and file ownership.
4. Remove the test pod, PVC and volume afterwards.

To replace a lost volume instead (not tested yet): scale the workload to zero, delete the old PVC, restore with
"use previous PVC" on, so Longhorn recreates the PV and PVC under the original names, then scale back up.

## Verify

```bash
kubectl -n longhorn-system get pods
kubectl -n longhorn-system get nodes.longhorn.io
kubectl -n longhorn-system get recurringjobs
kubectl get storageclass          # longhorn (default)
```

## UI

The UI has no authentication, so it is not exposed on a LoadBalancer IP. Access it from the laptop:

```bash
kubectl -n longhorn-system port-forward svc/longhorn-frontend 8080:80
```

Then open http://localhost:8080.

## Upgrade

Compare the defaults of the old and new chart version first, then upgrade with the same values file:

```bash
diff <(helm show values longhorn/longhorn --version 1.13.0) \
     <(helm show values longhorn/longhorn --version <new>)
helm upgrade longhorn longhorn/longhorn -n longhorn-system --version <new> --values k8s/longhorn/values.yml
```

Check Longhorn's upgrade notes for the target version first; only supported upgrade paths work.

## Uninstall

Longhorn blocks its own uninstall until `deletingConfirmationFlag` is set to `true` (in the UI under Settings, or
in the `longhorn-system` settings). This protects against accidental deletion. Deleting Longhorn deletes all volumes
and their data; the backups in B2 remain.
