output "pve1_datastore" {
  description = "shows pve1 datastores id"
  value       = data.proxmox_datastores.pve1.datastores[*].id
}
