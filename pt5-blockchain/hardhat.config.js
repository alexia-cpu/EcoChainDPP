require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config();

const fs = require("fs");
const path = require("path");

// Claves de la red privada EcoChain (network/). Por defecto, las que genera network/generate.sh;
// en un servidor, desde variables de entorno (Secrets), sin ficheros.
function ecochainKey(envName, file) {
  if (process.env[envName]) return process.env[envName];
  const keyPath = path.join(__dirname, "network", "data", "accounts", file);
  return fs.existsSync(keyPath) ? fs.readFileSync(keyPath, "utf8").trim() : null;
}

module.exports = {
  solidity: {
    version: "0.8.24",
    // Tiene que coincidir con las forks activadas en network/qbftConfigFile.json (cancunTime: 0):
    // si el compilador genera instrucciones que la red no conoce, el despliegue falla.
    settings: { evmVersion: "cancun" },
  },
  networks: {
    // Red privada EcoChain: Besu + QBFT, 4 validadores y un nodo RPC (network/README.md)
    ecochain: {
      url: process.env.ECOCHAIN_RPC_URL || "http://127.0.0.1:8545",
      chainId: 202611,
      // [0] admin (despliega y administra el contrato), [1] platform (la API: envía las transacciones)
      accounts: [
        ecochainKey("ECOCHAIN_ADMIN_KEY", "admin.key"),
        ecochainKey("ECOCHAIN_PLATFORM_KEY", "platform.key"),
      ].filter(Boolean),
      gasPrice: 0, // gas gratis (zeroBaseFee + --min-gas-price=0)
    },
  },
  gasReporter: { enabled: process.env.REPORT_GAS === "true" },
};
