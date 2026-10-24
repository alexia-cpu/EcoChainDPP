# EcoChain DPP - Blockchain (PT5)

Este paquete contiene el smart contract que registra el ciclo de vida de un producto y emite la recompensa de reciclaje. El entorno actual es **Hardhat local**: no se necesita Sepolia, ETH real, RPC externo ni una clave privada.

La blockchain guarda una prueba verificable de cada etapa. Los datos completos del DPP y los datos ambientales deben permanecer en PT2 o en su base de datos; en el contrato se guarda su hash.

## 1. Guía rápida para PT2

### Instalación

Desde `pt5-blockchain/`:

```bash
nvm use
npm install
```

Si no está instalada la versión de Node indicada:

```bash
nvm install
nvm use
```

### Arrancar la blockchain local

Usar dos terminales.

Terminal 1:

```bash
npm run node
```

Esto inicia el JSON-RPC local en:

```text
http://127.0.0.1:8545
```

Hardhat crea cuentas de prueba con ETH ficticio. Esas cuentas y sus claves solo sirven para esta red local y son públicas.

Terminal 2:

```bash
npm run deploy:local
```

El deploy hace automáticamente lo siguiente:

- cuenta 0: admin;
- cuenta 1: empresa `COMPANY_A`;
- cuenta 2: empresa `COMPANY_B`;
- cuenta 3: ciudadano de prueba;
- despliega `EcoChainRegistry`;
- registra las dos empresas;
- autoriza el emisor de los vectores de prueba;
- guarda la dirección en `deployments/localhost.json`.

El fichero `deployments/localhost.json` es generado y está ignorado por Git.

### Ejecutar una interacción de ejemplo

Con el nodo todavía activo:

```bash
npm run interact:local
```

El script usa la empresa A para:

1. registrar una etapa `MANUFACTURE` del DPP de prueba;
2. consultar la última etapa registrada;
3. registrar el reciclaje;
4. emitir 10 ECO al ciudadano de prueba.

Para repetir la demo desde cero, detener `npm run node` y volver a arrancarlo. Al reiniciar Hardhat se borra el estado de la blockchain local.

### Validar el proyecto

```bash
npm run compile
npm test
```

Resultado esperado actual: `8 passing`.

## 2. Integración del backend

PT2 debería encapsular estas operaciones en un `BlockchainGateway`. El resto de la API no debería llamar directamente a `ethers`.

### Configuración del gateway

En desarrollo local:

```text
RPC_URL=http://127.0.0.1:8545
CONTRACT_ADDRESS=<contractAddress de deployments/localhost.json>
CONTRACT_ABI=abi/EcoChainRegistry.json
```

El backend necesita una wallet con una cuenta de empresa registrada. Para las pruebas del deploy local:

```text
Empresa A: cuenta 1 de Hardhat
Empresa B: cuenta 2 de Hardhat
Admin:     cuenta 0 de Hardhat
```

No usar estas claves en producción. Son claves públicas de demostración.

### Identificador del producto

El backend calcula el identificador común del producto:

```text
dppKey = keccak256(productId)
```

Con ethers:

```js
const dppKey = ethers.keccak256(ethers.toUtf8Bytes(productId));
```

El `dppKey` debe ser siempre el mismo para todas las empresas y para todas las etapas del mismo producto.

### Identificador de empresa y tipo de etapa

El contrato compara el `companyId` enviado con el ID asociado a la cuenta que firma la transacción.

Para la demo se usan valores `bytes32` sencillos:

```js
const companyId = ethers.encodeBytes32String("COMPANY_A");
const stepType = ethers.encodeBytes32String("TRANSPORT");
```

En el sistema real, el backend debe mantener un catálogo estable de empresas y tipos de etapa. No conviene cambiar el ID de una empresa una vez que ya ha escrito etapas.

### Hashes que debe calcular PT2

Para un JWT recibido:

```text
credentialDigest = sha256(JWT completo)
signingHash      = sha256(cabecera.payload)
```

El JWT debe conservarse exactamente como llegó, sin volver a serializarlo antes de calcular `credentialDigest`.

El contrato no recibe el JSON completo, el JWT completo ni los datos personales. `credentialDigest` o `dataDigest` funcionan como huella del contenido guardado fuera de la cadena.

### Registrar una etapa sin firma on-chain

