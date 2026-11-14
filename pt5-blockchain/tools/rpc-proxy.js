// Proxy JSON-RPC para VER lo que un cliente (Hardhat, la API...) le pide a la red.
// Escucha en 127.0.0.1:8555, reenvía cada petición al nodo RPC (127.0.0.1:8545) y apunta petición y
// respuesta, una por línea (JSON), en el fichero indicado.
//
//   node tools/rpc-proxy.js rpc.jsonl            (en otra terminal)
//   ECOCHAIN_RPC_URL=http://127.0.0.1:8555 npm run interact:ecochain
//   jq -c '{m: .req.method, r: (.res.result // .res.error)}' rpc.jsonl
//
// PROXY_PORT y TARGET_PORT cambian los puertos. Solo para depurar: no lo dejes en marcha.
const http = require("http");
const fs = require("fs");

const outFile = process.argv[2] || "rpc.jsonl";
const listenPort = Number(process.env.PROXY_PORT || 8555);
const targetPort = Number(process.env.TARGET_PORT || 8545);
const out = fs.createWriteStream(outFile, { flags: "a" });

http
  .createServer((req, res) => {
    let body = "";
    req.on("data", (chunk) => (body += chunk));
    req.on("end", () => {
      const started = Date.now();
      const forward = http.request(
        {
          host: "127.0.0.1",
          port: targetPort,
          method: "POST",
          path: "/",
          // Host: 127.0.0.1 → lo acepta el --host-allowlist del nodo
          headers: { "content-type": "application/json", host: `127.0.0.1:${targetPort}` },
        },
        (answer) => {
          let data = "";
          answer.on("data", (chunk) => (data += chunk));
          answer.on("end", () => {
            out.write(`${JSON.stringify({
              t: new Date(started).toISOString(),
              ms: Date.now() - started,
              req: JSON.parse(body),
              res: JSON.parse(data),
            })}\n`);
            res.writeHead(answer.statusCode, { "content-type": "application/json" });
            res.end(data);
          });
        },
      );
      forward.on("error", (error) => {
        res.writeHead(502);
        res.end(String(error));
      });
      forward.end(body);
    });
  })
  .listen(listenPort, "127.0.0.1", () => {
    console.log(`rpc-proxy: 127.0.0.1:${listenPort} → 127.0.0.1:${targetPort}, registro en ${outFile}`);
  });
