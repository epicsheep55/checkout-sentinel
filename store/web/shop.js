"use strict";

const $ = (id) => document.getElementById(id);
const money = (cents) => "$" + (cents / 100).toFixed(2);
const escapeText = (s) => String(s).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

const state = {
  products: [], items: {}, promo: "", quote: null, receipt: null,
  // The key belongs to a checkout intent. Retries reuse the same frozen payload.
  intent: null, busy: true
};

const messages = {
  INVALID_PROMO: "That code is not valid. Try DESK15.",
  INSUFFICIENT_STOCK: "Stock just changed. Remove unavailable items and try again.",
  KEY_REUSED: "The order changed. Start a new bag.",
};

async function request(path, payload, key) {
  const options = payload ? {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(key ? { "Idempotency-Key": key } : {}) },
    body: JSON.stringify(payload),
  } : {};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function phase(value) {
  state.busy = ["loading", "pricing", "placing"].includes(value);
  document.body.dataset.phase = value;
  $("bag").setAttribute("aria-busy", String(state.busy));
  updateControls();
}

function updateControls() {
  const empty = !Object.keys(state.items).length;
  for (const product of state.products) {
    const sku = product.sku;
    const capped = (state.items[sku] || 0) >= product.stock;
    const button = $("add-" + sku);
    button.disabled = state.busy || capped || !!state.receipt;
    button.textContent = !product.stock ? "Sold out" : capped ? "In bag" : "+ Add";
    if ($("plus-" + sku)) $("plus-" + sku).disabled = state.busy || capped;
    if ($("minus-" + sku)) $("minus-" + sku).disabled = state.busy;
  }
  $("apply").disabled = $("promo").disabled = state.busy || empty;
  $("place").disabled = state.busy || !state.quote;
  $("place").setAttribute("aria-busy", String(document.body.dataset.phase === "placing"));
  for (const id of ["remove", "again", "replay"]) $(id).disabled = state.busy;
}

function picture(sku) {
  return '<svg aria-hidden="true" class="art ' + sku + '" viewBox="0 0 240 270"><use href="/objects.svg#' + sku + '"></use></svg>';
}

async function refresh() {
  const data = await request("/api/catalog");
  $("mode").textContent = data.mode === "clean" ? "Test shop" : "Fault · " + data.mode;
  state.products = data.products.filter((item) => ["pad","tray","lamp"].includes(item.sku));
  $("products").innerHTML = state.products.map(({ sku, name, description, cents }, index) =>
    '<article class="item"><div class="picture">' + picture(sku) +
    '<span class="index">0' + (index + 1) + '</span></div>' +
    '<h3>' + escapeText(name) + '</h3><p class="description">' + escapeText(description) + '</p>' +
    '<div class="row"><span>' + money(cents) + '</span>' +
    '<button type="button" id="add-' + sku + '" data-test="add-' + sku + '" data-sku="' + sku +
    '" aria-label="Add ' + escapeText(name) + '" class="add">+ Add</button></div></article>'
  ).join("");
  $("products").setAttribute("aria-busy","false");
  updateControls();
}

function renderCart() {
  const count = Object.values(state.items).reduce((n,q) => n + q, 0);
  $("bag-count").textContent = state.receipt ? "0" : String(count);
  $("empty").hidden = !!count;
  const active = document.activeElement?.id;
  $("lines").innerHTML = state.products.filter(({sku}) => state.items[sku]).map(({ sku, name, cents }) => {
    const qty = state.items[sku];
    const adjust = (op, label, sign) => '<button id="' + op + '-' + sku + '" data-test="' + op + '-' +
      sku + '" data-op="' + op + '" data-sku="' + sku + '" type="button" aria-label="' +
      label + ' ' + escapeText(name) + '">' + sign + '</button>';
    return '<div class="line">' + picture(sku) + '<div><strong>' + escapeText(name) + '</strong>' +
      '<div class="stepper">' + adjust("minus",qty === 1 ? "Remove" : "Decrease","−") +
      '<span data-test="qty-' + sku + '">' + qty + '</span>' + adjust("plus","Increase","+") +
      '</div></div><span class="price">' + money(qty * cents) + '</span></div>';
  }).join("");
  if (active && $(active)) $(active).focus({preventScroll:true});
  $("promo-form").hidden = !!state.promo;
  $("promo-active").hidden = !state.promo;
}

