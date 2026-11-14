# Ampliaciones de PT5: red propia y economía del token ECO

> Estado: propuesta. **La §1 (quitar anclajes, etapas y empresas) queda aparcada (14/11):** la API de
> PT2 ya ancla cada etapa con una cuenta por empresa, y para la demo del 27/11 se mantiene ese modelo
> (README §1). La red propia (§2) ya está hecha; el resto de ampliaciones siguen como propuesta.

## 0. Contexto y motivo

El proyecto ha cambiado: la blockchain **ya no registra el ciclo de vida del DPP**, solo gestiona la
**recompensa en tokens ECO** por reciclar. Esto deja sin uso la mayor parte de `EcoChainRegistry`
(anclajes, `ecrecover`, cuentas por empresa) y reduce PT5 a "acuñar 10 tokens".

Para que el paquete tenga entidad propia se proponen dos líneas:

1. **Infraestructura:** una red blockchain privada propia (EVM con permisos) en lugar de Hardhat local.
2. **Contratos:** una economía del token útil (canje, recompensas por material, vales para quien no
   tiene wallet) con controles de seguridad y antifraude serios.

Objetivo de la demo final: *un ciudadano recicla → recibe ECO en nuestra red → lo vemos en nuestro
explorador → lo canjea por un cupón en la tienda → apagamos un nodo en directo y todo sigue
funcionando.*

---

## 1. Qué se elimina del código actual

| Elemento | Acción |
|---|---|
| `anchorDpp`, `anchorDppSigned`, `_anchors`, `signerOf`, `_steps`, `DppStep`, `getAnchor`, `getStep`, `getSteps`, `getLatestStep`, evento `DppAnchored` | Eliminar |
| `trustedIssuers`, `setIssuer`, `IssuerSet` | Eliminar (no se verifican firmas de DPP on-chain) |
| `companyIdOf`, `registeredCompanies`, `setCompany`, `_setCompany`, `CompanySet`, `RELAYER_ROLE` | Eliminar (ya no hay una cuenta por empresa) |
| `test-vectors/`, `tools/make_vector.py` | Eliminar |
| 6 de los 8 tests actuales | Eliminar; se reescriben los de reciclaje |
| `DESIGN.md`, `README.md`, `GUIA_IMPLEMENTACION.md` | Reescribir con este alcance |
| `abi/EcoChainRegistry.json` | Sustituir por los ABI nuevos |

Además se corrige el fallo que sigue vigente del contrato actual: `recordRecycling` lo puede llamar
cualquier empresa, con cualquier `amount` y cualquier `dppKey` (mint ilimitado).

Cambios que habrá que proponer a **PT2** (Gabriel), no los hace PT5:
- Quitar `entities.chain_account` y `dpp_credentials.anchor_tx_hash` de `db/schema.sql` (con migración nueva).
- Quitar la comprobación `onChainAnchorMatches` de `VerificationChecks`.
- Quitar `alsoKnownAs: eip155:...` y `CHAIN_ID` de `tools/dpp_vc.py` y de los `did.json` de ejemplo.
- Reescribir la §2 de `docs/interfaces.md` con la interfaz de la §5 de este documento.

---

## 2. Ampliación A — Red privada propia (Hyperledger Besu + QBFT)

### 2.1 Por qué así y no una blockchain hecha desde cero

Programar una blockchain desde cero (bloques, consenso, P2P) nos dejaría sin EVM: perderíamos
Solidity, OpenZeppelin y `web3.py`, y el resultado sería inseguro. Una **red EVM privada y con
permisos** es lo que usan los consorcios reales (Alastria, EBSI) y nos permite trabajar de verdad en
consenso, tolerancia a fallos, permisos y operación, sin tocar los contratos.

### 2.2 Diseño

```
                 ┌────────────── red P2P (QBFT) ──────────────┐
  validator-1  validator-2  validator-3  validator-4      rpc-node (no validador)
                                                              │  JSON-RPC 8545 (solo red interna)
                                     ┌────────────────────────┼─────────────────┐
                                API PT2 (web3.py)        Blockscout        Prometheus → Grafana
```

