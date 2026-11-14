# Reporte PT5 — Red privada EVM propia (Besu + QBFT)

> Fecha: 14/11/2026. Corresponde a la ampliación A de [AMPLIACIONES.md](AMPLIACIONES.md) (fase 2).
> Todo lo marcado como *verificado* se ha ejecutado de verdad con Besu 26.10.2 en modo local.

## 1. Resumen

Hasta ahora el contrato se ejecutaba en la **red de Hardhat**: un único proceso que simula una
blockchain, sin consenso, con cuentas públicas de prueba, y que se borra al pararlo.

Ahora se ejecuta en **nuestra propia red blockchain**:

- **5 nodos Hyperledger Besu**: 4 **validadores**, que producen los bloques, y 1 **nodo RPC**, la
  puerta de entrada para la API y las herramientas.
- **Consenso QBFT**: los validadores votan cada bloque. La red sigue funcionando con uno caído.
- **Red con permisos**: solo entran nuestros nodos, y solo nuestras cuentas (`admin` y `platform`)
  pueden enviar transacciones.
- **Gas gratis**, identificador propio (**chainId 202611**) y **cadena persistente**.
- Dos formas de ejecutarla con la **misma configuración**: procesos locales o Docker.

**Qué no cambia:**
- El contrato (`EcoChainRegistry`) y sus tests, que siguen pasando (8 de 8).
- **Hardhat se sigue usando como herramienta**: compila, ejecuta los tests en su red en memoria (es
  más rápido) y despliega. Lo que se sustituye es la red de Hardhat como sitio donde vive el contrato.

---

## 2. Por qué una red privada y no Hardhat

| | Red de Hardhat (antes) | Red privada EcoChain (ahora) |
|---|---|---|
| Nodos | 1 proceso | 5 nodos independientes conectados por P2P |
| Consenso | Ninguno: se crea un bloque por transacción | QBFT: los 4 validadores votan cada bloque |
| Tolerancia a fallos | Si cae el proceso, no hay red | Sigue con 3 de 4 validadores |
| Persistencia | Se borra al pararla | La cadena se guarda en disco |
| Quién escribe | Cualquiera (20 cuentas con claves públicas) | Solo las cuentas de la allowlist |
| Quién se conecta | — | Solo los nodos de la allowlist |
| Identidad | chainId 31337 (el de todo el mundo) | chainId 202611 (propio) |
| Uso real | Desarrollo y tests | Modelo de los consorcios (Alastria, EBSI) |

Es el mismo tipo de red que montaría un consorcio real: los participantes se conocen, no se paga
por usarla y no depende de una red pública como Ethereum o Sepolia.

---

## 3. Arquitectura

```
                    Red P2P (devp2p) — malla completa, solo nodos autorizados
   ┌─────────────┬─────────────┬─────────────┬─────────────┬───────────────┐
   │ validator1  │ validator2  │ validator3  │ validator4  │   rpcnode     │
   │ (bootnode)  │             │             │             │ (no valida)   │
   │ RPC :8546   │ RPC :8547   │ RPC :8548   │ RPC :8549   │ RPC :8545 ◄───┼── Hardhat, scripts,
   │ métr :9545  │ métr :9546  │ métr :9547  │ métr :9548  │ métr :9549    │   API PT2 (futuro),
   └─────────────┴─────────────┴─────────────┴─────────────┴───────────────┘   explorador
        produce y vota bloques (QBFT)                       recibe y difunde transacciones,
                                                            sirve lecturas; no vota
```

- **Validadores:** guardan la cadena completa, se turnan para proponer bloques y votan los de los
  demás. Su RPC solo sirve para administrarlos (votar validadores, ver peers).
- **Nodo RPC:** también guarda la cadena completa y ejecuta todas las transacciones, pero no vota.
  Así los validadores nunca están expuestos a clientes. Si alguien satura el RPC, el consenso sigue.
- **Todos los puertos escuchan solo en 127.0.0.1.** Nada es accesible desde fuera de la máquina.

---

## 4. Cómo funciona por dentro

### 4.1 El genesis: el bloque 0 y las reglas de la red

`generate.sh` parte de [`network/qbftConfigFile.json`](network/qbftConfigFile.json) y genera
`data/genesis.json`. Todos los nodos tienen que arrancar con **exactamente el mismo genesis**: si
cambia un solo byte, su bloque 0 tiene otro hash y no se reconocen como la misma red.

