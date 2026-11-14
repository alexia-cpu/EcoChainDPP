// Comprueba la red privada EcoChain: identidad, bloques, validadores, peers y permisos de cuenta.
//   npm run network:check
const { ethers, network } = require("hardhat");

async function main() {
  const provider = ethers.provider;
  const { chainId } = await provider.getNetwork();
  const first = await provider.getBlock("latest");
  console.log(`Red ${network.name}: chainId ${chainId}, bloque ${first.number}`);

  const validators = await provider.send("qbft_getValidatorsByBlockNumber", ["latest"]);
  console.log(`Validadores QBFT (${validators.length}), toleran ${Math.floor((validators.length - 1) / 3)} caído(s):`);
  validators.forEach((v) => console.log("  ", v));
  console.log("Peers del nodo RPC:", Number(await provider.send("net_peerCount", [])));

  // Ritmo de bloques: se espera ~blockperiodseconds (2 s)
  await new Promise((resolve) => setTimeout(resolve, 6000));
  const last = await provider.getBlock("latest");
  const blocks = last.number - first.number;
  console.log(blocks > 0
    ? `Bloques en ${last.timestamp - first.timestamp} s: ${blocks} (uno cada ~${((last.timestamp - first.timestamp) / blocks).toFixed(1)} s)`
    : "AVISO: no se han producido bloques (¿hay quórum de validadores?)");
  console.log("Proponente del último bloque:", last.miner);

  const [admin, platform] = await ethers.getSigners();
  for (const [name, signer] of [["admin", admin], ["platform", platform]]) {
    console.log(`Saldo ${name} ${signer.address}: ${ethers.formatEther(await provider.getBalance(signer.address))} ETH`);
  }

  // Una cuenta nueva (fuera de accounts-allowlist) no puede enviar transacciones
  const outsider = ethers.Wallet.createRandom().connect(provider);
  try {
    await outsider.sendTransaction({ to: outsider.address, value: 0, gasPrice: 0, gasLimit: 21000 });
    console.log("FALLO: una cuenta no autorizada ha podido enviar una transacción");
    process.exitCode = 1;
  } catch (error) {
    const reason = error.info?.error?.message || error.shortMessage || error.message;
    console.log(`Cuenta no autorizada ${outsider.address} rechazada: "${reason}"`);
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
