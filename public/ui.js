"use strict";
const $ = (q, parent = document) => parent.querySelector(q);
const $$ = (q, parent = document) => Array.from(parent.querySelectorAll(q));
const catalog = JSON.parse($("#catalog").textContent);
const products = new Map(catalog.map((p) => [p.id, p]));
const money = (cents) => "EGP " + (cents / 100).toLocaleString("en-US", {
  minimumFractionDigits: cents % 100 ? 2 : 0, maximumFractionDigits: 2,
});
const normalize = (s) => s.toLowerCase().replace(/(\d)\s+(?=kg|g\b)/g, "$1").replaceAll("-", " ");
function match(p, text) {
  const haystack = normalize([p.name, p.brand, p.category, p.flavor, p.pack,
    p.servings && p.servings + " servings"].join(" "));
  return normalize(text.trim()).split(/\s+/).every((word) => haystack.includes(word));
}
let toastTimer;
function notify(text) {
  const toast = $("#toast");
  toast.hidden = false;
  toast.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.hidden = true), 2400);
}
function read(key) {
  try {
    const data = JSON.parse(localStorage.getItem("hub.egp." + key));
    return Array.isArray(data) ? data : [];
  } catch {
    return [];
  }
}
function write(key, value) {
  try {
    localStorage.setItem("hub.egp." + key, JSON.stringify(value));
  } catch {
    notify("Allow browser storage to save your changes.");
  }
}
function make(type, value, cls) {
  const el = document.createElement(type);
  if (cls) el.className = cls;
  if (value !== undefined) el.textContent = value;
  return el;
}
function image(p) {
  const photo = make("img");
  photo.src = p.image;
  photo.alt = "";
  photo.width = 46;
  photo.height = 48;
  return photo;
}
function openPanel(name) {
  const target = document.getElementById(name);
  if (!target) return;
  $("dialog[open]")?.close();
  target.showModal();
  if (name === "search") {
    search.focus();
    suggestions();
  }
}
const search = $("#search input");
function suggestions() {
  const results = $(".suggestions");
  results.replaceChildren();
  const matches = catalog.filter((p) => match(p, search.value)).slice(0, 5);
  for (const p of matches) {
    const link = make("a", undefined, "found");
    link.href = "/product/" + p.id;
    const info = make("span", p.name);
    info.append(make("small", [p.brand, p.pack, p.flavor].filter(Boolean).join(" · ")));
    link.append(image(p), info, make("b", money(p.cents)));
    results.append(link);
  }
  if (!matches.length)
    results.append(make("p", "No matches. Try another name or brand."));
}
search.addEventListener("input", suggestions);
for (const dialog of $$("dialog")) {
  dialog.addEventListener("click", (e) => {
    const box = dialog.getBoundingClientRect();
    if (
      e.target === dialog &&
      (e.clientX < box.left ||
        e.clientX > box.right ||
        e.clientY < box.top ||
        e.clientY > box.bottom)
    )
      dialog.close();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape")
    for (const d of $$("header details[open]")) d.open = false;
});
const listing = $("#listing");
const filters = $(".filters");
if (filters) {
  const params = new URLSearchParams(location.search);
  for (const el of filters.elements) el.value = params.get(el.name) || "";
  filters.addEventListener("input", () => filter(true));
  filters.addEventListener("submit", (e) => {
    e.preventDefault();
    filter(true);
  });
}
function filter(update = false) {
  if (!listing) return;
  const params = new URLSearchParams(new FormData(filters));
  const savedOnly = $("#shop").dataset.saved === "1";
  for (const key of [...params.keys()])
    if (!params.get(key)) params.delete(key);
  if (update)
    history.replaceState(
      null,
      "",
      location.pathname + (params.size ? "?" + params : ""),
    );
  const sort = params.get("sort"),
    cat = params.get("category"),
    brand = params.get("brand");
  const ordered = catalog.filter(
    (p) =>
      (!savedOnly || saved.has(p.id)) &&
      (!cat || p.category === cat) &&
      (!brand || p.brand === brand) &&
      (!params.get("budget") || p.cents <= Number(params.get("budget")) * 100) &&
      match(p, params.get("search") || ""),
  );
  if (sort === "asc") ordered.sort((a, b) => a.cents - b.cents);
  if (sort === "desc") ordered.sort((a, b) => b.cents - a.cents);
  if (sort === "serving") ordered.sort((a,b) => (a.perServing ?? Infinity) - (b.perServing ?? Infinity));
  if (sort === "new") ordered.reverse();
  for (const node of $$(".product", listing)) node.hidden = true;
  for (const p of ordered) {
    const node = $('[data-id="' + p.id + '"]', listing);
    node.hidden = false;
    listing.append(node);
  }
  $("#results").textContent =
    ordered.length + (ordered.length === 1 ? " product" : " products");
  $("#no-results").hidden = Boolean(ordered.length);
  if (!savedOnly) $("#shop h1").textContent = cat || brand || "All products";
}
let saved = new Set(read("saved").filter((id) => products.has(id)));
function favorites() {
  for (const b of $$("[data-fav]")) {
    const id = Number(b.dataset.fav),
      active = saved.has(id);
    b.setAttribute("aria-pressed", String(active));
    b.setAttribute(
      "aria-label",
      (active ? "Unsave " : "Save ") + products.get(id).name,
    );
  }
  $("#saved-dot").hidden = !saved.size;
  filter();
}
let cart = new Map();
function restore() {
  cart.clear();
  let changed = false;
  for (const row of read("cart")) {
    if (!Array.isArray(row)) continue;
    const [id, q] = row,
      p = products.get(id);
    if (!p?.stock || !Number.isInteger(q) || q < 1) {
      changed = true;
      continue;
    }
    const count = Math.min(q, p.stock, 99);
    changed ||= count !== q;
    cart.set(id, count);
  }
  if (changed && catalog.length) {
    notify("Your cart was updated to match available stock.");
    write("cart", [...cart]);
  }
}
function control(label, symbol, id, qty) {
  const button = make("button");
  button.type = "button";
  button.setAttribute("aria-label", label);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#i-" + symbol);
  svg.setAttribute("width", "17");
  svg.setAttribute("height", "17");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.8");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  button.append(svg);
  button.addEventListener("click", () => change(id, qty));
  return button;
}
function line(p, q, readonly) {
  const item = make("div", undefined, "line");
  const info = make("div"),
    name = make("a", p.name);
  name.href = "/product/" + p.id;
  info.append(
    name,
    make("small", [p.brand, p.pack, p.flavor, readonly ? q + " × " + money(p.cents) : ""].filter(Boolean).join(" · ")),
  );
  if (!readonly) {
    const qty = make("div", undefined, "quantity");
    const inc = control("Increase " + p.name, "plus", p.id, q + 1);
    inc.disabled = q >= Math.min(p.stock, 99);
    const dec = control("Decrease " + p.name, "minus", p.id, q - 1);
    dec.disabled = q === 1;
    qty.append(
      dec,
      make("span", q),
      inc,
      control("Remove " + p.name, "trash", p.id, 0),
    );
    info.append(qty);
  }
  item.append(image(p), info, make("strong", money(q * p.cents)));
  return item;
}
function drawCart() {
  let total = 0,
    count = 0;
  const rows = [];
  for (const [id, q] of cart) {
    const p = products.get(id);
    total += p.cents * q;
    count += q;
    rows.push([id, q, p.cents]);
  }
  for (const box of $$("[data-lines]")) {
    box.replaceChildren();
    if (!count) box.append(make("div", "Your cart is empty.", "empty"));
    for (const [id, q] of cart)
      box.append(line(products.get(id), q, box.hasAttribute("data-readonly")));
  }
  for (const el of $$("[data-count]"))
    el.textContent = count > 99 ? "99+" : count;
  for (const el of $$("[data-total]")) el.textContent = money(total);
  for (const el of $$("[data-has-items]")) el.hidden = !count;
  if ($("#checkout"))
    $("#checkout input[name=cart]").value = JSON.stringify(rows);
}
function change(id, qty) {
  const p = products.get(id);
  if (qty > Math.min(p.stock, 99)) {
    notify("Cart limit for " + p.name + " is " + Math.min(p.stock, 99) + ".");
    return false;
  }
  if (qty) cart.set(id, qty);
  else cart.delete(id);
  write("cart", [...cart]);
  drawCart();
  return true;
}
const quantity = $("#quantity");
function validQuantity() {
  const value = Math.trunc(Number(quantity.value) || 1);
  quantity.value = Math.max(1, Math.min(value, Number(quantity.max)));
  return Number(quantity.value);
}
quantity?.addEventListener("change", validQuantity);
document.addEventListener("click", (event) => {
  const source = event.target;
  for (const d of $$("header details[open]"))
    if (!d.contains(source)) d.open = false;
  const btn = source.closest("button,a");
  if (!btn) return;
  const data = btn.dataset;
  if (data.open) {
    event.preventDefault();
    openPanel(data.open);
  }
  if (btn.hasAttribute("data-close")) btn.closest("dialog").close();
  if (btn.hasAttribute("data-dismiss")) btn.closest(".flash").remove();
  if (data.compare) toggleCompare(Number(data.compare));
  if (data.fav) {
    const id = Number(data.fav);
    if (saved.has(id)) saved.delete(id);
    else saved.add(id);
    write("saved", [...saved]);
    favorites();
    notify(saved.has(id) ? "Saved to wishlist" : "Removed from wishlist");
  }
  if (data.step) {
    quantity.value = validQuantity() + Number(data.step);
    validQuantity();
  }
  if (data.add) {
    const id = Number(data.add);
    const n = btn.closest(".buy") ? validQuantity() : 1;
    if (change(id, (cart.get(id) || 0) + n)) openPanel("basket");
  }
});
document.addEventListener("submit", (e) => {
  if (e.target.dataset.confirm && !confirm(e.target.dataset.confirm))
    e.preventDefault();
  if (e.target.id === "checkout" && cart.size)
    $("button[type=submit],button.btn", e.target).disabled = true;
});
const finder = $("#finder-form");
function showMatches() {
  const {category, budget} = finder.elements;
  const count = catalog.filter((p) => (!category.value || category.value === p.category) &&
    (!budget.value || p.cents <= Number(budget.value) * 100)).length;
  $(".matches").textContent = count ? count + (count === 1 ? " matching product" : " matching products")
    : "No matches. Try a higher budget or a different category.";
  $("button", finder).disabled = !count;
}
finder.addEventListener("input", showMatches);
showMatches();

let selected = new Set();
function toggleCompare(id) {
  if (selected.has(id)) selected.delete(id);
  else if (selected.size < 3) selected.add(id);
  else return openPanel("compare");
  write("compare", [...selected]);
  drawComparison();
}
$("#compare-clear").addEventListener("click", () => {
  selected.clear();
  write("compare", []);
  drawComparison();
});
function drawComparison() {
  for (const btn of $$("[data-compare]")) {
    const active = selected.has(Number(btn.dataset.compare));
    btn.setAttribute("aria-pressed", String(active));
    $("span",btn).textContent = active ? "Selected" : "Compare";
  }
  $("#compare-bar").hidden = !selected.size;
  $("#compare-bar span").textContent = selected.size + "/3";
  const grid = $("#comparison");
  grid.replaceChildren();
  if (!selected.size) return $("#compare").close();
  for (const id of selected) {
    const p = products.get(id);
    const item = make("div", undefined, "compare-item");
    const link = make("a", p.name);
    link.href = "/product/" + id;
    const remove = make("button", "Remove", "link");
    remove.addEventListener("click", () => toggleCompare(id));
    item.append(image(p), make("small", p.brand), link, make("strong", money(p.cents)));
    for (const [label,value] of [["Pack",p.pack],["Flavor",p.flavor],
      ["Servings",p.servings],["Per serving",p.perServing && money(p.perServing)]]) {
      const row = make("div");
      row.append(make("small", label), make("b", value || "—"));
      item.append(row);
    }
    item.append(remove);
    grid.append(item);
  }
}
function sync() {
  selected = new Set(read("compare").filter(id => products.has(id)).slice(0,3));
  drawComparison();
  saved = new Set(read("saved").filter((id) => products.has(id)));
  restore();
  drawCart();
  favorites();
}
window.addEventListener("storage", sync);
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
if ($("[data-placed]")) write("cart", []);
sync();