| Campo | Valor | Qué hace |
|---|---|---|
| `chainId` | 202611 | Identifica la red. Va dentro de cada transacción firmada, así que una transacción de otra red no se puede reutilizar aquí (protección *replay*, EIP-155) |
| `berlinBlock`, `londonBlock`, `shanghaiTime`, `cancunTime` | 0 | Versiones de las reglas de Ethereum (*forks*) activas desde el inicio. Definen qué instrucciones entiende la EVM. Por eso `hardhat.config.js` compila con `evmVersion: "cancun"`: si el compilador usara una instrucción más nueva que la red, el despliegue fallaría |
| `zeroBaseFee` | true | La comisión base de cada bloque es 0 (gas gratis, ver §4.6) |
| `qbft.blockperiodseconds` | 2 | Un bloque cada 2 s |
| `qbft.requesttimeoutseconds` | 4 | Si en 4 s no hay bloque, se cambia de ronda (ver §4.4) |
| `qbft.epochlength` | 30000 | Cada 30.000 bloques se descartan los votos de validadores pendientes |
| `extraData` | (RLP) | **La lista inicial de validadores.** La calcula Besu con las direcciones de los 4 validadores |
| `alloc` | admin y platform | Saldo inicial de 1.000.000 ETH de esta red para cada una. Con gas gratis no se gasta, pero evita fallos si alguna herramienta calcula comisiones distintas de 0 |
| `gasLimit` | muy alto | Máximo de gas por bloque: no es un límite en la práctica |
| `mixHash` | constante fija | Valor que exige el protocolo BFT de Besu |

### 4.2 Identidades: claves de nodo y cuentas

Hay **dos tipos de clave**, y conviene no confundirlas:

| Tipo | Ficheros | Para qué |
|---|---|---|
| **Clave de nodo** (una por nodo) | `data/validatorN/key`, `data/rpcnode/key` | Identifica al nodo en la red P2P y cifra sus conexiones. En un validador, además **firma sus votos y bloques**: su dirección es la que aparece en la lista de validadores |
| **Cuenta** (Ethereum) | `data/accounts/admin.key`, `platform.key` | Firma **transacciones**: desplegar el contrato, acuñar tokens… |

Las dos son claves secp256k1, la misma curva que todo Ethereum (y que las firmas ES256K de PT2).
La dirección es siempre `keccak256(clave pública)[últimos 20 bytes]`.

El **enode** es la "dirección postal" de un nodo: `enode://<clave pública>@<IP>:<puerto>`. Así un
nodo sabe a quién conecta y puede comprobar que al otro lado está quien dice ser.

### 4.3 Cómo se conectan los nodos

1. Cada nodo arranca con `--static-nodes-file`, la lista de los 5 enodes, e intenta conectarse a
   todos. El resultado es una **malla completa**: cada nodo tiene 4 peers.
2. `validator1` hace además de **bootnode**: los demás lo usan como primer contacto.
3. Al conectar, cada nodo comprueba que el otro está en `nodes-allowlist`. Un nodo desconocido es
   rechazado aunque conozca la red.

En la primera versión se usaba solo el bootnode más el descubrimiento automático, y `validator1`
se quedaba con un único peer. La lista de static nodes lo arregla, y es lo habitual en una red con
permisos, donde todos los nodos se conocen de antemano.

### 4.4 Consenso QBFT: cómo se decide cada bloque

QBFT (*QBFT Byzantine Fault Tolerance*) es un consenso de tipo **BFT**: un grupo conocido de
validadores vota. No se "mina" (sin Proof of Work) ni se apuesta dinero (sin Proof of Stake).

Para cada bloque:

```
1. PROPOSE   El proponente del turno (rota entre los 4) arma un bloque con las transacciones
             pendientes y lo envía a los demás.
2. PREPARE   Cada validador comprueba el bloque (firmas, ejecución) y anuncia "lo acepto".
3. COMMIT    Cuando un validador ve suficientes PREPARE, firma un COMMIT.
4. Con suficientes COMMIT, el bloque es definitivo: todos lo añaden a su cadena.
```

**¿Cuántos son "suficientes"?** El quórum es ⌈2n/3⌉. Con n = 4, hacen falta **3 votos**. De ahí:

| Validadores activos | ¿Hay quórum? | Resultado |
|---|---|---|
| 4 de 4 | Sí | Normal: 1 bloque cada 2 s |
| 3 de 4 | Sí (justo) | Sigue, algo más lenta (ver abajo) |
| 2 de 4 | No | Se para: no se producen bloques, pero **nunca** se crea un bloque inválido |

