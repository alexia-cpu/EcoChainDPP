# Kubernetes manifests for EcoChainDPP

This folder contains the initial Kubernetes configuration for the EcoChainDPP platform. It is meant to provide the base deployment setup for the services developed in the project, especially the identity resolver component.

## Contents

| File | Description |
| --- | --- |
| `deployment.yaml` | Simple placeholder pod example using `nginx:alpine`. Useful as a basic test, but not part of the final application deployment. |
| `identity-resolver-deployment.yaml` | Deployment for the `identity-resolver` application. It runs a single replica and injects secrets for database and blockchain configuration. |
| `identity-resolver-service.yaml` | Service exposing the identity resolver inside the cluster via a `ClusterIP` service. |

## Current architecture

The project currently includes:

- a test pod (`test-pod`) used for basic validation of Kubernetes behavior
- an `identity-resolver` deployment that exposes an app on port `8080`
- a service named `identity-resolver-service` routing traffic to the application container

## Identity Resolver deployment

The main runtime configuration is defined in `identity-resolver-deployment.yaml`.

### Key details

- Deployment name: `identity-resolver`
- Namespace: `default`
- Replicas: `1`
- Container image: `ecochain-identity-resolver:latest`
- `imagePullPolicy: Never`
- Exposed port: `8080`

The container reads secrets from a Kubernetes secret named `ecochain-secrets`:

- `DATABASE_URL`
- `BLOCKCHAIN_NODE_URL`

These values are expected to be created in the cluster before applying the manifests.

## Service exposure

The service defined in `identity-resolver-service.yaml` selects pods with label `app: identity-resolver` and forwards traffic from port `80` to the container port `8080`.

This is an internal service (`ClusterIP`), so it is not exposed externally by default.

## Prerequisites

Before applying these manifests, ensure that:

- a Kubernetes cluster is available (`k3s`, `kind`, `minikube`, etc.)
- `kubectl` is installed and configured
- the Docker image `ecochain-identity-resolver:latest` exists locally if using `imagePullPolicy: Never`
- the secret `ecochain-secrets` exists in the `default` namespace

## Deploy

From the repository root:

```bash
kubectl apply -f k8s/identity-resolver-deployment.yaml
kubectl apply -f k8s/identity-resolver-service.yaml
```

To inspect the resources:

```bash
kubectl get pods
kubectl get svc
kubectl describe deployment identity-resolver
```

## Secret example

Example secret definition:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: ecochain-secrets
  namespace: default
stringData:
  database-url: "postgresql://user:password@host:5432/ecochain"
  blockchain-node-url: "http://blockchain-node:8545"
type: Opaque
```

## Notes

- `deployment.yaml` is currently a placeholder and should be replaced or removed in a production-ready setup.
- This folder is a starting point for Kubernetes deployment and should be expanded with:
  - ingress or load balancer configuration
  - health checks and readiness probes
  - environment variables for all services
  - proper namespace isolation
  - storage and persistent volume configuration if required

## Next steps

The Kubernetes setup should evolve to include:

1. deployment manifests for the main EcoChainDPP API services
2. configuration via `ConfigMap` and `Secret` objects
3. network policies and ingress rules
4. production-grade resource limits and autoscaling
5. CI/CD automation for image build and deployment

