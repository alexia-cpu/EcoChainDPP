// Empresas de config/entities.json: companyId, cuenta de transacciones y emisor de cada una.
// Lo usan deploy.js (al desplegar) y entities.js (para volver a registrarlas en un contrato ya desplegado).
const fs = require("fs");
const path = require("path");
const { ethers } = require("hardhat");

const ROOT = path.join(__dirname, "..", "..");
const ACCOUNTS_DIR = path.join(ROOT, "network", "data", "accounts");

// companyId = keccak256(DID): el mismo valor que calcula PT2 (interfaces.md §2.1)
const companyIdOf = (did) => ethers.keccak256(ethers.toUtf8Bytes(did));

// Dirección de la cuenta de transacciones: ECOCHAIN_<CUENTA>_ADDRESS o network/data/accounts/<cuenta>.address.
// Solo hace falta la dirección: las claves privadas las usa la API, no el despliegue.
function accountAddress(account) {
  const fromEnv = process.env[`ECOCHAIN_${account.toUpperCase()}_ADDRESS`];
  if (fromEnv) return ethers.getAddress(fromEnv);
  const file = path.join(ACCOUNTS_DIR, `${account}.address`);
  if (!fs.existsSync(file)) {
    throw new Error(`Falta la cuenta "${account}": ejecuta network/generate.sh --accounts (o ECOCHAIN_${account.toUpperCase()}_ADDRESS)`);
  }
  return ethers.getAddress(fs.readFileSync(file, "utf8").trim());
}

function loadEntities() {
  const { entities } = JSON.parse(fs.readFileSync(path.join(ROOT, "config", "entities.json"), "utf8"));
  return entities.map((e) => {
    // El emisor de la plataforma sale de su JWK (secreto de PT2): se puede pasar por variable de entorno
    const issuer = e.account === "platform" && process.env.PLATFORM_ISSUER_ADDRESS
      ? process.env.PLATFORM_ISSUER_ADDRESS
      : e.issuer;
    return {
      name: e.name,
      account: e.account,
      did: e.did,
      companyId: companyIdOf(e.did),
      address: accountAddress(e.account),
      issuer: issuer ? ethers.getAddress(issuer) : null,
    };
  });
}

// Registra cada empresa (setCompany) y su emisor (setIssuer). Idempotente: salta lo que ya está.
async function registerEntities(registry, entities, extraIssuers = []) {
  for (const e of entities) {
    const current = await registry.companyIdOf(e.address);
    if (current === e.companyId) {
      console.log(`  ${e.name}: empresa ya registrada (${e.address})`);
    } else if (current !== ethers.ZeroHash) {
      throw new Error(`${e.address} (${e.account}) ya es de otra empresa (${current})`);
    } else {
      await (await registry.setCompany(e.companyId, e.address, true)).wait();
      console.log(`  ${e.name}: setCompany(${e.companyId}, ${e.address})`);
    }
  }
  const issuers = [...entities.filter((e) => e.issuer).map((e) => [e.name, e.issuer]), ...extraIssuers];
  for (const [name, issuer] of issuers) {
    if (await registry.trustedIssuers(issuer)) continue;
    await (await registry.setIssuer(issuer, true)).wait();
    console.log(`  ${name}: setIssuer(${issuer})`);
  }
  for (const e of entities.filter((x) => !x.issuer)) {
    console.log(`  AVISO ${e.name}: sin emisor (falta su dirección de firma; ver config/entities.json)`);
  }
}

// network/data/api.env: todo lo que necesita la API (EcoChainGateway.from_env) para este despliegue.
// SECRETO (claves privadas): network/data/ no se versiona; en un servidor, va a un Secret.
function writeApiEnv(deployment) {
  const { entities, spareAccounts = 0 } = JSON.parse(fs.readFileSync(path.join(ROOT, "config", "entities.json"), "utf8"));
  const key = (account) => fs.readFileSync(path.join(ACCOUNTS_DIR, `${account}.key`), "utf8").trim();
  const relayers = [
    ...entities.filter((e) => e.account !== "platform").map((e) => e.account),
    ...Array.from({ length: spareAccounts }, (_, i) => `entity${String(i + 1).padStart(2, "0")}`),
  ];
  const lines = [
    "# Generado por scripts/deploy.js. SECRETO: contiene claves privadas. Lo lee EcoChainGateway.from_env().",
    "# Desde un contenedor en la red de Docker de network/: ECOCHAIN_RPC_URL=http://rpcnode:8545",
    `ECOCHAIN_RPC_URL=${process.env.API_RPC_URL || "http://127.0.0.1:8545"}`,
    `ECOCHAIN_CHAIN_ID=${deployment.chainId}`,
    `ECOCHAIN_CONTRACT_ADDRESS=${deployment.address}`,
    `ECOCHAIN_ADMIN_KEY=${key("admin")}`,
    `ECOCHAIN_PLATFORM_KEY=${key("platform")}`,
    `# Cuentas de empresa (${relayers.join(", ")})`,
    `ECOCHAIN_RELAYER_KEYS=${relayers.map(key).join(",")}`,
  ];
  const file = path.join(ROOT, "network", "data", "api.env");
  fs.writeFileSync(file, `${lines.join("\n")}\n`, { mode: 0o600 });
  return path.relative(ROOT, file);
}

module.exports = { companyIdOf, loadEntities, registerEntities, writeApiEnv };
