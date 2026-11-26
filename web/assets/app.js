/* Khởi động và điều hướng theo #tên-trang. */
"use strict";

const ROUTES = [
  ["tong-quan", "Tổng quan", viewOverview],
  ["du-doan", "Dự đoán", viewPrediction],
  ["pha-bong", "Pha bóng", viewExplorer],
  ["cau-thu", "Cầu thủ", viewPlayers],
  ["so-sanh", "So sánh cách chấm", viewCompare],
  ["phuong-phap", "Phương pháp", viewMethod],
];

function route() {
  const name = (location.hash || "").replace(/^#/, ""), r = ROUTES.find((x) => x[0] === name) || ROUTES[0];
  document.querySelectorAll(".nav a").forEach((a) => (a.getAttribute("href") === "#" + r[0] ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  const main = document.getElementById("view");
  hideTip(); clear(main);
  const view = h("div.view");
  main.append(view);
  try { r[2](view); } catch (e) {
    console.error(e);
    view.append(h("div.note", h("strong", "Không dựng được trang này. "), String(e && e.message || e)));
  }
  window.scrollTo(0, 0);
  const cur = document.querySelector('.nav a[aria-current="page"]');
  if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: "nearest", inline: "center" });
}

function boot() {
  const nav = document.querySelector(".nav");
  for (const [id, label] of ROUTES) nav.append(h("a", { href: "#" + id }, label));
  if (!WC.core) {
    document.getElementById("view").append(h("div.wrap", h("div.note", h("strong", "Chưa có dữ liệu. "),
      "Không tìm thấy web/data/core.js. Hãy chạy: python -X utf8 scripts/19_export_web.py config_wc2022.yaml --source-config config.yaml")));
    return;
  }
  document.getElementById("foot-date").textContent = WC.core.generated_at;
  window.addEventListener("hashchange", route);
  route();
}
document.addEventListener("DOMContentLoaded", boot);