| Decisión | Valor | Motivo |
|---|---|---|
| Cliente | Hyperledger Besu (versión fijada, nunca `latest`) | Soporta QBFT y permisos; Geth reciente ya no trae PoA (Clique) |
| Consenso | QBFT, 4 validadores | Tolera `f = ⌊(n−1)/3⌋ = 1` nodo caído con finalidad inmediata |
| Bloque | `blockperiodseconds: 2` | Confirmación rápida en la demo |
| Gas | `zeroBaseFee: true` + `--min-gas-price=0` | No hace falta ETH ni faucet |
| chainId | Propio, p. ej. `202611` | Distinto de cualquier red pública |
| Nodo RPC | Un 5.º nodo no validador | Los validadores no se exponen; la API y el explorador hablan solo con este |
| Permisos de cuenta | Allowlist local: solo cuentas de la plataforma | Nadie de fuera puede enviar transacciones |
| Permisos de nodo | Allowlist de `enode` | Solo nuestros nodos entran en la red |

### 2.3 Cómo implementarlo

Estructura nueva:

```
pt5-blockchain/network/
├── qbftConfigFile.json        # genesis + nº de validadores
├── generate.sh                # genera genesis.json y las claves de los nodos
├── permissions_config.toml    # allowlists de cuentas y nodos
├── docker-compose.yml         # 4 validadores + nodo RPC
└── README.md
```

1. **Generar genesis y claves** con la herramienta de Besu:
   ```bash
   besu operator generate-blockchain-config \
     --config-file=qbftConfigFile.json --to=networkFiles --private-key-file-name=key
   ```
   `qbftConfigFile.json` (esqueleto):
   ```json
   {
     "genesis": {
       "config": {
         "chainId": 202611,
         "berlinBlock": 0, "londonBlock": 0, "shanghaiTime": 0, "cancunTime": 0,
         "zeroBaseFee": true,
         "qbft": { "blockperiodseconds": 2, "epochlength": 30000, "requesttimeoutseconds": 4 }
       },
       "nonce": "0x0", "timestamp": "0x0", "gasLimit": "0x1fffffffffffff", "difficulty": "0x1",
       "mixHash": "0x63746963616c2062797a616e74696e65206661756c7420746f6c6572616e6365",
       "coinbase": "0x0000000000000000000000000000000000000000", "alloc": {}
     },
     "blockchain": { "nodes": { "generate": true, "count": 4 } }
   }
   ```
   Las claves de los nodos **no se versionan** (`.gitignore`); en VM/k8s van en Secrets.

2. **Alinear la versión de la EVM.** Las *forks* activadas en el genesis tienen que cubrir lo que
   genera el compilador. Fijar `evmVersion` en `hardhat.config.js` (p. ej. `"shanghai"`) y activar
   esa fork en el genesis; si no, el despliegue falla con *invalid opcode* (PUSH0).

3. **`docker-compose.yml`** con 5 servicios Besu. Opciones clave de cada nodo:
   `--genesis-file`, `--node-private-key-file`, `--bootnodes`, `--p2p-port=30303`,
   `--min-gas-price=0`, `--metrics-enabled --metrics-host=0.0.0.0`,
   `--permissions-nodes-config-file-enabled`, `--permissions-accounts-config-file-enabled`.
   Solo el nodo RPC lleva `--rpc-http-enabled --rpc-http-api=ETH,NET,WEB3,QBFT,TRACE` y
   `--host-allowlist` restringido. Los datos de cada nodo van en un volumen propio.

4. **Hardhat apunta a la red nueva** (`networks.ecochain` con `url`, `chainId` y la clave del
   desplegador desde `.env`). Hardhat se sigue usando para compilar, testear y desplegar.

5. **Despliegue en servidores (con PT3).** Opción simple: el mismo compose repartido en las VMs.
   Opción completa: un `StatefulSet` por validador con PVC, Services y claves en Secrets dentro de
   `k8s/`, que hoy está casi vacío.

### 2.4 Operación y demos de la red

- **Tolerancia a fallos:** `docker stop validator-4` → la red sigue produciendo bloques (3 de 4).
  Con 2 caídos se para (no hay quórum) y se recupera sola al volver uno. Hay que ensayarlo antes.
