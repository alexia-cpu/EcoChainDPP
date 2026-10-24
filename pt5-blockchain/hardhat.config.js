require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config();

module.exports = {
  solidity: "0.8.24",
  networks: {
    localhost: {
      url: "http://127.0.0.1:8545",
    },
    sepolia: {
      url: process.env.SEPOLIA_RPC_URL || "",
      accounts: process.env.RELAYER_PRIVATE_KEY
        ? [process.env.RELAYER_PRIVATE_KEY]
        : [],
      chainId: 11155111,
    },
  },
  gasReporter: { enabled: process.env.REPORT_GAS === "true" },
  etherscan: { apiKey: process.env.ETHERSCAN_API_KEY || "" },
};