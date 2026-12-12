// Size-sweep generator (first experiment): one file padded with functions that are
// defined at the top level and only called on demand, until gzip size >= target MiB.
// Usage: node gen-sweep.mjs <MiB> <out.js>
import { writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import crypto from "node:crypto";
const targetMiB = Number(process.argv[2]);
const out = process.argv[3];
const head = `const __mods = [];\n`;
const tail = `
export default { async fetch(req) {
  const u = new URL(req.url);
  if (u.searchParams.has("call")) { let s = 0; for (let i = 0; i < 50 && i < __mods.length; i++) s += __mods[i](i); return new Response(String(s)); }
  return new Response("ok " + __mods.length, { headers: { "cache-control": "no-store" } });
} };\n`;
let parts = [];
let n = 0;
const rnd = () => crypto.randomBytes(6).toString("hex");
function mod() {
  const a = rnd(), b = rnd(), c = rnd();
  return `__mods.push(function m_${a}(x){const o_${b}={k_${c}:"${rnd()}${rnd()}",n:${Math.floor(Math.random()*1e9)}};if(x>${n%97}){return o_${b}.n+x*${n%13}}let s_${a}=0;for(let i=0;i<x;i++){s_${a}+=String(o_${b}.k_${c}).charCodeAt(i%8)}return s_${a}});\n`;
}
const target = targetMiB * 1024 * 1024;
let body = "";
if (target > 0) {
  while (true) {
    for (let i = 0; i < 2000; i++) { parts.push(mod()); n++; }
    body = parts.join("");
    if (gzipSync(head + body + tail).length >= target) break;
  }
}
const src = head + body + tail;
writeFileSync(out, src);
console.log(JSON.stringify({ targetMiB, mods: n, rawMiB: +(src.length/1048576).toFixed(2), gzipMiB: +(gzipSync(src).length/1048576).toFixed(2) }));