- **Gobierno de validadores:** añadir o quitar un validador votando con
  `qbft_proposeValidatorVote` (hace falta mayoría) y comprobarlo con `qbft_getValidatorsByBlockNumber`.
- **Copias de seguridad:** script que para un nodo, archiva su volumen y lo vuelve a arrancar.

### 2.5 Explorador y monitorización

```
pt5-blockchain/explorer/     # Blockscout (compose oficial, versión fijada)
pt5-blockchain/monitoring/   # prometheus.yml + dashboard de Grafana
```

- **Blockscout** contra el nodo RPC (`ETHEREUM_JSONRPC_VARIANT=besu`, `CHAIN_ID=202611`). Necesita
  su propio PostgreSQL. Verificar los contratos en él para que se lean las funciones y los eventos.
- **Prometheus** recoge las métricas de los 5 nodos (puerto de métricas de Besu, por defecto 9545).
- **Grafana:** altura de bloque, peers por nodo, validadores activos, tiempo entre bloques,
  transacciones por minuto. Alerta si un nodo deja de producir bloques.

### 2.6 Criterios de aceptación

- [ ] `docker compose up` levanta 4 validadores + RPC y producen un bloque cada ~2 s.
- [ ] Una cuenta fuera de la allowlist no puede enviar transacciones.
- [ ] Con un validador parado, la red sigue; con dos, se detiene y se recupera.
- [ ] Se añade y se quita un validador por votación.
- [ ] Los contratos se despliegan con `npm run deploy:ecochain` y aparecen verificados en Blockscout.
- [ ] Grafana muestra el estado de los 5 nodos.

---

## 3. Ampliación B — Contrato `EcoToken`

### 3.1 Modelo

- ERC-20 `ECO`, 0 decimales, **no transferible entre usuarios** (solo se acuña y se quema).
  Así es un sistema de puntos: sin mercado secundario ni compraventa de recompensas.
  *(Decisión pendiente, ver §7. Si se quiere transferible, basta con no sobrescribir `_update`.)*
- Base: OpenZeppelin `ERC20`, `ERC20Burnable`, `ERC20Pausable`, `AccessControl`, `EIP712`.

| Rol | Quién lo tiene | Puede |
|---|---|---|
| `DEFAULT_ADMIN_ROLE` | `TimelockController` (gobernado por la multifirma, §4.2) | Conceder y quitar roles, cambiar recompensas y límites |
| `MINTER_ROLE` | Cuenta de la plataforma (API PT2) | `rewardRecycling` |
| `VOUCHER_SIGNER_ROLE` | Clave de firma de vales de la plataforma | Firmar vales (§3.3) |
| `RELAYER_ROLE` | Cuenta de la plataforma | Enviar en nombre del ciudadano los vales y los canjes firmados |
| `PAUSER_ROLE` | Plataforma + multifirma (sin timelock: es para emergencias) | `pause` / `unpause` |

### 3.2 Recompensa por material

```solidity
mapping(bytes32 => uint256) public rewardOf;   // keccak256("plastic") => 10, "battery" => 30, ...
uint256 public constant MAX_REWARD = 100;      // tope duro: ni el admin puede pasarse

function setReward(bytes32 material, uint256 amount) external onlyRole(DEFAULT_ADMIN_ROLE);
function rewardRecycling(bytes32 dppKey, address citizen, bytes32 material)
    external onlyRole(MINTER_ROLE) whenNotPaused;
```

- `dppKey = keccak256(productId)`: un envase solo cobra una vez (`rewarded[dppKey]`).
- El importe **lo decide el contrato** según el material, no el que llama.
- Materiales = las 6 clases del modelo de PT1 (`plastic`, `glass`, `cardboard`, `metal`, `battery`, `clothes`).
- Campañas: `setReward` permite subir un material temporalmente (p. ej. "semana de las pilas"),
  siempre por debajo de `MAX_REWARD` y pasando por el timelock.

### 3.3 Vales EIP-712 para ciudadanos sin wallet

Problema actual: si el ciudadano no tiene `walletAddress`, el depósito se acepta y la recompensa se
queda en `PENDING` para siempre.

