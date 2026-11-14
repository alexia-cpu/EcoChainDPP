// Registra en el contrato ya desplegado las empresas y emisores de config/entities.json, sin redesplegar.
// Para cuando se añade una entidad o llega la dirección de firma de la plataforma:
//   PLATFORM_ISSUER_ADDRESS=0x... npm run entities:ecochain
// Idempotente: lo que ya está registrado se salta. Actualiza "entities" en deployments/<red>.json.
const fs = require("fs");
const path = require("path");
const { ethers, network } = require("hardhat");
const { loadEntities, registerEntities, writeApiEnv } = require("./lib/entities");

async function main() {
  const file = path.join(__dirname, "..", "deployments", `${network.name}.json`);
  if (!fs.existsSync(file)) throw new Error(`No existe deployments/${network.name}.json: ejecuta el deploy antes`);
  const deployment = JSON.parse(fs.readFileSync(file, "utf8"));

  const [admin] = await ethers.getSigners();
  const registry = await ethers.getContractAt("EcoChainRegistry", deployment.address, admin);
  const entities = loadEntities();
  console.log(`EcoChainRegistry ${deployment.address} en ${network.name}:`);
  await registerEntities(registry, entities);

  deployment.entities = entities.map(({ name, account, did, companyId, address, issuer }) =>
    ({ name, account, did, companyId, address, issuer }));
  fs.writeFileSync(file, `${JSON.stringify(deployment, null, 2)}\n`);
  console.log(`Configuración de la API (secreta): ${writeApiEnv(deployment)}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
