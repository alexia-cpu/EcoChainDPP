const { ethers } = require("hardhat");
const vectors = require("../test-vectors/vectors.json");

async function main() {
  const registry = await ethers.getContractAt(
    "EcoChainRegistry",
    process.env.CONTRACT_ADDRESS
  );
  const [relayer] = await ethers.getSigners();
  const { v1 } = vectors;
  const companyId = ethers.encodeBytes32String("COMPANY_DEMO");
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
  console.log("anchor tx:", anchorTx.hash);
  await anchorTx.wait();
  console.log("getAnchor:", await registry.getAnchor(v1.dppKey, 1));
  console.log("step:", await registry.getStep(v1.dppKey, 1));
  console.log("firmado por:", await registry.signerOf(v1.dppKey, 1));

  const citizen = process.env.CITIZEN_ADDRESS || relayer.address;
  const recyclingTx = await registry.recordRecycling(v1.dppKey, citizen, 10);
  console.log("recycling tx:", recyclingTx.hash);
  await recyclingTx.wait();
  console.log("balanceOf:", (await registry.balanceOf(citizen)).toString());
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});