Solo una cuenta con `RELAYER_ROLE` y empresa registrada puede hacerlo:

```js
const tx = await registry.connect(companyWallet).anchorDpp(
  dppKey,
  version,
  companyId,
  stepType,
  dataDigest
);
const receipt = await tx.wait();
```

Usar `anchorDpp` únicamente si PT2 ya ha validado completamente la credencial fuera de la cadena.

### Registrar una etapa con firma on-chain

Es la operación recomendada para el flujo normal:

```js
const tx = await registry.connect(companyWallet).anchorDppSigned(
  dppKey,
  version,
  credentialDigest,
  companyId,
  stepType,
  signingHash,
  v,
  r,
  s
);
const receipt = await tx.wait();
```

El contrato recupera el firmante mediante `ecrecover` y exige que esté en `trustedIssuers`. La cuenta de la empresa que envía la transacción debe corresponder al `companyId` indicado.

Después de confirmar la transacción, PT2 debe guardar:

```text
anchorTxHash
dppKey
version
companyId
stepType
credentialDigest
```

### Leer el historial

Para verificar una versión concreta:

```js
const digest = await registry.getAnchor(dppKey, version);
const step = await registry.getStep(dppKey, version);
```

Para obtener todas las etapas:

```js
const steps = await registry.getSteps(dppKey);
```

Para la vista final del ciudadano:

```js
const finalStep = await registry.getLatestStep(dppKey);
```

`getLatestStep` devuelve la última etapa en el orden en que fue registrada. La API debe decidir qué información mostrar al ciudadano.

### Registrar el reciclaje

Después de que PT1 y PT2 acepten el depósito:

```js
const tx = await registry.connect(companyWallet).recordRecycling(
  dppKey,
  citizenAddress,
  10
);
const receipt = await tx.wait();
```

Después de confirmar:

```js
const balance = await registry.balanceOf(citizenAddress);
```

El contrato impide una segunda recompensa para el mismo `dppKey` mediante `recycled[dppKey]`. PT2 debe guardar `reward_tx_hash` y actualizar su estado de `PENDING` a `CONFIRMED` o `FAILED`.

### Flujo recomendado de PT2

1. Recibir el JWT y validar su estructura y firma con PT6.
2. Obtener `productId` y calcular `dppKey`.
3. Guardar el DPP y sus datos completos en la base de datos.
4. Calcular `credentialDigest` y `signingHash`.
5. Registrar la etapa con `anchorDppSigned`.
6. Guardar el hash de transacción después de recibir el recibo.
7. Recibir el depósito y pedir la clasificación a PT1.
8. Aplicar las reglas de negocio de PT2.
9. Si el depósito es válido, llamar a `recordRecycling`.
10. Guardar el hash de recompensa y devolver el resultado a PT4.

## 3. Modelo del contrato

### Producto y etapas

Un producto se identifica mediante `dppKey`. Cada etapa se identifica mediante:

```text
(dppKey, version)
```

La versión es un número de orden técnico. La información relevante está en `DppStep`:

```text
version    -> número de etapa
companyId  -> empresa responsable
stepType   -> fabricación, transporte, venta, reciclaje...
dataDigest -> hash de los datos detallados fuera de la cadena
recordedAt -> timestamp del bloque
recordedBy -> cuenta que envió la transacción
```

Ejemplo:

```text
(dppKey, 1) -> COMPANY_A / MANUFACTURE
(dppKey, 2) -> COMPANY_B / TRANSPORT
(dppKey, 3) -> COMPANY_A / SALE
(dppKey, 4) -> COMPANY_B / RECYCLE
```

El contrato impide repetir la misma versión, pero no obliga a usar versiones consecutivas. PT2 debe controlar el orden y el significado de las etapas.

### Empresas y permisos

El admin utiliza:

```solidity
setCompany(companyId, account, true)
```

Esto hace dos cosas:

1. asocia `account` con `companyId`;
2. concede `RELAYER_ROLE` a `account`.

Para revocar una cuenta:

```solidity
setCompany(companyId, account, false)
```

Una cuenta de empresa solo puede escribir si:

```text
companyIdOf[msg.sender] == companyId enviado
```

El admin también gestiona los emisores autorizados con:

```solidity
setIssuer(issuerAddress, true)
```

