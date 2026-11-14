# Diseño técnico de EcoChain DPP - PT5

## 1. Alcance

PT5 proporciona el registro blockchain del ciclo de vida de un producto y la recompensa de reciclaje. El contrato actual está pensado para demostración y desarrollo local con Hardhat.

PT5 no realiza estas tareas:

- validar completamente un JWT o un DID;
- clasificar imágenes;
- decidir si un depósito es válido;
- guardar el DPP completo, imágenes o datos personales;
- servir directamente la interfaz del ciudadano.

Esas responsabilidades pertenecen principalmente a PT6, PT1, PT2 y PT4.

## 2. Estado actual del sistema

| Elemento | Estado actual |
| --- | --- |
| Red | Red privada propia: Besu + QBFT, 4 validadores + nodo RPC, chainId `202611`, JSON-RPC en `http://127.0.0.1:8545` (ver `RED_PRIVADA.md`) |
| Solidity | `0.8.24` |
| Contrato | `EcoChainRegistry` |
| Token | ERC-20 `ECO`, 0 decimales |
| Empresas | Varias cuentas con `RELAYER_ROLE` y `companyId` |
| Firma de credenciales | `ecrecover` con emisores autorizados |
| Recompensa | Mint una vez por `dppKey`; la demo usa 10 ECO |
| ABI para backend | `abi/EcoChainRegistry.json` |
| Deploy | `scripts/deploy.js` (`npm run deploy:ecochain`) |
| Configuración generada | `deployments/ecochain.json`, no versionada |

La red privada conserva la cadena entre reinicios; `npm run network:reset` la borra y obliga a desplegar de nuevo.

## 3. Modelo de datos

### 3.1 Producto

El backend deriva una clave estable del producto:

```text
productId = credentialSubject.id
dppKey = keccak256(productId)
```

`dppKey` es un `bytes32` y no contiene el texto original. Todas las etapas de un mismo producto deben usar exactamente el mismo `dppKey`.

### 3.2 Etapa

Una etapa se identifica por:

```text
(dppKey, version)
```

El contrato guarda la siguiente estructura:

```text
DppStep {
    version:    uint16
    companyId:  bytes32
    stepType:   bytes32
    dataDigest: bytes32
    recordedAt: uint64
    recordedBy: address
}
```

Significado:

- `version`: número de orden técnico de la etapa.
- `companyId`: identificador estable de la empresa responsable.
- `stepType`: categoría de etapa: `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`, `SOLD`, `REUSED` o `RECYCLED` (catálogo acordado con PT2).
- `dataDigest`: hash de los datos detallados almacenados fuera de la cadena.
- `recordedAt`: timestamp del bloque que incluyó la transacción.
- `recordedBy`: cuenta Ethereum que envió la transacción.

El contrato no obliga a que las versiones sean consecutivas. PT2 debe decidir qué etapas son válidas y en qué orden.

### 3.3 Hashes de credenciales

Para un JWT recibido sin modificarlo:

```text
credentialDigest = sha256(JWT completo)
signingHash      = sha256(base64url(header) + "." + base64url(payload))
```

`credentialDigest` prueba la integridad del JWT completo. `signingHash` es el valor que se utiliza para recuperar la dirección que firmó la credencial.

La firma compacta JWS contiene `r || s`. Como normalmente no incluye `v`, PT2 prueba `v = 27` y `v = 28` y conserva el valor que recupera el emisor esperado.

El contrato no recibe el JWT completo ni el `signingInput`; recibe hashes y la firma separada para reducir datos en calldata.

## 4. Contrato y almacenamiento

### 4.1 Herencia

`EcoChainRegistry` hereda:

- `ERC20` de OpenZeppelin para el token ECO.
- `AccessControl` de OpenZeppelin para administrar permisos.

### 4.2 Variables principales

