data "proxmox_datastores" "pve1" {
  node_name = "pve1"
}

resource "proxmox_download_file" "ubuntu_2404" {
  content_type       = "import"
  datastore_id       = "local"
  node_name          = "pve1"
  url                = "https://cloud-images.ubuntu.com/noble/20261017/noble-server-cloudimg-amd64.img"
  file_name          = "noble-server-cloudimg-amd64.qcow2"
  checksum           = "04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94"
  checksum_algorithm = "sha256"
}

resource "proxmox_virtual_environment_vm" "k3s_1_vm" {
  name          = "k3s-1"
  node_name     = "pve1"
  vm_id         = 211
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
    import_from  = proxmox_download_file.ubuntu_2404.id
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
        address = "10.10.20.11/24"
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
