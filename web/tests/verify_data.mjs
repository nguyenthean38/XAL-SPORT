// Kiểm thử dữ liệu web: chạy đúng mã JavaScript của trang (assets/lib.js, views.js) trên dữ liệu đã xuất và so với
// kết quả của pipeline Python. Dùng: node web/tests/verify_data.mjs
//   1. φ tính trong trình duyệt từ bảng v(S) = φ của bước 11 (mẫu trong data/verify.json)
//   2. Σφ = ŷ − v(∅) trên MỌI pha bóng của mọi trận
//   3. tổng điểm cả giải và thứ hạng do trang tính = outputs/wc2022/shapley/season_ranking.csv (bước 13)
//   4. số pha bóng, số cầu thủ, số nhóm con khớp provenance
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const web = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const stub = () => new Proxy(function () {}, { get: (t, k) => (k === Symbol.toPrimitive ? () => "" : stub()), apply: () => stub() });
const ctx = vm.createContext({ console, atob, Math, Float64Array, Uint8Array, Map, Set, Object, Array, String, Number, JSON, isFinite, Promise, Error, Symbol, Proxy,
  document: { addEventListener() {}, createElement: stub(), createElementNS: stub(), getElementById: stub(), head: { appendChild() {} } }, location: { hash: "" }, innerWidth: 1200, innerHeight: 800 });
ctx.window = ctx;
const run = (rel) => vm.runInContext(fs.readFileSync(path.join(web, rel), "utf8"), ctx, { filename: rel });
run("assets/lib.js"); run("data/core.js"); run("assets/explorer.js"); run("assets/views.js");
const api = vm.runInContext("({ WC, credits, vtable, shapley, interactions, seasonTable })", ctx);
const C = api.WC.core;
let failed = 0;
const check = (name, value, tol) => { const ok = Number.isFinite(value) && Math.abs(value) <= tol; if (!ok) failed++; console.log(`${ok ? "ĐẠT " : "LỆCH"}  ${name}: ${value.toExponential(2)} (ngưỡng ${tol})`); };

for (const m of C.matches) run(`data/m/${m.id}.js`);
const verify = JSON.parse(fs.readFileSync(path.join(web, "data/verify.json"), "utf8"));
const find = (mid, pid) => api.WC.matches[mid].poss.find((p) => p.id === pid);

let dPhi = 0;
for (const v of verify) { const cr = api.credits(find(v.match_id, v.possession)); v.phi.forEach((x, i) => { dPhi = Math.max(dPhi, Math.abs(x - cr.phi[i])); }); }
check(`φ tính bằng JavaScript so với bước 11 (${verify.length} pha bóng mẫu)`, dPhi, 1e-12);

let gap = 0, nPoss = 0, nCoal = 0, dFull = 0, sumI = 0;
for (const m of C.matches) for (const p of api.WC.matches[m.id].poss) {
  const cr = api.credits(p), v = api.vtable(p);
  gap = Math.max(gap, cr.gap); nPoss++; nCoal += v.length;
  dFull = Math.max(dFull, Math.abs(v[v.length - 1] - p.yh), Math.abs(v[0] - p.v0));
  if (nPoss % 400 === 0) {                              // tính chất của chỉ số tương tác: φ_i = v({i}) − v(∅) + ½ Σ_j I_ij chỉ đúng khi trò chơi bậc 2; ở đây kiểm tính đối xứng
    const I = api.interactions(v); for (let i = 0; i < I.length; i++) for (let j = 0; j < I.length; j++) sumI = Math.max(sumI, Math.abs(I[i][j] - I[j][i]));
  }
}
check(`sai lệch tính hiệu quả lớn nhất trên ${nPoss} pha bóng`, gap, 1e-12);
check("v(N) và v(∅) trong bảng so với ŷ, v0 đã xuất", dFull, 0);
check("ma trận tương tác đối xứng", sumI, 0);
check("số pha bóng so với provenance", nPoss - C.provenance.target.n_graphs, 0);
check("số nhóm con so với bước 18", nCoal - C.shapley_info.n_coalitions, 0);
check("số trận", C.matches.length - C.provenance.target.n_matches, 0);

const { list } = api.seasonTable();
const mine = new Map(list.map((a) => [a.id, a]));
let dShap = 0, dRank = 0, dMin = 0;
const ranked = list.filter((a) => a.matches >= 3).sort((a, b) => b.tot.shap_mean - a.tot.shap_mean);
const rank = new Map(ranked.map((a, i) => [a.id, i + 1]));
for (const r of C.season_ranking_check) {
  const a = mine.get(r.player_id);
  dShap = Math.max(dShap, Math.abs(a.tot.shap_mean - r.shap)); dMin = Math.max(dMin, Math.abs(a.minutes - r.minutes) + Math.abs(a.matches - r.matches));
  dRank = Math.max(dRank, Math.abs(rank.get(r.player_id) - r.shap_rank));
}
check(`tổng điểm Shapley cả giải so với bước 13 (${C.season_ranking_check.length} cầu thủ)`, dShap, 5e-4);   // dữ liệu web làm tròn 5 chữ số mỗi trận
check("số trận và số phút so với bước 13", dMin, 0);
check("thứ hạng Shapley so với bước 13", dRank, 0);
check("số cầu thủ từ 3 trận trở lên", ranked.length - C.season_ranking_check.length, 0);

console.log(failed ? `\n${failed} phép kiểm LỆCH` : "\nMọi phép kiểm đều đạt");
process.exit(failed ? 1 : 0);
