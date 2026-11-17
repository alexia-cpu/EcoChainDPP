// Datos de demo en la red privada: ciudadanos con ECO, productos con su historial y reciclajes.
//   ./ecochain.sh demo                    (o: npx hardhat run scripts/demo.js --network ecochain)
//   ./ecochain.sh reward 0x<wallet> [n]   (REWARD_TO / REWARD_AMOUNT): n ECO a una wallet cualquiera
//
// Idempotente: se puede repetir y lo que ya está en la cadena se salta (repetirlo = ver el resumen).
// Cada etapa la envía la cuenta de la empresa que la hace (anchorDpp, RELAYER_ROLE), y los reciclajes
// la plataforma (recordRecycling), como hará la API. Los ciudadanos solo reciben ECO: no firman nada,
// así que no necesitan clave ni estar en la allowlist. Sus direcciones salen del nombre (siempre las
// mismas) y se guardan en deployments/demo.json.
const fs = require("fs");
const path = require("path");
const { ethers, network } = require("hardhat");

const ROOT = path.join(__dirname, "..");
const PREFIX = "ecochain-demo";
// Gas gratis (--min-gas-price=0): las cuentas de empresa no tienen ETH, así que se fija el precio a 0
const FREE = { gasPrice: 0 };

const CITIZENS = ["Anna", "Biel", "Carla", "Dani", "Elena"];

// Historial de cada envase: [cuenta de la empresa, etapa]. recycledBy: ciudadano que lo devuelve.
const PRODUCER = [["hacendado", "DPP_ISSUED"], ["hacendado", "SHIPPED"]];
const SHOP = [["caljordi", "RECEIVED"], ["caljordi", "SOLD"]];
const PRODUCTS = [
  { id: "agua-1", name: "Botella de agua 1,5 L", material: "PET", reward: 10, steps: [...PRODUCER, ...SHOP], recycledBy: "Anna" },
  { id: "agua-2", name: "Botella de agua 1,5 L", material: "PET", reward: 10, steps: [...PRODUCER, ...SHOP], recycledBy: "Anna" },
  { id: "leche-1", name: "Brik de leche 1 L", material: "Tetra Brik", reward: 8, steps: [...PRODUCER, ...SHOP], recycledBy: "Biel" },
  { id: "tomate-1", name: "Tarro de tomate", material: "Vidrio", reward: 15, steps: [...PRODUCER, ...SHOP], recycledBy: "Carla" },
  { id: "lata-1", name: "Lata de refresco", material: "Aluminio", reward: 12, steps: [...PRODUCER, ...SHOP], recycledBy: "Carla" },
  { id: "lata-2", name: "Lata de refresco", material: "Aluminio", reward: 12, steps: [...PRODUCER, ...SHOP], recycledBy: "Dani" },
  { id: "garrafa-1", name: "Garrafa de aceite", material: "HDPE", reward: 10,
    steps: [...PRODUCER, ...SHOP, ["caljordi", "REUSED"]], recycledBy: "Elena" },
  // En la tienda todavía: tiene historial pero nadie lo ha reciclado
  { id: "yogur-1", name: "Pack de yogures", material: "PS", reward: 5, steps: [...PRODUCER, ["caljordi", "RECEIVED"]] },
  { id: "zumo-1", name: "Zumo de naranja", material: "PET", reward: 10, steps: PRODUCER },
];

const citizenAddress = (name) => ethers.getAddress(ethers.dataSlice(ethers.id(`${PREFIX}:citizen:${name}`), 12));
const productId = (id) => `${PREFIX}:${id}`;   // = productId del QR; el contrato guarda keccak256
const dppKey = (id) => ethers.id(productId(id));