La red tolera f = ⌊(n−1)/3⌋ = **1 validador caído o malicioso**. Para tolerar 2 harían falta 7.

**Finalidad inmediata:** un bloque aceptado ya no se revierte nunca, a diferencia de Ethereum
público, donde hay que esperar varios bloques. Para la API, una transacción está confirmada en
cuanto se incluye en un bloque.

**Rondas y timeouts.** Si el proponente del turno está caído, los demás esperan
`requesttimeoutseconds` (4 s), cambian de **ronda** y el turno pasa al siguiente. Si la ronda
también falla, la espera **se duplica** (4 s, 8 s, 16 s…). Esto explica dos cosas medidas en §9:
- Con 3 de 4 se producen menos bloques: una de cada cuatro veces toca esperar 4 s al proponente caído.
- Tras perder el quórum, la recuperación tarda decenas de segundos: los validadores van por una ronda alta.

**Gobierno: cambiar los validadores.** La lista no es fija. Un validador vota con
`qbft_proposeValidatorVote(dirección, añadir|quitar)` y mete su voto en los bloques que propone.
Cuando más de la mitad de los validadores actuales ha votado lo mismo, el cambio se aplica. Lo
gestiona [`network/qbft.sh`](network/qbft.sh).

### 4.5 Permisos

Cada nodo lee su `permissions.toml`, que se genera a partir de `data/permissions-<modo>.toml`:

```toml
nodes-allowlist=["enode://…@127.0.0.1:30303", …]   # quién puede conectarse
accounts-allowlist=["0x<admin>", "0x<platform>"]      # quién puede enviar transacciones
```

- **Nodos:** protege la red P2P. Nadie puede añadir un nodo propio para espiar o desordenar la red.
- **Cuentas:** cuando llega una transacción, el nodo comprueba su firmante. Si no está en la lista
  la rechaza con `Sender account not authorized to send transactions` y no entra en ningún bloque.
  Las **lecturas** (`balanceOf`, `recycled`…) no son transacciones: siguen abiertas.

Esto encaja con el modelo de AMPLIACIONES.md §3.5: los ciudadanos nunca envían transacciones, la
plataforma lo hace por ellos.

### 4.6 Gas gratis

En Ethereum cada transacción paga `gas usado × precio del gas`. Aquí:

- `zeroBaseFee: true` en el genesis: la comisión base es 0;
- `--min-gas-price=0` en cada nodo: los validadores aceptan transacciones con precio 0;
- `gasPrice: 0` en `hardhat.config.js`: Hardhat las envía a precio 0.

El **gas se sigue contando**: limita cuánto cómputo cabe en un bloque y mide el coste de cada
función. Simplemente no se paga. El spam lo evita la allowlist de cuentas, no el precio.

### 4.7 Qué expone cada nodo por JSON-RPC

| Nodo | APIs | Para qué |
|---|---|---|
| rpcnode | `ETH, NET, WEB3, QBFT, TXPOOL` | Enviar transacciones y leer el estado (lo que usan Hardhat y la API); consultar validadores |
| validadores | lo anterior + `ADMIN, PERM` | Gestión: peers, permisos y voto de validadores |

`--host-allowlist` solo acepta peticiones dirigidas a `localhost`, `127.0.0.1` o el nombre del
propio nodo. Además, los puertos se publican solo en 127.0.0.1.

---

## 5. Recorrido de una transacción: `recordRecycling`

Esto es lo que pasa al ejecutar `npm run interact:ecochain`:

```
scripts/interact.js (ethers)
  │ 1. Construye la transacción: to = contrato, data = recordRecycling(dppKey, ciudadano, 10)
  │    codificado con el ABI, chainId = 202611, gasPrice = 0, nonce de platform.
  │ 2. La firma con la clave de platform (secp256k1).
  ▼
rpcnode :8545  ── eth_sendRawTransaction
  │ 3. Comprueba la firma → firmante = platform → ¿está en accounts-allowlist? Sí.
  │ 4. La guarda en su txpool y la difunde por P2P a los validadores.
  ▼
validador proponente del turno
  │ 5. La incluye en el siguiente bloque y ejecuta el contrato en su EVM:
  │      onlyRole(RELAYER_ROLE) ✓ → require(!recycled) ✓ → recycled = true → _mint(+10) → emit
  │ 6. PROPOSE → PREPARE → COMMIT con los otros validadores (3 de 4).
  ▼
los 5 nodos
  │ 7. Importan el bloque y re-ejecutan la transacción: todos llegan al mismo estado.
  ▼
scripts/interact.js
    8. tx.wait() recibe el recibo (bloque, gas usado, evento Recycled).
       Con finalidad inmediata, ya es definitivo.
```

