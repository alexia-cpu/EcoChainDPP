const { expect } = require("chai");
const { ethers } = require("hardhat");
const vectors = require("../test-vectors/vectors.json");

describe("EcoChainRegistry", () => {
  let registry;
  let admin;
  let companyA;
  let companyB;
  let citizen;
  let other;
  const { v1, v2 } = vectors;
  const issuer = ethers.getAddress(vectors.issuer);
  const companyAId = ethers.encodeBytes32String("COMPANY_A");
  const companyBId = ethers.encodeBytes32String("COMPANY_B");
  const manufacture = ethers.encodeBytes32String("MANUFACTURE");
  const transport = ethers.encodeBytes32String("TRANSPORT");

  beforeEach(async () => {
    [admin, companyA, companyB, citizen, other] = await ethers.getSigners();
    registry = await (
      await ethers.getContractFactory("EcoChainRegistry")
    ).deploy(companyA.address, companyAId);
    await registry.waitForDeployment();
  });

  it("registra una etapa con empresa, tipo, hash y fecha", async () => {
    await expect(
      registry
        .connect(companyA)
        .anchorDpp(v1.dppKey, 1, companyAId, manufacture, v1.credentialDigest)
    )
      .to.emit(registry, "DppAnchored")
      .withArgs(
        v1.dppKey,
        1,
        companyAId,
        manufacture,
        v1.credentialDigest,
        companyA.address
      );

    const [step] = await registry.getSteps(v1.dppKey);
    expect(step.version).to.equal(1);
    expect(step.companyId).to.equal(companyAId);
    expect(step.stepType).to.equal(manufacture);
    expect(step.dataDigest).to.equal(v1.credentialDigest);
    expect(step.recordedBy).to.equal(companyA.address);
    expect(step.recordedAt).to.be.greaterThan(0);
  });

  it("permite que varias empresas añadan etapas al mismo DPP", async () => {
    await registry.setCompany(companyBId, companyB.address, true);
    await registry
      .connect(companyA)
      .anchorDpp(v1.dppKey, 1, companyAId, manufacture, v1.credentialDigest);
    await registry
      .connect(companyB)
      .anchorDpp(v1.dppKey, 2, companyBId, transport, v2.credentialDigest);

    const steps = await registry.getSteps(v1.dppKey);
    expect(steps).to.have.length(2);
    expect(steps[1].companyId).to.equal(companyBId);
    expect(steps[1].version).to.equal(2);
  });

  it("no permite anclar dos veces la misma versión", async () => {
    await registry
      .connect(companyA)
      .anchorDpp(v1.dppKey, 1, companyAId, manufacture, v1.credentialDigest);
    await expect(
      registry
        .connect(companyA)
        .anchorDpp(v1.dppKey, 1, companyAId, manufacture, v1.credentialDigest)
    ).to.be.revertedWith("already anchored");
  });

  it("solo una cuenta de empresa registrada puede añadir pasos", async () => {
    await expect(
      registry
        .connect(citizen)
        .anchorDpp(v1.dppKey, 1, companyAId, manufacture, v1.credentialDigest)
    ).to.be.revertedWithCustomError(registry, "AccessControlUnauthorizedAccount");

    await registry.setCompany(companyBId, companyB.address, true);
    await expect(
      registry
        .connect(companyB)
        .anchorDpp(v1.dppKey, 1, companyAId, manufacture, v1.credentialDigest)
    ).to.be.revertedWith("company mismatch");
  });

  it("verifica con ecrecover la firma ES256K real del repo", async () => {
    await registry.setIssuer(issuer, true);
    await registry
      .connect(companyA)
      .anchorDppSigned(
        v1.dppKey,
        1,
        v1.credentialDigest,
        companyAId,
        manufacture,
        v1.signingHash,
        v1.v,
        v1.r,
        v1.s
      );
    // Si ecrecover no diera un emisor de confianza, la transacción habría revertido
    expect(await registry.getAnchor(v1.dppKey, 1)).to.equal(v1.credentialDigest);
  });

  it("rechaza una firma no confiable o que no corresponde al hash", async () => {
    await expect(
      registry
        .connect(companyA)
        .anchorDppSigned(
          v1.dppKey,
          1,
          v1.credentialDigest,
          companyAId,
          manufacture,
          v1.signingHash,
          v1.v,
          v1.r,
          v1.s
        )
    ).to.be.revertedWith("untrusted signer");

    await registry.setIssuer(issuer, true);
    await expect(
      registry
        .connect(companyA)
        .anchorDppSigned(
          v1.dppKey,
          1,
          v1.credentialDigest,
          companyAId,
          manufacture,
          v2.signingHash,
          v1.v,
          v1.r,
          v1.s
        )
    ).to.be.revertedWith("untrusted signer");
  });

  it("recicla una vez y emite 10 tokens", async () => {
    await expect(
      registry.connect(companyA).recordRecycling(v1.dppKey, citizen.address, 10)
    )
      .to.emit(registry, "Recycled")
      .withArgs(v1.dppKey, citizen.address, 10);
    expect(await registry.balanceOf(citizen.address)).to.equal(10);
    await expect(
      registry.connect(companyA).recordRecycling(v1.dppKey, citizen.address, 10)
    ).to.be.revertedWith("already recycled");
  });

  it("el usuario no puede añadir pasos ni registrar reciclajes", async () => {
    await expect(
      registry.connect(citizen).recordRecycling(v1.dppKey, citizen.address, 10)
    ).to.be.revertedWithCustomError(registry, "AccessControlUnauthorizedAccount");
  });
});