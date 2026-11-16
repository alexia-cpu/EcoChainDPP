# Desplegar la blockchain en la VM (Podman)

Guía para levantar la red privada de EcoChain (4 validadores + 1 nodo RPC, Hyperledger Besu) en
**VM2**, junto a la API, y conectarla. Todo va en contenedores: en la VM **no** hace falta Besu,
Java ni Node.

- **Tiempo:** unos 30-45 min la primera vez (la mayor parte es descargar imágenes).
- **Probado** desde cero con Podman 6.1 + podman-compose 1.6 sin root, y con Docker 29.
- **Qué queda abierto:** nada. Todos los puertos escuchan solo en `127.0.0.1` de la VM, y la API
  llega al nodo por la red interna de contenedores.

```
VM2
├── api + db                  (/opt/ecochain/docker-compose.yml, como ahora)
│     └── red "ecochain-network_ecochain" ──► rpcnode:8545
└── ecochain-network          (pt5-blockchain/network/docker-compose.yml)
      validator1..4 (QBFT, un bloque cada 2 s)  +  rpcnode
```

## 1. Requisitos (comprobar en VM2)

```bash
podman --version            # 4.x o superior
podman-compose --version    # o: podman compose version
jq --version; curl --version | head -1; openssl version
free -h                     # la red usa ~2,5 GB de RAM (5 JVM de ~500 MB)
df -h /opt                  # ~1,5 GB de imágenes + la cadena (crece despacio)
ip route | grep 172.30.20   # tiene que salir VACÍO (subred que usa la red de los nodos)
```

Si falta algo: `sudo dnf install podman-compose jq` (o `sudo apt install podman-compose jq`).
La VM necesita salida a internet la primera vez: imágenes de docker.io, paquetes de npm y el compilador
de Solidity.

## 2. Copiar el código

Basta con la carpeta `pt5-blockchain/`. Desde la VM, con el repo:

```bash
cd /opt/ecochain
git clone --depth 1 --filter=blob:none --sparse <URL-del-repo> src
cd src && git sparse-checkout set pt5-blockchain && cd ..
ln -s src/pt5-blockchain pt5-blockchain
```

También se puede hacer desde un portátil con el repo:
`rsync -a --exclude node_modules --exclude network/data pt5-blockchain/ vm2:/opt/ecochain/pt5-blockchain/`

## 3. Levantar la red

Con el **mismo usuario** con el que corre la API (no con `sudo`):

```bash
cd /opt/ecochain/pt5-blockchain
./ecochain.sh up
```

La primera vez hace todo esto solo (~5 min):

1. Genera las claves, el genesis y los permisos en `network/data/`.
2. Arranca los 5 nodos.
3. Espera a que haya bloques.
4. Despliega el contrato.
5. Registra las empresas.
6. Escribe `network/data/api.env` (la configuración de la API).

Al final debe salir `== Blockchain lista`.

> ⚠️ `network/data/` contiene **claves privadas**: no la subas al repo ni la copies fuera de la VM.
> Haz una copia de seguridad (§7). Si se pierde, hay que crear una red nueva y redesplegar.

Comprobación:

```bash
./ecochain.sh status    # 5 nodos Up + "Contrato: 0x... (desplegado)"
./ecochain.sh check     # 4 validadores, un bloque cada ~2 s, 4 peers, cuenta extraña rechazada
```

`ecochain.sh` detecta Podman solo. Si no lo hace: `ECOCHAIN_COMPOSE=podman-compose ./ecochain.sh up`.

## 4. Que la red arranque sola al reiniciar la VM

Con Podman sin root, `restart: unless-stopped` **no** sobrevive a un reinicio de la VM si no se activa
esto (una vez):

```bash
sudo loginctl enable-linger $USER                 # los servicios del usuario siguen sin sesión abierta
systemctl --user enable --now podman-restart.service
```

Probar: `sudo reboot`, entrar y `./ecochain.sh status`. Esto vale también para la API y la db.

## 5. Conectar la API

La imagen de la API ya lleva el gateway de la blockchain (`vendor/pt5`). Solo necesita las variables de
`api.env` y estar en la red de los nodos. En `/opt/ecochain/docker-compose.yml`, añadir al servicio
`api` y al final del fichero:

```yaml
services:
  api:
    # ... lo que ya hay ...
    env_file:
      - .env.production
      - pt5-blockchain/network/data/api.env     # ECOCHAIN_* (lo crea ecochain.sh up)
    networks: [default, ecochain]

networks:
  ecochain:
    external: true
    name: ecochain-network_ecochain              # la crea ecochain.sh up (comprobar: podman network ls)
```

Después, `scripts/deploy.sh` (o `podman-compose ... up -d`) para recrear la API. Comprobar que llega
al nodo:

```bash
podman exec $(podman ps -q --filter name=api) python -c \
  "import urllib.request,json; r=urllib.request.urlopen(urllib.request.Request('http://rpcnode:8545', \
  json.dumps({'jsonrpc':'2.0','id':1,'method':'eth_blockNumber','params':[]}).encode(), \
  {'content-type':'application/json'})); print(r.read())"
```

Debe imprimir algo como `{"jsonrpc":"2.0","id":1,"result":"0x1a2b"}`. En los logs de la API
(`podman logs <api>`), las operaciones de blockchain pasan de `PENDING` a confirmadas.

**Orden de arranque:** primero la red (`ecochain.sh up`, que crea la red `ecochain-network_ecochain`) y
después la API. Si la API arranca antes, compose falla porque la red externa no existe.

## 6. Demo

Con la red levantada:

```bash
./ecochain.sh demo                       # ciudadanos con ECO, productos con historial, reciclajes
./ecochain.sh reward 0x<wallet> 50       # 50 ECO a una wallet (p. ej. la de un usuario de la app:
                                         #   walletAddress de GET /v1/users/me)
./ecochain.sh check                      # estado de la red y permisos
./ecochain.sh stop-node validator4       # tolerancia a fallos: con 3 de 4 la red sigue
./ecochain.sh start-node validator4
./ecochain.sh logs validator1            # Ctrl+C para salir
```

`demo` se puede repetir: la segunda vez solo enseña el resumen. Crea:

- 5 ciudadanos (Anna, Biel, Carla, Dani, Elena) con entre 8 y 27 ECO;
- 9 envases con su historial: Hacendado los emite y envía, Cal Jordi los recibe y vende, y 7 se
  reciclan.

Las direcciones quedan en `deployments/demo.json`.

Para la tolerancia a fallos: con 2 validadores caídos la red se para (no hay quórum). Al volver uno,
se recupera sola, aunque puede tardar ~1 min.

## 7. Operación

| Qué | Comando |
|---|---|
| Estado | `./ecochain.sh status` |
| Parar (conserva la cadena) | `./ecochain.sh down` |
| Volver a arrancar | `./ecochain.sh up` |
| Borrar la cadena y redesplegar (mantiene las claves) | `./ecochain.sh reset && ./ecochain.sh up` |
| Copia de seguridad | `./ecochain.sh down && tar czf ~/ecochain-$(date +%F).tgz network/data deployments && ./ecochain.sh up` |
| Actualizar el código | `git -C /opt/ecochain/src pull && ./ecochain.sh up` |

Después de un `reset` cambia la dirección del contrato y se regenera `api.env`: hay que recrear la API
(`scripts/deploy.sh`).

## 8. Problemas frecuentes

| Síntoma | Causa / solución |
|---|---|
| `la red no produce bloques` | `./ecochain.sh logs validator1`. Si pone `Permission denied` en `data/`, se ha ejecutado alguna vez con `sudo`: `sudo chown -R $USER: network/data` y otra vez `up`. |
| `short-name resolution` al descargar | Imagen sin `docker.io/`: el compose ya los lleva; actualiza el código. |
| `missing services [deploy]` | podman-compose antiguo: actualiza el código (`--profile deploy`). |
| `Permission denied` en una VM con SELinux (Rocky/Alma/Fedora: `getenforce` = Enforcing) | Añadir `:z` a los volúmenes de `network/docker-compose.yml` (`./:/network:z` y `../:/pt5:z`). No probado. |
| `Address already in use` en 8545-8549 / 9545-9549 | Algo de la VM ya usa esos puertos: `ss -ltnp \| grep -E '85[4-9][0-9]\|95[4-9][0-9]'`. |
| La API no resuelve `rpcnode` | No está en la red `ecochain-network_ecochain` (§5), o se arrancó antes que la red: recrear la API. |
| Va justo de RAM | Mirar `podman stats --no-stream`. Se puede bajar la memoria de cada nodo con `BESU_OPTS: "-Xmx512m"` en `environment` del compose (no probado). |

## 9. Más adelante (opcional): repartir los nodos entre VMs

Ahora los 5 nodos están en VM2: es una red de verdad (consenso QBFT, permisos, tolerancia a fallos),
pero en una sola máquina. Repartirlos (por ejemplo, 2 validadores en VM1 y 2 en VM2 + el RPC) implica:

- un modo nuevo en `generate.sh` y `besu-node.sh` con la IP de cada VM en los enodes;
- abrir el puerto P2P (TCP+UDP) solo entre las VMs;
- copiar a cada VM solo las claves de sus nodos.

Es ~1 día de trabajo más pruebas. Con 2 VMs hay una pega: si cae una de las dos, caen 2 de 4
validadores y la red se para. Hablarlo con PT5 antes.