Solución:
1. El depósito se acepta igual; la API lo deja en estado `PENDING_WALLET`.
2. Cuando el ciudadano añade su wallet (`PATCH /users/me`), la API firma un **vale** por cada
   recompensa pendiente:
   ```
   Voucher { bytes32 dppKey; address to; bytes32 material; uint256 deadline }
   ```
   El importe no va en el vale: se calcula con `rewardOf[material]` al canjearlo.
3. El vale se canjea con `claim(voucher, signature)`. El contrato comprueba que lo firmó una cuenta con
   `VOUCHER_SIGNER_ROLE`, que no está caducado y que el `dppKey` no ha cobrado ya.

`to` va dentro de la firma: un vale robado no sirve a otra dirección. El vale también da al
ciudadano una prueba verificable de lo que se le debe, aunque la API esté caída.

### 3.4 Canje en tiendas (quemar tokens)

- Registro on-chain de tiendas: `mapping(address => bool) isShop` (alta y baja por el admin).
- El catálogo de ofertas (descripción, precio en ECO, stock) vive en la BD de la API, no on-chain.
- El ciudadano firma en su wallet (MetaMask, `eth_signTypedData_v4`):
  ```
  Redeem { address citizen; address shop; uint256 amount; bytes32 offerRef; uint256 nonce; uint256 deadline }
  ```
- `redeemWithSig(redeem, signature)` (lo envía la plataforma con `RELAYER_ROLE`): verifica la firma
  del ciudadano, la tienda, el nonce y el plazo; quema `amount` y emite
  `Redeemed(citizen, shop, amount, offerRef)`.
- La API escucha `Redeemed` y genera el cupón (código o QR) que el ciudadano enseña en la tienda.

### 3.5 Gasless

Con la allowlist de cuentas (§2.2), los ciudadanos **no pueden** enviar transacciones. Por eso todo
lo que hace el ciudadano (cobrar un vale, canjear) va **firmado off-chain y lo envía la
plataforma**. El ciudadano solo necesita una wallet para firmar: nunca paga gas ni necesita ETH.
Se implementa con las funciones `...WithSig` (patrón de EIP-2612), sin añadir ERC-2771.

### 3.6 Antifraude

- `dailyMintCap` global y `citizenDailyCap` por ciudadano. Día = `block.timestamp / 1 days`.
  Si se supera, revierte: contiene el daño si se roba la clave de la plataforma.
- `pause()` detiene acuñaciones y canjes.
- Nonces por ciudadano y `deadline` en todas las firmas: no se pueden reutilizar.
- Firmas EIP-712 con dominio `{name, version, chainId, verifyingContract}`: una firma de otra red o
  de otro contrato no vale.

### 3.7 Eventos (los consumen la API, Blockscout y el indexador)

```solidity
event Rewarded(bytes32 indexed dppKey, address indexed citizen, bytes32 material, uint256 amount);
event Redeemed(address indexed citizen, address indexed shop, uint256 amount, bytes32 offerRef);
event RewardChanged(bytes32 indexed material, uint256 oldAmount, uint256 newAmount);
event ShopSet(address indexed shop, bool enabled);
```

---

## 4. Ampliación C — Seguridad y calidad

### 4.1 Por qué

Un contrato que acuña dinero es lo primero que se ataca. Cada medida aquí se puede justificar en la
memoria con un ataque concreto que evita.

### 4.2 Multifirma + timelock

- `EcoMultisig.sol`: multifirma propia sencilla, **2 de 3** (tres miembros del equipo). Alternativa:
  desplegar Safe en nuestra red, que es más pesado. La propia nos sirve para aprender y testear.
- `TimelockController` de OpenZeppelin con la multifirma como *proposer* y *executor*. Retardo de
  1 h en la demo (configurable). Es el único `DEFAULT_ADMIN_ROLE` de `EcoToken`.
- Efecto: subir recompensas, cambiar límites o conceder `MINTER_ROLE` exige 2 firmas **y** esperar,
  así que cualquier cambio es visible antes de aplicarse. La pausa no pasa por el timelock.

### 4.3 Pruebas y análisis

