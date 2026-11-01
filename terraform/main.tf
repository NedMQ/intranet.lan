locals {
  k3s_nodes = {
    k3s-1 = {
      node  = "pve1",
      vm_id = 211,
      ip    = "10.10.20.11/24"
    }
    k3s-2 = {
      node  = "pve2",
      vm_id = 212,
      ip    = "10.10.20.12/24"
    }
    k3s-3 = {
      node  = "pve3",
      vm_id = 213,
      ip    = "10.10.20.13/24"
    }
  }
}

data "proxmox_datastores" "pve1" {
  node_name = "pve1"
}

resource "proxmox_download_file" "ubuntu_2404" {
  for_each = toset([for vm in local.k3s_nodes : vm.node])

  content_type       = "import"
  datastore_id       = "local"
  node_name          = each.key
  url                = "https://cloud-images.ubuntu.com/noble/20261017/noble-server-cloudimg-amd64.img"
  file_name          = "noble-server-cloudimg-amd64.qcow2"
  checksum           = "04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94"
  checksum_algorithm = "sha256"
}

resource "proxmox_virtual_environment_vm" "k3s" {
  for_each = local.k3s_nodes

  name          = each.key
  node_name     = each.value.node
  vm_id         = each.value.vm_id
  scsi_hardware = "virtio-scsi-single"

  agent {
    enabled = false
  }

  stop_on_destroy = true

  cpu {
    cores = 2
    type  = "host"
  }

  memory {
    dedicated = 4096
  }

  disk {
    datastore_id = "local-lvm"
    import_from  = proxmox_download_file.ubuntu_2404[each.value.node].id
    size         = 32
    interface    = "scsi0"
    discard      = "on"
    iothread     = true
  }

  network_device {
    bridge  = "vmbr0"
    vlan_id = 20
  }

  initialization {
    ip_config {
      ipv4 {
        address = each.value.ip
        gateway = "10.10.20.1"
      }
    }

    dns {
      servers = ["1.1.1.1"]
    }

    user_account {
      username = "admlytdf"
      keys     = [trimspace(file("~/.ssh/intranet-vms.pub"))]
    }
  }
}

moved {
  from = proxmox_virtual_environment_vm.k3s_1_vm
  to   = proxmox_virtual_environment_vm.k3s["k3s-1"]
}

moved {
  from = proxmox_download_file.ubuntu_2404
  to   = proxmox_download_file.ubuntu_2404["pve1"]
}
