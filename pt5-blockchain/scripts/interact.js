// Interacción de ejemplo con el contrato desplegado (deployments/<red>.json):
//   1. la plataforma ancla el DPP de ejemplo con su firma ES256K (anchorDppSigned)
//   2. registra su reciclaje y acuña 10 ECO al ciudadano (recordRecycling)
//   3. lee el saldo
//   npm run interact:ecochain
//
// Se puede repetir: lo que ya está hecho se salta. CITIZEN_ADDRESS cambia el destinatario.
// El anclaje desaparecerá con el nuevo contrato (AMPLIACIONES.md §1); se mantiene mientras exista.
const fs = require("fs");
const path = require("path");
const { ethers, network } = require("hardhat");
const vectors = require("../test-vectors/vectors.json");

// Ciudadano de demo: solo recibe tokens, no firma nada (no necesita estar en la allowlist)
const DEMO_CITIZEN = "0x000000000000000000000000000000000000c1c1";

async function main() {
  const file = path.join(__dirname, "..", "deployments", `${network.name}.json`);
  if (!fs.existsSync(file)) throw new Error(`No existe deployments/${network.name}.json: ejecuta el deploy antes`);
  const deployment = JSON.parse(fs.readFileSync(file, "utf8"));

  const [, platform] = await ethers.getSigners();
  const registry = await ethers.getContractAt("EcoChainRegistry", deployment.address, platform);
  const citizen = ethers.getAddress(process.env.CITIZEN_ADDRESS || DEMO_CITIZEN);
  const { v1 } = vectors;
  const companyId = deployment.platform.companyId;

  if ((await registry.getAnchor(v1.dppKey, 1)) === ethers.ZeroHash) {
    const tx = await registry.anchorDppSigned(v1.dppKey, 1, v1.credentialDigest, companyId,
      ethers.encodeBytes32String("DPP_ISSUED"), v1.signingHash, v1.v, v1.r, v1.s);
    const receipt = await tx.wait();
    console.log(`Anclaje: tx ${tx.hash} (bloque ${receipt.blockNumber}, gas ${receipt.gasUsed})`);
  } else {
    console.log("Anclaje: ya estaba registrado");
  }
  console.log("Firmante recuperado on-chain:", await registry.signerOf(v1.dppKey, 1));

  if (!(await registry.recycled(v1.dppKey))) {
    const tx = await registry.recordRecycling(v1.dppKey, citizen, 10);
    const receipt = await tx.wait();
    console.log(`Reciclaje: tx ${tx.hash} (bloque ${receipt.blockNumber}, gas ${receipt.gasUsed})`);
  } else {
    console.log("Reciclaje: este envase ya cobró su recompensa");
  }
  console.log(`Saldo de ${citizen}: ${await registry.balanceOf(citizen)} ECO`);
  console.log(`Total emitido: ${await registry.totalSupply()} ECO`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