| Herramienta | Qué |
|---|---|
| Hardhat + chai | Tests unitarios de cada función y de cada `revert` |
| `solidity-coverage` (viene en hardhat-toolbox) | Objetivo: 100 % de líneas y ramas |
| Foundry (`@nomicfoundation/hardhat-foundry`) | *Fuzzing* e invariantes (abajo) |
| Slither | Análisis estático; 0 avisos altos o medios sin justificar |
| `hardhat-gas-reporter` | Coste de cada función (ya está en la config) |

Invariantes a comprobar con *fuzzing*:
- `totalSupply == Σ acuñado − Σ quemado`.
- Ningún `dppKey` cobra dos veces, ni por `rewardRecycling` ni por `claim`, ni mezclando los dos.
- Lo acuñado en un día nunca supera `dailyMintCap`, ni por ciudadano `citizenDailyCap`.
- Sin `MINTER_ROLE` o sin firma válida, `totalSupply` no sube nunca.
- Con el contrato pausado no cambia ningún saldo.

### 4.4 CI

Job nuevo `test-blockchain` en `.github/workflows/ci_cd.yml` (hoy no se testea el contrato):
`npm ci` → `npx hardhat compile` → `npx hardhat test` → `npx hardhat coverage` → Slither
(`crytic/slither-action`) → `forge test`. Se ejecuta en paralelo a `test-api` y `test-resolver`.

---

## 5. Integración con los demás paquetes

### 5.1 PT2 — `BlockchainGateway` (propuesta para Gabriel)

Módulo `app/blockchain.py` con `web3.py`, el ABI de `EcoToken` y la clave de `MINTER_ROLE` en un
Secret (`CHAIN_RPC_URL`, `CHAIN_ID`, `ECO_TOKEN_ADDRESS`, `MINTER_PRIVATE_KEY`).

Flujo (patrón *outbox*: nunca se llama a la cadena dentro de la transacción de la BD):
1. `POST /recycling/deposits` aceptado → `reward_status = PENDING` (o `PENDING_WALLET` si no hay wallet).
2. Un *worker* recoge los `PENDING` → `rewardRecycling(dppKey, wallet, material)` → guarda
   `reward_tx_hash` → `CONFIRMED` cuando la transacción se mina (con QBFT, en el bloque siguiente).
3. Si revierte con `already rewarded`, se comprueba `rewarded(dppKey)`: si es `true`, `CONFIRMED`
   (fue un reintento de algo que ya se cobró). Otros errores: reintentar con espera creciente y
   `FAILED` tras N intentos.
4. `PATCH /users/me` con wallet nueva → firmar vales de los `PENDING_WALLET` (§3.3) y enviarlos.
5. `GET /users/me` → `tokenBalance = balanceOf(wallet)`.

Endpoints nuevos: `GET /rewards/offers` (catálogo) y `POST /rewards/redemptions` (recibe la firma
`Redeem` del ciudadano, la envía y devuelve el cupón cuando llega el evento `Redeemed`).
Habrá que añadir `PENDING_WALLET` al enum `reward_status` (migración nueva) y al OpenAPI.

### 5.2 PT4 — Web app

- Botón "Conectar wallet" que añade nuestra red a MetaMask con `wallet_addEthereumChain`
  (chainId 202611, RPC público de solo lectura o a través del bridge).
- Saldo de ECO e historial de recompensas, con enlace a cada transacción en Blockscout.
- Pantalla de catálogo y canje: firma `Redeem` con `eth_signTypedData_v4` → muestra el cupón.

### 5.3 PT3 — Infraestructura

- Dónde viven los 5 nodos, Blockscout y Grafana (VMs o k8s) y quién los opera.
- Secrets: claves de los nodos, `MINTER_PRIVATE_KEY`, clave de firma de vales.
- El nodo RPC solo accesible desde la red interna de la API; los validadores, nunca desde fuera.

---

## 6. Extras opcionales (si sobra tiempo)

1. **Indexador y panel público de impacto.** Servicio que lee `Rewarded` y `Redeemed` (o la API de
   Blockscout) y publica: envases reciclados por material y por punto limpio, ECO emitidos y
   canjeados, evolución semanal. Es transparencia verificable por cualquiera.