### Ciudadanos

Los ciudadanos no reciben `RELAYER_ROLE`. Su dirección solo se usa como destinataria de los tokens ECO.

La blockchain no puede ocultar lecturas. Aunque la API enseñe únicamente el resultado final, cualquier persona con acceso al nodo puede inspeccionar eventos, llamadas de lectura y datos públicos del contrato. Por eso:

- no se deben guardar datos personales ni información detallada en claro;
- `dataDigest` debe apuntar a datos protegidos fuera de la cadena;
- la API debe exponer al ciudadano únicamente el resumen o la etapa final;
- el contrato garantiza integridad, no privacidad.

## 4. Arquitectura del sistema

```text
PT1: imagen y clasificación
          |
          v
PT2: API, reglas de negocio y base de datos
          |\
          | \ calcula hashes y envía transacciones
          v  v
       PT6  EcoChainRegistry en Hardhat
       firma      |
                  | eventos y recibos
                  v
             PT2 guarda tx hashes
                  |
                  v
             PT4 muestra el resultado
```

PT5 no decide si un objeto es reciclable, no analiza imágenes y no guarda el DPP completo. PT2 coordina esas decisiones y PT5 conserva una prueba verificable de lo que el sistema decidió registrar.

## 5. Errores y comportamiento esperado

| Error | Significado |
| --- | --- |
| `already anchored` | La pareja `dppKey + version` ya existe |
| `company mismatch` | La cuenta intenta escribir con el ID de otra empresa |
| `untrusted signer` | El firmante no está autorizado o la firma no corresponde al hash |
| `already recycled` | Ya se emitió la recompensa para ese DPP |
| `AccessControlUnauthorizedAccount` | La cuenta no tiene el rol requerido |
| `empty digest` | Se ha enviado un hash vacío |
| `zero address` | La dirección del ciudadano no es válida |
| `step not found` | No existe esa versión para el DPP |

Las operaciones de blockchain pueden confirmarse después de un tiempo. PT2 debe guardar primero el estado `PENDING`, esperar el recibo y actualizarlo después.

## 6. Seguridad y limitaciones

- Las claves de Hardhat son públicas y solo sirven para pruebas locales.
- Nunca usar las claves de Hardhat ni una clave privada real en producción.
- Nunca subir `.env` ni claves privadas al repositorio.
- La cuenta admin puede registrar o revocar empresas y emisores.
- El contrato no obliga a anclar una etapa antes de registrar el reciclaje.
- El contrato no comprueba que las versiones sean consecutivas.
- El relayer puede enviar datos incorrectos si la API no valida el flujo.
- La blockchain demuestra que un registro no se ha modificado después de publicarse; no demuestra que el dato original fuese verdadero.
- Los datos detallados y personales deben mantenerse fuera de la cadena.
- La red local se reinicia y pierde su estado al detener Hardhat.

## 7. Archivos importantes

| Archivo | Uso |
| --- | --- |
| `contracts/EcoChainRegistry.sol` | Contrato de etapas, empresas y recompensas |
| `scripts/deploy-local.js` | Deploy reproducible para desarrollo |
| `scripts/interact-local.js` | Demo automática de empresa y ciudadano |
| `scripts/deploy.js` | Deploy genérico para el flujo anterior o futuras redes |
| `scripts/interact.js` | Interacción genérica con `CONTRACT_ADDRESS` |
| `abi/EcoChainRegistry.json` | ABI que debe consumir el backend |
| `test/EcoChainRegistry.test.js` | Tests de permisos y comportamiento |
| `deployments/localhost.json` | Dirección generada localmente, no versionada |
| `DESIGN.md` | Decisiones de diseño y trabajo futuro |

## 8. Comandos

```bash
nvm use
npm install
npm run compile
npm test
```

Demo local completa:

```bash
# Terminal 1
npm run node

# Terminal 2
npm run deploy:local
npm run interact:local
```

La opción Sepolia queda para una fase posterior, cuando se necesite una red compartida fuera de los ordenadores del equipo.

## 9. Documentación adicional

- [Diseño técnico](DESIGN.md)
- [Guía de implementación e integración](GUIA_IMPLEMENTACION.md)
- [Contrato](contracts/EcoChainRegistry.sol)
- [Tests](test/EcoChainRegistry.test.js)