async function main() {
  const file = path.join(ROOT, "deployments", `${network.name}.json`);
  if (!fs.existsSync(file)) throw new Error(`No existe deployments/${network.name}.json: ejecuta ./ecochain.sh up`);
  const deployment = JSON.parse(fs.readFileSync(file, "utf8"));

  // Proveedor propio con gas a precio 0: las cuentas de empresa no son signers de hardhat.config.js
  const provider = new ethers.JsonRpcProvider(network.config.url, deployment.chainId, { staticNetwork: true });
  const wallet = (account) => {
    const key = fs.readFileSync(path.join(ROOT, "network", "data", "accounts", `${account}.key`), "utf8").trim();
    return new ethers.NonceManager(new ethers.Wallet(key, provider));
  };
  const abi = (await ethers.getContractFactory("EcoChainRegistry")).interface;
  const registry = (account) => new ethers.Contract(deployment.address, abi, wallet(account));
  const reader = new ethers.Contract(deployment.address, abi, provider);
  const send = async (label, txPromise) => {
    const receipt = await (await txPromise).wait();
    console.log(`  ${label}  (bloque ${receipt.blockNumber})`);
  };
  // Se envían todas seguidas (cada cuenta con su nonce) y se espera al final: caben en pocos bloques
  const pending = [];
  const submit = async (label, txPromise) => pending.push({ label, tx: await txPromise });
  const confirmAll = async () => {
    for (const { label, tx } of pending.splice(0)) {
      const receipt = await tx.wait();
      console.log(`  ${label}  (bloque ${receipt.blockNumber})`);
    }
  };
  const companyName = Object.fromEntries(deployment.entities.map((e) => [e.account, e.name]));

  if (process.env.REWARD_TO) return reward(registry("platform"), reader, send);

  console.log(`Demo en ${network.name}: contrato ${deployment.address}, bloque ${await provider.getBlockNumber()}`);
  const contracts = {};
  const by = (account) => (contracts[account] ??= registry(account));

  console.log("\nHistorial de los productos (cada empresa firma su etapa):");
  // Por rondas (todas las v1, luego las v2...): dentro de un bloque, transacciones de cuentas distintas
  // pueden entrar en cualquier orden, y el historial del contrato es el orden de llegada
  const rounds = Math.max(...PRODUCTS.map((p) => p.steps.length));
  for (let version = 1; version <= rounds; version++) {
    for (const p of PRODUCTS.filter((x) => x.steps.length >= version)) {
      const key = dppKey(p.id);
      if ((await reader.getAnchor(key, version)) !== ethers.ZeroHash) continue;
      const [account, step] = p.steps[version - 1];
      const company = deployment.entities.find((e) => e.account === account);
      // En la API esto es el hash de la credencial firmada; aquí, de una descripción de la etapa
      const digest = ethers.id(JSON.stringify({ productId: productId(p.id), version, step, by: company.did }));
      await submit(`${p.id} v${version} ${step} por ${companyName[account]}`,
        by(account).anchorDpp(key, version, company.companyId, ethers.encodeBytes32String(step), digest, FREE));
    }
    await confirmAll();
  }

  console.log("\nReciclajes (la plataforma acuña ECO al ciudadano):");
  for (const p of PRODUCTS.filter((x) => x.recycledBy)) {
    if (await reader.recycled(dppKey(p.id))) continue;
    await submit(`${p.recycledBy} recicla ${p.id} (${p.material}) → +${p.reward} ECO`,
      by("platform").recordRecycling(dppKey(p.id), citizenAddress(p.recycledBy), p.reward, FREE));
  }

  await confirmAll();

  // Resumen
  console.log("\nCiudadanos:");
  const citizens = [];
  for (const name of CITIZENS) {
    const address = citizenAddress(name);
    const balance = Number(await reader.balanceOf(address));
    citizens.push({ name, address, balance });
    console.log(`  ${name.padEnd(6)} ${address}  ${String(balance).padStart(4)} ECO`);
  }
  console.log("\nProductos:");
  const products = [];
  for (const p of PRODUCTS) {
    const steps = await reader.getSteps(dppKey(p.id));
    const recycled = await reader.recycled(dppKey(p.id));
    const history = steps.map((s) => ethers.decodeBytes32String(s.stepType));
    products.push({ productId: productId(p.id), dppKey: dppKey(p.id), name: p.name, material: p.material, history, recycled });
    console.log(`  ${p.id.padEnd(10)} ${p.name.padEnd(22)} ${history.join(" → ")}${recycled ? "  ♻ reciclado" : ""}`);
  }
  console.log(`\nECO en circulación: ${await reader.totalSupply()}   bloque ${await provider.getBlockNumber()}`);

  const out = path.join(ROOT, "deployments", "demo.json");
  fs.writeFileSync(out, `${JSON.stringify({ contract: deployment.address, citizens, products }, null, 2)}\n`);
  console.log(`Guardado en ${path.relative(ROOT, out)}`);
}

// ./ecochain.sh reward 0x... [n]: un "reciclaje" de regalo con un envase nuevo cada vez
async function reward(platform, reader, send) {
  const to = ethers.getAddress(process.env.REWARD_TO);
  const amount = BigInt(process.env.REWARD_AMOUNT || "25");
  const id = `${PREFIX}:regalo:${Date.now()}`;
  await send(`+${amount} ECO para ${to}`, platform.recordRecycling(ethers.id(id), to, amount, FREE));
  console.log(`Saldo de ${to}: ${await reader.balanceOf(to)} ECO`);
}

main().catch((error) => {
  console.error(error.shortMessage || error);
  process.exit(1);
});
