const fs = require("fs");
const path = require("path");
const { ethers } = require("hardhat");
const vectors = require("../test-vectors/vectors.json");

async function main() {
  const deploymentPath = path.join(__dirname, "..", "deployments", "localhost.json");
  if (!fs.existsSync(deploymentPath)) {
    throw new Error("No existe deployments/localhost.json. Ejecuta npm run deploy:local primero.");
  }

  const deployment = JSON.parse(fs.readFileSync(deploymentPath, "utf8"));
  const [, companyA, , citizen] = await ethers.getSigners();
  const registry = await ethers.getContractAt(
    "EcoChainRegistry",
    deployment.contractAddress,
    companyA
  );
  const { v1 } = vectors;
  const companyId = deployment.companies.COMPANY_A.id;
  const stepType = ethers.encodeBytes32String("MANUFACTURE");

  const anchorTx = await registry.anchorDppSigned(
    v1.dppKey,
    1,
    v1.credentialDigest,
    companyId,
    stepType,
    v1.signingHash,
    v1.v,
    v1.r,
    v1.s
  );
  await anchorTx.wait();
  console.log("Anclaje:", anchorTx.hash);
  console.log("Ultima etapa:", await registry.getLatestStep(v1.dppKey));

  const recyclingTx = await registry.recordRecycling(v1.dppKey, citizen.address, 10);
  await recyclingTx.wait();
  console.log("Reciclaje:", recyclingTx.hash);
  console.log("Saldo ECO:", (await registry.balanceOf(citizen.address)).toString());
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});