function renderPrice() {
  const q = state.quote;
  const noAmount = Object.keys(state.items).length ? "—" : "$0.00";
  $("subtotal").textContent = q ? money(q.subtotal) : noAmount;
  $("discount").textContent = q?.discount ? "−" + money(q.discount) : "";
  $("saving-row").hidden = !q?.discount;
  $("shipping").textContent = q ? (q.shipping ? money(q.shipping) : "Free") : "—";
  $("total").textContent = q ? money(q.total) : noAmount;
}

async function showProblem(error) {
  if (error.message === "INSUFFICIENT_STOCK") {
    state.quote = null;
    renderPrice();
    try { await refresh(); } catch { /* Keep the actionable stock error visible. */ }
  }
  $("error").textContent = messages[error.message] || "Unable to reach the local shop. Try again.";
}

async function reprice(promo) {
  if (state.busy || state.receipt) return;
  $("error").textContent = "";
  state.intent = state.quote = null;
  if (!Object.keys(state.items).length) {
    state.promo = $("promo").value = "";
    renderCart();
    renderPrice();
    phase("ready");
    return;
  }
  renderCart();
  renderPrice();
  phase("pricing");
  try {
    state.quote = await request("/api/quote", {items: state.items, promo});
    state.promo = promo.trim().toUpperCase();
    if (!state.promo) $("promo").value = "";
    $("promo-form").hidden = !!state.promo;
    $("promo-active").hidden = !state.promo;
    renderPrice();
    phase("ready");
  } catch (error) {
    await showProblem(error);
    phase("error");
  }
}

async function placeOrder() {
  if (state.busy || (!state.quote && !state.intent)) return;
  $("error").textContent = "";
  phase("placing");
  state.intent ??= {key: crypto.randomUUID(), payload:{items:{...state.items}, promo:state.promo}};
  try {
    const result = await request("/api/orders", state.intent.payload, state.intent.key);
    state.receipt = result;
    $("bag-count").textContent = "0";
    $("cart").hidden = true;
    $("bag-title").textContent = "Receipt";
    $("order").textContent = result.order;
    $("paid").textContent = money(result.quote.total);
    $("replay-state").textContent = result.replayed ? "Replayed" : "Created";
    $("receipt").hidden = false;
    $("thanks").focus({preventScroll:true});
    phase("confirmed");
  } catch (error) {
    await showProblem(error);
    phase("error");
  }
}

async function reset() {
  if (state.busy && state.products.length) return;
  phase("loading");
  try {
    await refresh();
    state.items = {};
    state.promo = $("promo").value = $("error").textContent = "";
    state.quote = state.receipt = state.intent = null;
    $("bag-title").textContent = "Your bag";
    $("receipt").hidden = true;
    $("cart").hidden = false;
    renderCart();
    renderPrice();
    phase("ready");
  } catch (error) {
    await showProblem(error);
    phase("error");
  }
}

function edit(event) {
  const button = event.target.closest("button[data-sku]");
  if (!button || button.disabled || state.busy || state.receipt) return;
  const sku = button.dataset.sku;
  const qty = (state.items[sku] || 0) + (button.dataset.op === "minus" ? -1 : 1);
  if (qty) state.items[sku] = qty;
  else delete state.items[sku];
  reprice(state.promo);
}

$("products").addEventListener("click", edit);
$("lines").addEventListener("click", edit);
$("promo-form").addEventListener("submit", (event) => {
  event.preventDefault();
  reprice($("promo").value);
});
$("remove").addEventListener("click", () => reprice(""));
$("place").addEventListener("click", placeOrder);
$("replay").addEventListener("click", placeOrder);
$("again").addEventListener("click", reset);
reset();