Si el `require` fallara en el paso 5, la transacción quedaría registrada como **revertida**: entra
en el bloque, pero sin ningún cambio de estado.

---

## 6. Cómo interactúa con el resto del proyecto

| Quién | Cómo se conecta | Estado |
|---|---|---|
| **Hardhat** | Red `ecochain` en [`hardhat.config.js`](hardhat.config.js): URL del nodo RPC, chainId 202611, cuentas admin y platform leídas de `network/data/accounts/` o de `ECOCHAIN_ADMIN_KEY` / `ECOCHAIN_PLATFORM_KEY` | Hecho |
| **Scripts** | `deploy.js` despliega y guarda `deployments/ecochain.json`; `interact.js` hace la demo; `check-network.js` comprueba la red | Hecho |
| **PT2 (API)** | Su futuro `BlockchainGateway` hablará solo con el nodo RPC (`http://127.0.0.1:8545`, o `http://rpcnode:8545` desde un contenedor de la misma red), firmando con la cuenta `platform` y `gasPrice = 0`. README §2 tiene la configuración | Pendiente (lo hace PT2) |
| **PT3 (infra)** | [`network/docker-compose.yml`](network/docker-compose.yml) para levantar la red en las VMs | Escrito, sin probar en Docker (§9.2) |
| **PT4 (web)** | Más adelante: añadir la red a MetaMask (`wallet_addEthereumChain`, chainId 202611) para ver el saldo | Pendiente (AMPLIACIONES §5.2) |
| **Tests** | Siguen usando la red en memoria de Hardhat: son tests del contrato, no de la red, y así tardan menos de un segundo | Sin cambios |

---

## 7. Ficheros nuevos y modificados

| Fichero | Qué hace |
|---|---|
| `network/qbftConfigFile.json` | Plantilla del genesis (§4.1) |
| `network/generate.sh` | Genera las claves de los 4 validadores (con `besu operator generate-blockchain-config`), la del nodo RPC, las cuentas admin y platform, el genesis con su saldo, permisos y static nodes de cada modo, y `network.env` con direcciones y enodes. No pisa una red existente sin `--force` |
| `network/besu-node.sh` | **La configuración de un nodo**, compartida por los dos modos: puertos según el modo, APIs según el tipo de nodo, permisos, static nodes y bootnode. Cada nodo trabaja en `data/run-<modo>/<nodo>/`, con su propia copia de los permisos (Besu puede reescribirla) |
| `network/local.sh` | Arranca, para y supervisa los 5 nodos como procesos (pid y log en `data/run-local/`) |
| `network/docker-compose.yml` | Los 5 nodos en contenedores con IPs fijas (172.30.20.11–15). Ejecuta el mismo `besu-node.sh` |
| `network/qbft.sh` | Lista validadores, vota y retira votos |
| `network/README.md` | Guía rápida de uso |
| `scripts/check-network.js` | Comprueba chainId, validadores, ritmo de bloques, saldos y rechazo de una cuenta no autorizada |
| `scripts/deploy.js` | Reescrito: despliegue genérico (admin despliega, platform es la cuenta relayer `PLATFORM`) |
| `scripts/interact.js` | Reescrito: la demo, que se puede repetir sin errores (salta lo ya hecho) |
| `hardhat.config.js` | Red `ecochain`, `evmVersion: "cancun"`; se quitan `localhost` y Sepolia |
| `package.json` | Comandos `network:*`, `deploy:ecochain`, `interact:ecochain` |
| `scripts/deploy-local.js`, `scripts/interact-local.js` | Eliminados (sustituidos por los genéricos) |
| `README.md`, `DESIGN.md`, `GUIA_IMPLEMENTACION.md` | Actualizadas las partes de la red |

---

## 8. Cómo usarlo

```bash
cd pt5-blockchain
npm run network:generate     # una vez
npm run network:start        # 5 nodos en local; espera a que haya bloques
npm run network:check        # ¿está sana la red?
npm run deploy:ecochain      # despliega el contrato
npm run interact:ecochain    # demo: anclaje, reciclaje, saldo
npm run network:stop
```

Con Docker: `cd network && HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose up -d`. Los demás comandos no
cambian, porque los puertos del host son los mismos.

