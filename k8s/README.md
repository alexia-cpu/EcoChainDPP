# Manifests de Kubernetes per a EcoChainDPP

Aquesta carpeta conté la configuració inicial de Kubernetes per a la plataforma EcoChainDPP. Proporciona una base per desplegar els serveis del projecte, especialment el servei Identity Resolver.

## Contingut

| Fitxer | Descripció |
| --- | --- |
| `deployment.yaml` | Pod de prova amb `nginx:alpine`. Serveix per validar Kubernetes, però no forma part del desplegament final de l'aplicació. |
| `identity-resolver-deployment.yaml` | Desplegament del servei `identity-resolver`. Executa una rèplica i injecta variables d'entorn des d'un Secret de Kubernetes. |
| `identity-resolver-service.yaml` | Servei que exposa l'Identity Resolver dins del clúster mitjançant un `ClusterIP`. |

## Arquitectura actual

Actualment, el projecte inclou:

- un pod de prova (`test-pod`) per a validacions bàsiques de Kubernetes;
- un desplegament `identity-resolver` que exposa l'aplicació al port `8000`;
- un servei `identity-resolver-service` que encaminа el trànsit del port `80` al port del contenidor.

## Desplegament de l'Identity Resolver

La configuració principal d'execució es troba a `identity-resolver-deployment.yaml`.

### Detalls principals

- Nom del desplegament: `identity-resolver`
- Namespace: `default`
- Rèpliques: `1`
- Imatge del contenidor: `ecochain-identity-resolver:latest`
- `imagePullPolicy: Never`
- Port del contenidor: `8000`

El manifest llegeix dues claus d'un Secret de Kubernetes anomenat `ecochain-secrets` i les exposa al contenidor com a variables d'entorn:

- Clau del Secret `database-url` → `DATABASE_URL`
- Clau del Secret `blockchain-node-url` → `BLOCKCHAIN_NODE_URL`

El codi actual del resolver no llegeix cap d'aquestes variables; la seva configuració fa servir `API_BASE_URL`, `ID_BASE_URL` i `WEBAPP_URL`. Tot i així, el Secret continua sent necessari per al manifest actual, llevat que se'n canviïn les referències.

## Exposició del servei

El servei definit a `identity-resolver-service.yaml` selecciona els pods amb l'etiqueta `app: identity-resolver` i encaminа el trànsit del port `80` al port `8000` del contenidor.

És un servei intern (`ClusterIP`) i, per defecte, no està exposat externament.

## Requisits previs

Abans d'aplicar aquests manifests, cal disposar de:

- un clúster Kubernetes (`k3s`, `kind`, `minikube`, etc.);
- `kubectl` instal·lat i configurat;
- la imatge Docker `ecochain-identity-resolver:latest` disponible localment si es fa servir `imagePullPolicy: Never`;
- el Secret `ecochain-secrets` al namespace `default`, amb les claus `database-url` i `blockchain-node-url`.

## Desplegament

Des de l'arrel del repositori:

```bash
kubectl apply -f k8s/identity-resolver-deployment.yaml
kubectl apply -f k8s/identity-resolver-service.yaml
```

Per consultar els recursos:

```bash
kubectl get pods
kubectl get svc
kubectl describe deployment identity-resolver
```

## Exemple de Secret

Només és un exemple; substituïu els valors de mostra si el manifest o l'aplicació els necessiten:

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

- `deployment.yaml` és un marcador de posició i s'hauria de substituir o eliminar en una configuració preparada per a producció.
- Aquesta carpeta és un punt de partida per al desplegament amb Kubernetes. Es pot ampliar amb:
  - configuració d'Ingress o d'un balancejador de càrrega;
  - comprovacions de salut i de disponibilitat (`readiness probes`);
  - variables d'entorn per a tots els serveis;
  - aïllament adequat dels namespaces;
  - emmagatzematge persistent, si cal.

## Passos següents

La configuració de Kubernetes es pot ampliar amb:

1. manifests de desplegament per als serveis principals de l'API EcoChainDPP;
2. configuració mitjançant objectes `ConfigMap` i `Secret`;
3. polítiques de xarxa i regles d'Ingress;
4. límits de recursos i escalat automàtic preparats per a producció;
5. automatització de CI/CD per construir i desplegar les imatges.
