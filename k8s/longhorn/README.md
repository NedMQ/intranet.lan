# Longhorn

Distributed block storage for the k3s cluster. Each volume is replicated to 2 of the 3 nodes and stored on a
dedicated 50 GB disk per VM, mounted at `/var/lib/longhorn`.

## Prerequisites

Done before the install, in this order:

1. Terraform: second disk (scsi1) on each k3s VM (`terraform/main.tf`).
2. Ansible: `ansible/playbooks/longhorn_prereqs.yml` on `k3s_cluster`:
   - open-iscsi and nfs-common installed, iscsid running
   - multipathd and its socket masked
   - nfs and dm_crypt kernel modules loaded at boot
   - the data disk formatted (ext4) and mounted at `/var/lib/longhorn`
3. k3s: `--disable local-storage` in `extra_server_args`, so Longhorn is the only default StorageClass.
4. Preflight check from the laptop, with `longhornctl` in the same version as the chart. It runs its check
   DaemonSet in `longhorn-system`, so create the namespace first:
   ```bash
   kubectl create namespace longhorn-system
   longhornctl check preflight
   ```

## Install

```bash
helm repo add longhorn https://charts.longhorn.io
helm repo update
helm install longhorn longhorn/longhorn \
  --namespace longhorn-system --create-namespace \
  --version 1.13.0 \
  --values k8s/longhorn/values.yml
```

`values.yml` only holds the changes from the chart defaults. To see the defaults for this version:

```bash
helm show values longhorn/longhorn --version 1.13.0
```

## Verify

```bash
kubectl -n longhorn-system get pods
kubectl -n longhorn-system get nodes.longhorn.io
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
and their data.
