const { ethers } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  const companyId = ethers.encodeBytes32String("COMPANY_DEMO");
  console.log("Desplegando con:", deployer.address);

  const factory = await ethers.getContractFactory("EcoChainRegistry");
  const registry = await factory.deploy(deployer.address, companyId);
  await registry.waitForDeployment();
  console.log("EcoChainRegistry:", await registry.getAddress());
  console.log("Empresa de demo:", companyId);

  const vectors = require("../test-vectors/vectors.json");
  await (await registry.setIssuer(vectors.issuer, true)).wait();
  console.log("Emisor de demo registrado:", vectors.issuer);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});