| Variable | Tipo | Uso |
| --- | --- | --- |
| `RELAYER_ROLE` | `bytes32` | Permiso de escritura de empresas |
| `_anchors` | `mapping(bytes32 => mapping(uint16 => bytes32))` | Digest por producto y versión |
| `signerOf` | `mapping(bytes32 => mapping(uint16 => address))` | Firmante recuperado por etapa |
| `_steps` | `mapping(bytes32 => DppStep[])` | Historial ordenado de etapas |
| `recycled` | `mapping(bytes32 => bool)` | Evita recompensas repetidas |
| `trustedIssuers` | `mapping(address => bool)` | Emisores de credenciales autorizados |
| `companyIdOf` | `mapping(address => bytes32)` | Empresa asociada a cada cuenta |
| `registeredCompanies` | `mapping(bytes32 => bool)` | IDs de empresa registrados |

### 4.3 Constructor

```solidity
constructor(address relayer, bytes32 companyId)
```

Durante el deploy:

1. `msg.sender` recibe `DEFAULT_ADMIN_ROLE`.
2. `relayer` queda asociado a `companyId`.
3. `relayer` recibe `RELAYER_ROLE`.
4. Se inicializa el ERC-20 con nombre `EcoChain Token` y símbolo `ECO`.

El despliegue usa la cuenta `admin` y registra las empresas de `config/entities.json`, cada una con
su cuenta de transacciones y `companyId = keccak256(DID)`:

```text
admin      -> DEFAULT_ADMIN_ROLE
platform   -> keccak256("did:web:api.ecochain.local:v1:platform")  (constructor; recordRecycling)
hacendado  -> keccak256(DID de Hacendado)
caljordi   -> keccak256(DID de Cal Jordi)
puntverd   -> keccak256(DID del Punt Verd)
```

## 5. Permisos

### 5.1 Admin

`DEFAULT_ADMIN_ROLE` puede:

- registrar o revocar emisores mediante `setIssuer`;
- registrar o revocar cuentas de empresas mediante `setCompany`.

### 5.2 Empresa / relayer

Una cuenta de empresa tiene `RELAYER_ROLE` y puede:

- registrar etapas con `anchorDpp`;
- registrar etapas firmadas con `anchorDppSigned`;
- registrar reciclajes con `recordRecycling`.

La cuenta solo puede utilizar el `companyId` que tiene asociado:

```text
companyIdOf[msg.sender] == companyId enviado
```

### 5.3 Ciudadano

El ciudadano no recibe permisos de escritura. Su dirección se usa como destinataria del token ECO.

Las lecturas de una blockchain no son privadas. La API puede mostrar solo el resultado final, pero un usuario con acceso al nodo podría inspeccionar el historial público. Los datos sensibles deben quedarse fuera de la cadena.

## 6. Interfaz pública exacta

### Escrituras de administración

```solidity
setIssuer(address issuer, bool trusted)
setCompany(bytes32 companyId, address account, bool enabled)
```

### Escrituras de empresa

```solidity
anchorDpp(
    bytes32 dppKey,
    uint16 version,
    bytes32 companyId,
    bytes32 stepType,
    bytes32 dataDigest
)
```

Registra un digest después de que PT2 haya validado la credencial fuera de la cadena.

```solidity
anchorDppSigned(
    bytes32 dppKey,
    uint16 version,
    bytes32 credentialDigest,
    bytes32 companyId,
    bytes32 stepType,
    bytes32 signingHash,
    uint8 v,
    bytes32 r,
    bytes32 s
)
```

Recupera el firmante con `ecrecover` y exige que esté en `trustedIssuers`.

```solidity
recordRecycling(bytes32 dppKey, address citizen, uint256 amount)
```

Marca el DPP como reciclado y acuña `amount` ECO. Falla si el DPP ya aparece en `recycled`.

### Lecturas

```solidity
getAnchor(bytes32 dppKey, uint16 version) returns (bytes32)
getStep(bytes32 dppKey, uint16 version) returns (DppStep)
getSteps(bytes32 dppKey) returns (DppStep[])
getLatestStep(bytes32 dppKey) returns (DppStep)
signerOf(bytes32 dppKey, uint16 version) returns (address)
recycled(bytes32 dppKey) returns (bool)
balanceOf(address account) returns (uint256)
```

Las funciones de lectura no modifican el estado.

## 7. Eventos

El contrato emite:

```solidity
DppAnchored(
    bytes32 indexed dppKey,
    uint16 version,
    bytes32 indexed companyId,
    bytes32 stepType,
    bytes32 digest,
    address indexed recordedBy
)
```