Demos de la red (tolerancia a fallos y votación): [`network/README.md`](network/README.md#demos).

---

## 9. Resultados

### 9.1 Verificado (modo local, Besu 26.10.2, Java 25)

Los números de bloque y las direcciones son los de esta ejecución; cambian al generar otra red.

| Prueba | Resultado |
|---|---|
| Descarga de Besu | `sha256` comprobado contra el publicado |
| Arranque | 5 nodos en marcha y primer bloque en unos 20 s |
| Identidad | `eth_chainId` = `0x31773` (202611) |
| Conectividad | Malla completa: **4 peers en cada nodo** |
| Ritmo | 3 bloques en 6 s: **uno cada 2,0 s** |
| Validadores | 4, los del genesis; tolerancia calculada: 1 |
| Permisos de cuenta | Cuenta aleatoria rechazada: `Sender account not authorized to send transactions` |
| Tests del contrato | `npm test`: **8 passing** (con `evmVersion: cancun`) |
| Despliegue | `EcoChainRegistry` desplegado en el bloque 47, emisor de demo registrado |
| Anclaje firmado | `anchorDppSigned` en el bloque 50 (218.527 de gas); `ecrecover` recupera `0xA17E…66E1`, la clave ES256K de PT2 |
| Reciclaje | `recordRecycling` en el bloque 51 (96.282 de gas): el ciudadano tiene 10 ECO |
| Repetir la demo | No se duplica nada: "ya estaba registrado" y "ya cobró su recompensa"; el saldo sigue en 10 |
| Persistencia | Tras parar y arrancar la red, la cadena sigue (bloque 140 en adelante) con el contrato y el saldo intactos |
| **Tolerancia a fallos** | 4/4: 5 bloques en 10 s · 3/4: 3 bloques en 10 s (el proponente caído cuesta un timeout) · 2/4: **0 bloques** (sin quórum, se para sin corromperse) · al volver al 3/4 se recupera en 35 s (bloque aceptado en la ronda 3, por los timeouts crecientes) · 4/4 de nuevo: 5 bloques en 10 s |
| **Votación** | `vote remove validator4`: la lista pasa a 3 validadores en menos de 12 s · `vote add`: vuelve a 4 · `discard` deja los votos pendientes vacíos |

### 9.2 No verificado

- **Docker.** En esta máquina no hay Docker. Se ha comprobado que el YAML es válido, que la imagen
  `hyperledger/besu:26.10.2` existe (con `bash` y `besu` en el PATH) y que `besu-node.sh` genera
  los argumentos correctos en modo `docker`. Como los dos modos comparten el mismo script, lo que
  cambia respecto a lo probado son las IPs y los puertos. Aun así, la primera vez hay que
  levantarlo y pasar `npm run network:check`.
- **Varias máquinas.** Todo corre en un solo host. Repartir los nodos entre las VMs (con PT3)
  requiere poner las IPs reales en los enodes y abrir el puerto P2P entre ellas.

---

## 10. Seguridad

- **Claves privadas:** todas en `network/data/`, con permisos `600` e ignoradas por Git
  (comprobado con `git check-ignore`). En un servidor, las de cuenta deberían ir en Secrets
  (`ECOCHAIN_ADMIN_KEY`, `ECOCHAIN_PLATFORM_KEY`) y no en ficheros.
- **Superficie expuesta:** solo 127.0.0.1. Los validadores no atienden a clientes; la API usará el
  nodo RPC.
- **Quien controle 2 de los 4 validadores puede parar la red.** Para crear bloques inválidos haría
  falta controlar 3. En la demo los 4 son nuestros; en un consorcio real cada participante tendría
  el suyo.
- **Sigue abierto en el contrato:** cualquier cuenta con `RELAYER_ROLE` puede acuñar cantidades
  arbitrarias (`recordRecycling`). En esta red solo `platform` tiene ese rol y solo ella y `admin`
  pueden enviar transacciones, lo que reduce el riesgo, pero el arreglo de verdad es el contrato
  `EcoToken` (AMPLIACIONES §3, fase 1).

## 11. Siguientes pasos

1. Probar `docker compose up` y repartir los nodos entre las VMs (con PT3).
2. Fase 1: contrato `EcoToken` (rol propio para acuñar, recompensa por material, límites, pausa).
3. Blockscout como explorador y Prometheus + Grafana con las métricas (puertos 9545–9549, ya activas).
4. Job de CI que arranque la red y ejecute `network:check` y la demo.
