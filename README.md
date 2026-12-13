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
3. **Punt net:** el ciutadà obre una sessió de reciclatge. El personal del punt llegeix el QR de l'envàs i en captura una imatge; la web app classifica el material amb el model YOLO exportat a ONNX, executat al navegador amb ONNX Runtime Web (WebGPU si està disponible; altrament, CPU/WASM).
4. **Validació:** l'API verifica la signatura del DPP, compara el material del DPP amb la classificació del model (confiança ≥ 0,80) i comprova que l'envàs no s'hagi reciclat abans.
5. **Recompensa:** si la blockchain està configurada, el reciclatge queda registrat en cadena i el ciutadà rep tokens ECO segons el material: piles 20, roba 15, metall 10, vidre 10, plàstic 5 i cartró 3. Sense blockchain configurada, les recompenses queden pendents. Vegeu els detalls a `pt2-dpp-api/backend/README.md` i `pt5-blockchain/README.md`.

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
- **ML:** YOLO de classificació, quantitzat a INT16 i exportat a ONNX. La web app l'executa amb ONNX Runtime Web al dispositiu; el paquet ML també conté altres exportacions, inclòs TFLite.
- **Blockchain:** Solidity + Hardhat.
- **Infraestructura:** Docker, GitHub Actions, GitHub Container Registry.

## Com executar-ho en local

**Requisits:** Docker i Docker Compose v2 amb suport per a `include` (utilitzat per `webapp/docker-compose.yml`). Per executar les proves Python cal Python 3.10. Cada component pot tenir requisits addicionals; consulteu el seu README.

**Demo web local** (PostgreSQL + API + web app i bridge), des de l'arrel del repositori:

```bash
./webapp/deploy.sh
```

Obriu `http://localhost:8081`. L'API respon a `http://localhost:8000/health`. Per aturar els serveis:

```bash
./webapp/deploy.sh down
```

Aquesta demo no inicia la xarxa blockchain de PT5. Sense configurar-la, les recompenses queden pendents; vegeu `pt5-blockchain/README.md` per iniciar la blockchain local.

**Només API + PostgreSQL**, des de l'arrel del repositori:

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

El workflow `.github/workflows/ci_cd.yml` s'executa en pushes i pull requests a `main`. Les proves de l'API (amb PostgreSQL 16) i de l'Identity Resolver s'executen a GitHub Actions. En un push a `main` o una execució manual del workflow, si les proves passen:

1. El runner propi (`vm1`) construeix i publica les imatges de l'API, el bridge i la web app a GitHub Container Registry, etiquetades amb el SHA del commit.
2. El runner desplega a la màquina virtual VM2 per SSH. `scripts/deploy.sh` actualitza el checkout al commit corresponent i aixeca els serveis amb Podman Compose.

## Documentació

- Disseny del DPP i de l'API: `pt2-dpp-api/README.md`
- Configuració i execució de l'API: `pt2-dpp-api/backend/README.md`
- Contracte de l'API: `pt2-dpp-api/api/openapi.yaml` (versió empaquetada a `pt2-dpp-api/dist/`)
- Seguretat: `pt2-dpp-api/docs/seguridad.md`
- Interfícies entre paquets: `pt2-dpp-api/docs/interfaces.md`
- Model de ML: `ML/README.md`
- Aplicació web: `webapp/README.md`
- Smart contract: `pt5-blockchain/README.md`
- Kubernetes: `k8s/README.md`

> **Nota:** el repositori no inclou actualment un fitxer de llicència. Consulteu l'equip abans de reutilitzar o redistribuir el codi.
