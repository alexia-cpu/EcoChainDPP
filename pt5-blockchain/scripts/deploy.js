// Despliega EcoChainRegistry en la red indicada y guarda los datos en deployments/<red>.json.
//   npm run deploy:ecochain     (red privada; antes: npm run network:start)
//
// Cuentas: [0] admin → DEFAULT_ADMIN_ROLE. Las empresas salen de config/entities.json: cada una con
// companyId = keccak256(DID), su cuenta de transacciones (RELAYER_ROLE) y su emisor de confianza.
// La plataforma (cuenta "platform", la que llama a recordRecycling) se registra en el constructor.
const fs = require("fs");
const path = require("path");
const { ethers, network } = require("hardhat");
const { loadEntities, registerEntities, writeApiEnv } = require("./lib/entities");

async function main() {
  const [admin] = await ethers.getSigners();
  const entities = loadEntities();
  const platform = entities.find((e) => e.account === "platform");
  if (!platform) throw new Error("config/entities.json no tiene la cuenta platform");
  const { chainId } = await ethers.provider.getNetwork();

  console.log(`Red: ${network.name} (chainId ${chainId})`);
  console.log("Admin:   ", admin.address);
  console.log("Platform:", platform.address);

  const factory = await ethers.getContractFactory("EcoChainRegistry", admin);
  const registry = await factory.deploy(platform.address, platform.companyId);
  const deployTx = registry.deploymentTransaction();
  await registry.waitForDeployment();
  const receipt = await deployTx.wait();
  console.log("EcoChainRegistry:", await registry.getAddress(), `(bloque ${receipt.blockNumber})`);

  // Emisor de los DPP de ejemplo (scripts/interact.js). Es la clave de Hacendado, ya incluida arriba,
  // pero se añade por si cambian los vectores.
  const vectors = require("../test-vectors/vectors.json");
  console.log("Empresas y emisores:");
  await registerEntities(registry, entities, [["vectores de prueba", ethers.getAddress(vectors.issuer)]]);

  const deployment = {
    network: network.name,
    chainId: Number(chainId),
    contract: "EcoChainRegistry",
    address: await registry.getAddress(),
    deployTx: deployTx.hash,
    deployBlock: receipt.blockNumber,
    admin: admin.address,
    platform: { account: platform.address, companyId: platform.companyId },
    entities: entities.map(({ name, account, did, companyId, address, issuer }) =>
      ({ name, account, did, companyId, address, issuer })),
    deployedAt: new Date().toISOString(),
  };
  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(path.join(outDir, `${network.name}.json`), `${JSON.stringify(deployment, null, 2)}\n`);
  console.log(`Guardado en deployments/${network.name}.json`);
  console.log(`Configuración de la API (secreta): ${writeApiEnv(deployment)}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
