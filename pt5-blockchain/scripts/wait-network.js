// Espera a que el nodo RPC responda y produzca bloques (máx. 120 s). Lo usa el servicio "deploy" de
// network/docker-compose.yml antes de desplegar.   node scripts/wait-network.js [url]
const url = process.argv[2] || process.env.ECOCHAIN_RPC_URL || "http://127.0.0.1:8545";
const body = JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_blockNumber", params: [] });

async function block() {
  const res = await fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body });
  return parseInt((await res.json()).result, 16);
}

(async () => {
  for (let i = 0; i < 60; i++) {
    try {
      if ((await block()) > 0) return console.log(`Red lista en ${url} (bloque ${await block()})`);
    } catch { /* aún arrancando */ }
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  console.error(`La red no responde en ${url}`);
  process.exit(1);
})();