2. **Insignias NFT (ERC-1155 no transferibles).** "Primer reciclaje", "100 envases", "reciclador de
   pilas". Las acuña `MINTER_ROLE` al cruzar umbrales; se ven en la web app y en Blockscout.

---

## 7. Decisiones pendientes

| # | Decisión | Propuesta |
|---|---|---|
| 1 | ¿ECO transferible entre usuarios? | No (sistema de puntos) |
| 2 | Ciudadanos sin wallet | Vales EIP-712 (§3.3) |
| 3 | Tabla de recompensas por material | plastic 10, glass 10, cardboard 5, metal 10, battery 30, clothes 15 |
| 4 | Límites diarios | Global 10 000 ECO/día; 300 ECO/día por ciudadano |
| 5 | Dónde se despliega la red | Con PT3: compose en VMs primero, k8s si da tiempo |
| 6 | Miembros de la multifirma | 3 personas del equipo, umbral 2 |
| 7 | ¿Lo acepta el profesor como alcance de PT5? | Confirmar antes de empezar |

---

## 8. Plan por fases

| Fase | Contenido | Entregable | Estimación |
|---|---|---|---|
| 0 | Validar alcance (profesor, PT2, PT3); limpiar el código de §1 | Repo limpio, decisiones de §7 cerradas | 0,5 semanas |
| 1 | `EcoToken` básico: roles, `rewardRecycling` por material, límites, pausa + tests + cobertura | Contrato con 100 % de cobertura sobre Hardhat local | 1 semana |
| 2 | Red Besu QBFT en local (compose), permisos, despliegue de `EcoToken` en ella | Criterios de §2.6 (salvo Blockscout y Grafana) | 1 semana |
| 3 | Vales EIP-712, canje con firma, registro de tiendas + tests | Contrato completo | 1 semana |
| 4 | Multifirma + timelock, Foundry (fuzz e invariantes), Slither, job de CI | CI en verde con el contrato | 1 semana |
| 5 | Blockscout + Prometheus/Grafana; despliegue en VMs con PT3 | Red operativa y observable | 1 semana |
| 6 | Integración con PT2 (gateway, worker) y PT4 (wallet, canje); ensayo de la demo | Flujo completo de punta a punta | 1–1,5 semanas |
| — | Extras de §6 | Opcional | — |

Las fases 1 y 2 son independientes y se pueden hacer en paralelo. La 6 depende de PT2 y PT4: conviene
pasarles la interfaz de §5 en cuanto termine la fase 1.

---

## 9. Riesgos

| Riesgo | Mitigación |
|---|---|
| Configurar Besu lleva más de lo previsto | Empezar con 4 nodos en un solo host; repartir en VMs al final |
| Desajuste entre la versión de la EVM y la del compilador | Fijar `evmVersion` y las forks del genesis (§2.3, paso 2) |
| Se pierden las claves de los validadores | Copia cifrada fuera del repo; procedimiento de recuperación documentado |
| PT2 no llega a integrar el gateway | Script `scripts/reward-worker.js` propio que lee los depósitos de la API y acuña: la demo sale igual |
| Se roba la clave de `MINTER_ROLE` | Límites diarios + pausa + rotación del rol vía multisig/timelock |
| Demasiado alcance | Las fases 1, 2 y 4 son el mínimo defendible; 3 y 5 dan el valor; §6 es opcional |

---

## 10. Estructura final de `pt5-blockchain/`

```
pt5-blockchain/
├── contracts/
│   ├── EcoToken.sol
│   ├── EcoMultisig.sol
│   └── (EcoBadges.sol)            # extra opcional
├── test/                          # Hardhat (unitarios)
├── test-foundry/                  # fuzzing e invariantes
├── scripts/
│   ├── deploy-ecochain.js         # despliega EcoToken + multisig + timelock y reparte roles
│   └── reward-worker.js           # alternativa si PT2 no integra a tiempo
├── network/                       # Besu QBFT (§2.3)
├── explorer/                      # Blockscout (§2.5)
├── monitoring/                    # Prometheus + Grafana (§2.5)
├── abi/                           # EcoToken.json para PT2 y PT4
├── DESIGN.md                      # reescrito con este alcance
└── README.md
```
