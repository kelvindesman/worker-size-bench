// Builds arm dirs: single (one file) or multi (entry statically importing 16 padded modules).
import { mkdirSync, writeFileSync, rmSync } from "node:fs";
import { gzipSync } from "node:zlib";
import crypto from "node:crypto";
const [, , mibStr, layout, dir] = process.argv;
const target = Number(mibStr) * 1048576;
rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
const rnd = () => crypto.randomBytes(6).toString("hex");
let n = 0;
const mod = (arr) => { const a=rnd(),b=rnd(),c=rnd(); n++; return `${arr}.push(function m_${a}(x){const o_${b}={k_${c}:"${rnd()}${rnd()}",n:${Math.floor(Math.random()*1e9)}};if(x>${n%97}){return o_${b}.n+x*${n%13}}let s_${a}=0;for(let i=0;i<x;i++){s_${a}+=String(o_${b}.k_${c}).charCodeAt(i%8)}return s_${a}});\n`; };
const fetchSrc = (count) => `export default { async fetch(req) { return new Response("ok " + ${count}, { headers: { "cache-control": "no-store" } }); } };\n`;
const K = layout === "multi" ? 16 : 1;
const bodies = Array.from({ length: K }, () => []);
let total = 0;
if (target > 0) {
  outer: while (true) {
    for (let k = 0; k < K; k++) for (let i = 0; i < 500; i++) bodies[k].push(mod("M"));
    total = bodies.reduce((s, b) => s + gzipSync(b.join("")).length, 0);
    if (total >= target) break outer;
  }
}
if (K === 1) {
  writeFileSync(`${dir}/index.mjs`, `const M=[];\n${bodies[0].join("")}export const __n=M.length;\n` + fetchSrc("M.length"));
} else {
  let imports = "";
  for (let k = 0; k < K; k++) {
    writeFileSync(`${dir}/p${k}.mjs`, `const M=[];\n${bodies[k].join("")}export const n=M.length;\n`);
    imports += `import { n as n${k} } from "./p${k}.mjs";\n`;
  }
  writeFileSync(`${dir}/index.mjs`, imports + fetchSrc(Array.from({length:K},(_, k)=>`n${k}`).join("+")));
}
console.log(JSON.stringify({ dir, layout, mods: n, gzipMiB: +(total/1048576).toFixed(2) }));
