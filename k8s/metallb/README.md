# MetalLB

L2 mode load balancer for `LoadBalancer` services. IP pool: 10.10.20.200-10.10.20.250 (VLAN 20).

## Install

```
helm repo add metallb https://metallb.github.io/metallb
helm repo update
helm install metallb metallb/metallb --version 0.16.1 -n metallb-system --create-namespace
kubectl apply -f k8s/metallb/
```

## Files

- `pool.yml`: IPAddressPool with the VLAN 20 range
- `l2_advert.yml`: L2Advertisement for that pool (announced via ARP)

## Notes

- k3s ServiceLB is disabled (`--disable servicelb`), otherwise it conflicts with MetalLB.
- Traefik (k3s ingress) gets the first address, 10.10.20.200.
- Keep the pool clear of other static addresses in VLAN 20 (e.g. a future API VIP).
