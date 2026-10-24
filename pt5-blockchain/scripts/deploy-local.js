const fs = require("fs");
const path = require("path");
const { ethers } = require("hardhat");

async function main() {
  const [admin, companyA, companyB] = await ethers.getSigners();
  const companyAId = ethers.encodeBytes32String("COMPANY_A");
  const companyBId = ethers.encodeBytes32String("COMPANY_B");

  console.log("Admin:", admin.address);
  console.log("Empresa A:", companyA.address, companyAId);
  console.log("Empresa B:", companyB.address, companyBId);

  const factory = await ethers.getContractFactory("EcoChainRegistry");
  const registry = await factory.deploy(companyA.address, companyAId);
  await registry.waitForDeployment();

  await (await registry.setCompany(companyBId, companyB.address, true)).wait();

  const vectors = require("../test-vectors/vectors.json");
  await (await registry.setIssuer(vectors.issuer, true)).wait();

  const deployment = {
    network: "localhost",
    chainId: 31337,
    contractAddress: await registry.getAddress(),
    admin: admin.address,
    companies: {
      COMPANY_A: { id: companyAId, account: companyA.address },
      COMPANY_B: { id: companyBId, account: companyB.address },
    },
  };

  const outputDirectory = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outputDirectory, { recursive: true });
  fs.writeFileSync(
    path.join(outputDirectory, "localhost.json"),
    `${JSON.stringify(deployment, null, 2)}\n`
  );

  console.log("EcoChainRegistry:", deployment.contractAddress);
  console.log("Deployment guardado en: deployments/localhost.json");
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});