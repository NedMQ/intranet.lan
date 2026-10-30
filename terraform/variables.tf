variable "proxmox_endpoint" {
  type        = string
  description = "https address for pve1"
}

variable "proxmox_api_token" {
  type        = string
  description = "api token for terraform@pve"
  sensitive   = true
}