Se emite después de guardar una etapa.

```solidity
Recycled(bytes32 indexed dppKey, address indexed citizen, uint256 amount)
```

Se emite después de acuñar la recompensa.

```solidity
IssuerSet(address indexed issuer, bool trusted)
CompanySet(bytes32 indexed companyId, address indexed account, bool enabled)
```

PT2 puede guardar el hash de transacción y utilizar los eventos para auditoría o indexación.

## 8. Flujos de negocio

### 8.1 Registro de una etapa

```text
PT2 recibe DPP
    -> PT6 valida JWT, DID y firma
    -> PT2 calcula dppKey y digest
    -> PT2 selecciona companyId, stepType y version
    -> cuenta de empresa llama anchorDppSigned
    -> contrato valida rol, empresa, firma y duplicado
    -> contrato guarda etapa y emite DppAnchored
    -> PT2 guarda anchorTxHash
```

### 8.2 Reciclaje

```text
PT4 inicia depósito
    -> PT1 clasifica la imagen y envía el depósito a PT2 con materialCategory
    -> PT2 comprueba reglas de negocio
    -> PT2 comprueba que no esté reciclado
    -> cuenta de empresa llama recordRecycling
    -> contrato marca recycled[dppKey] = true
    -> contrato acuña ECO
    -> contrato emite Recycled
    -> PT2 guarda rewardTxHash y estado confirmado
```

## 9. Invariantes y errores

El contrato garantiza:

- una etapa no puede repetirse para el mismo `dppKey` y `version`;
- una cuenta no puede escribir usando el `companyId` de otra empresa;
- una empresa no registrada no puede escribir;
- un emisor revocado no puede validar una etapa firmada;
- un DPP no puede recibir dos recompensas;
- no se aceptan hashes vacíos;
- no se acepta una dirección de ciudadano cero.

Mensajes principales:

| Mensaje | Causa |
| --- | --- |
| `already anchored` | La etapa ya existe |
| `company mismatch` | La cuenta y el `companyId` no coinciden |
| `untrusted signer` | Firma inválida o emisor no autorizado |
| `already recycled` | El DPP ya recibió recompensa |
| `empty digest` | Digest cero |
| `zero address` | Ciudadano inválido |
| `step not found` | No existe la versión solicitada |
| `AccessControlUnauthorizedAccount` | Falta el rol requerido |

## 10. Decisiones fuera de cadena

PT2 debe resolver fuera del contrato:

- qué significa cada `stepType`;
- si las versiones deben ser consecutivas;
- si una empresa puede registrar una etapa concreta;
- qué datos se guardan fuera de la cadena;
- cuánto se recompensa cada reciclaje;
- estados `PENDING`, `CONFIRMED` y `FAILED`;
- reintentos e idempotencia de transacciones;
- qué información ve el ciudadano.

El contrato actual recibe `amount`: la API lo calcula según el material (pila 20, ropa 15, metal 10, vidrio 10, plástico 5, cartón 3). Fijarlo en el contrato está propuesto (AMPLIACIONES.md §3.2).

## 11. Limitaciones y evolución futura

- El contrato permite registrar reciclaje aunque no exista una etapa previa.
- No existe todavía un catálogo on-chain de emisores DID (`didHash`, `registerIssuer`, `revokeIssuer`, `issuerOf`).
- Todo ciudadano tiene wallet (la suya o una que genera la API), así que no hace falta recompensa pendiente.
- El contrato no oculta datos públicos; la privacidad depende de guardar solo hashes.
- `getStep` busca linealmente dentro del historial.
- La red privada corre de momento en una sola máquina; repartirla entre las VMs está pendiente con PT3.
- La dirección del contrato depende de cada despliegue (`deployments/ecochain.json`, no versionado).
- `recordRecycling` no fija el importe por material dentro del contrato.

La siguiente evolución puede añadir registro de emisores DID, una política explícita de wallet del ciudadano y un despliegue compartido en Sepolia o en una red privada.

## 12. Validación

```bash
npm run compile
npm test
```

El estado validado del prototipo es compilación correcta y `8 passing`.
