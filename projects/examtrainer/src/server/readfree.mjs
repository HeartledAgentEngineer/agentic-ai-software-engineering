import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

const bridge = fileURLToPath(new URL("./readfree_bridge.py", import.meta.url));
const types = new Map([["klaus", "audio/mpeg"], ["sadaltager", "audio/wav"], ["erinome", "audio/wav"]]);

export function readFreeHandler(python, run = execFile) {
  let active = 0;
  return function speak(res, body) {
    const type = types.get(body?.voice);
    const fail = code => { res.writeHead(code); res.end(); };
    if (!type || typeof body.text !== "string" || !body.text.trim() || body.text.length > 1600) return fail(400);
    if (active >= 3) return fail(429);
    active++;
    const child = run(python, ["-B", bridge, body.voice], {
      encoding: "buffer", timeout: 75000, maxBuffer: 16 * 1024 * 1024, windowsHide: true, shell: false
    }, (error, audio) => {
      active--;
      if (res.destroyed) return;
      if (error || !audio?.length) return fail(502);
      res.writeHead(200, { "Content-Type": type, "Content-Length": audio.length, "Cache-Control": "no-store" });
      res.end(audio);
    });
    res.once("close", () => { if (!res.writableEnded) child.kill(); });
    child.stdin.on("error", () => {});
    child.stdin.end(body.text, "utf8");
  };
}
