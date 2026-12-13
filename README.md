<div align="center">
  <img
    src="./Ecochainglogo.jpeg"
    alt="EcoChainDPP - Digital Product Passport"
    width="720"
  />

  <h1>EcoChain DPP</h1>

  <em>Traçabilitat, circularitat i recompenses per a cada envàs.</em>
</div>

---

Projecte de PTI (FIB-UPC), curs 2026-27, **Grup 4**: Gabriel Calvo Catalán, Alèxia Perera Núñez, Cristian Alexander Conrado Ozonian, Lucas Díaz López i Jordi Ramon Domènech.

EcochainDPP és una plataforma de gestió de residus que fa la **traçabilitat de cada envàs fins al seu reciclatge**, basada en el **Digital Product Passport (DPP)** de la Unió Europea. Cada envàs té un passaport digital signat pel fabricant. Quan el ciutadà el porta al punt net, un mòbil llegeix el QR i classifica el material amb un model d'aprenentatge automàtic. L'API comprova que l'objecte és el que diu el seu DPP, i un smart contract registra el reciclatge i dona tokens de recompensa al ciutadà.

La diferència respecte a altres solucions DPP és que cobrim **tot el cicle de vida** del producte. Des de la creació fins a la certificació del seu reciclatge, no només la fabricació. A més, també incorporem un sistema de recompensa al usuari mitjançant tecnologia blockchain.

## Flux principal

1. **Fabricació:** el fabricant emet un DPP per envàs, signat (Verifiable Credential UNTP, ES256K) i registrat a l'API.
2. **Cadena de subministrament:** els actors registren esdeveniments de traçabilitat (DTE) signats.
3. **Punt net:** el ciutadà obre una sessió de reciclatge. El mòbil del punt llegeix el QR i classifica el material amb el model YOLO (TFLite).
4. **Validació:** l'API verifica la signatura del DPP, compara el material del DPP amb la classificació del model (confiança ≥ 0,80) i comprova que l'envàs no s'hagi reciclat abans.
5. **Recompensa:** el reciclatge queda registrat en blockchain i el ciutadà rep 10 tokens ECO.

## Organització del repositori

| Carpeta | Contingut | Paquet | Responsable |
|---|---|---|---|
| `ML/` | Dataset, models YOLO de classificació (6 classes: plastic, glass, cardboard, metal, battery, clothes) i scripts | PT1 | Jordi Ramon |
| `pt2-dpp-api/` | Contracte de l'API (OpenAPI 3.1), esquemes del DPP i dels DTE, backend FastAPI + PostgreSQL, Identity Resolver, mock, eines de signatura i documentació de seguretat | PT2 + PT6 | Gabriel Calvo |
| `k8s/`, `.github/workflows/`, `scripts/` | Manifests de Kubernetes, CI/CD i script de desplegament a la màquina virtual | PT3 | Alèxia Perera |
| `webapp/` | Aplicació web dels usuaris (ciutadans, empreses, administradors) | PT4 | Cristian Conrado |
| `pt5-blockchain/` | Smart contract `EcoChainRegistry` (Solidity, Hardhat) i tests | PT5 | Lucas Díaz |

La coordinació (PT7) la porta Alèxia Perera. Cada carpeta té el seu propi `README.md` amb el detall.

## Tecnologies

- **API:** Python 3.10, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16.
- **Credencials:** UNTP Digital Product Passport (W3C Verifiable Credentials), signatura JOSE `vc+jwt` amb ES256K, identitats `did:web`.
- **Seguretat:** contrasenyes amb argon2id, JWT d'accés de 15 minuts, refresh tokens d'un sol ús, rols i límit d'intents de login.
- **ML:** YOLO de classificació, quantitzat a INT16 i exportat a model ONNX per executar-se al mòbil de forma independent.
- **Blockchain:** Solidity + Hardhat.
- **Infraestructura:** Docker, GitHub Actions, GitHub Container Registry.

## Com executar-ho en local

**API + PostgreSQL** (cal Docker), des de l'arrel del repositori:

```bash
docker compose -f pt2-dpp-api/backend/docker-compose.yml up --build
curl http://localhost:8000/health
```

**Mock de l'API** (per desenvolupar la web app sense backend): vegeu `pt2-dpp-api/mock/README.md`.

**Blockchain local:** vegeu `pt5-blockchain/README.md`.

## Tests

```bash
# API (necessita un PostgreSQL de proves; la base de dades s'esborra en començar)
pip install -r pt2-dpp-api/backend/requirements.txt pytest httpx
TEST_DATABASE_URL=postgresql+psycopg://ecochain:ecochain@localhost:55432/ecochain_test \
    python3 -m pytest pt2-dpp-api/backend/tests

# Identity Resolver (en una sessió de pytest separada)
pip install -r pt2-dpp-api/resolver/requirements.txt pytest httpx pyyaml jsonschema
python3 -m pytest pt2-dpp-api/resolver/tests
```

## CI/CD

Cada push a `main` executa `.github/workflows/ci_cd.yml`:

1. **Tests** de l'API (amb PostgreSQL 16) i de l'Identity Resolver, als servidors de GitHub.
2. Si passen, el runner propi (`vm1`) **construeix la imatge** de l'API i la publica a `ghcr.io/alexia-cpu/ecochaindpp-api:<commit>`.
3. **Desplegament** a la màquina virtual VM2 per SSH amb `scripts/deploy.sh` (Docker Compose).

## Documentació

- Disseny del DPP i de l'API: `pt2-dpp-api/README.md`
- Contracte de l'API: `pt2-dpp-api/api/openapi.yaml` (versió empaquetada a `pt2-dpp-api/dist/`)
- Seguretat: `pt2-dpp-api/docs/seguridad.md`
- Interfícies entre paquets: `pt2-dpp-api/docs/interfaces.md`
- Model de ML: `ML/README.md`
- Smart contract: `pt5-blockchain/README.md`
- Kubernetes: `k8s/README.md`
