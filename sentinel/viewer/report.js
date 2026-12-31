"use strict";
const byId = id => document.getElementById(id);
const runs = JSON.parse(byId("data").textContent);
const names = {clean:"Clean baseline", rounding:"Price rounding", retry:"Order retry", stock:"Last unit"};
const scenarios = {
  clean:"All checkout rules enabled. Each case starts with a fresh shop.",
  rounding:"The shop rounds discounts down. A half-cent tie makes the order one cent too expensive.",
  retry:"The shop ignores the order key. Retrying a request can create a second receipt.",
  stock:"The shop skips the final stock check. Two buyers can order the same last item."
};
const esc = raw => String(raw).replace(/[&<>"']/g, c => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
}[c]));
const icon = name => '<svg class="icon" aria-hidden="true"><use href="#i-' + name + '"/></svg>';
const num = x => x.toLocaleString("en-US");
const elapsed = ms => ms < 1000 ? (ms < 1 ? "<1" : Math.round(ms)) + " ms" : (ms/1000).toFixed(2) + " s";
const origin = runs.find(r => r.mode === "clean");
const mutations = runs.filter(r => r.mode !== "clean");
const passed = r => r.cases.filter(t => t.status === "passed").length;
const issues = r => r.cases.length - passed(r);
const show = x => typeof x === "string" ? x : JSON.stringify(x);
const summary = (value, total, caption, color) => {
  const percentage = total ? Math.round(value*100/total) : 0;
  return '<div class="stat"><svg aria-hidden="true" width="45" height="45" viewBox="0 0 44 44">' +
    '<circle cx="22" cy="22" r="18" fill="none" stroke="#2d384e" stroke-width="4"/>' +
    '<circle cx="22" cy="22" r="18" fill="none" stroke="' + color + '" stroke-width="4" ' +
    'pathLength="100" stroke-dasharray="' + percentage + ' 100" stroke-linecap="round" transform="rotate(-90 22 22)"/>' +
    '<path d="' + (percentage === 100 ? "m15 22 5 5 9-10" : "M22 14v10m0 5v1") +
    '" stroke="' + color + '" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' +
    '</svg><strong>' + value + ' / ' + total + '</strong><span>' + caption + '</span></div>';
};

let run, active, filter, visible;
const mark = state => '<span class="status ' + esc(state) + '" aria-label="' + esc(state) + '" role="img">' +
  icon(state === "passed" ? "check" : state === "skipped" ? "skip" : "close") + '</span>';
const score = row => (row.status === "passed" ? 10 : 0) + ["Browser","HTTP","Rules"].indexOf(row.layer);
function updateRuns(){
  byId("runs").innerHTML = runs.map(r =>
    '<button class="run" data-mode="' + esc(r.mode) + '" type="button" aria-pressed="' + (r === run) + '">' +
    '<span class="run-label">' + icon(r.mode) + names[r.mode] + '</span>' +
    '<span class="statline"><span class="good">' + passed(r) + ' passed</span><span class="' +
    (issues(r) ? 'bad' : '') + '">' + issues(r) + (issues(r) === 1 ? ' issue' : ' issues') + '</span>' +
    '<span class="time">' + esc(elapsed(r.duration_ms)) + '</span></span>' +
    '<span class="track" aria-hidden="true">' + r.cases.map(t =>
      '<span class="' + esc(t.status) + '" title="' + esc(t.id) + '"></span>').join("") + '</span></button>'
  ).join("");
  const failedGate = !!run.problems.length;
  const caption = failedGate ? "Gate failed." : run.mode === "clean" ? "Baseline passed." : "Seeded fault detected.";
  byId("gate").innerHTML = '<strong class="' + (failedGate ? "bad" : "good") + '">' + caption + '</strong> ' +
    esc(failedGate ? run.problems.join(" · ") : scenarios[run.mode]);
  byId("environment").textContent = [run.platform, "Python " + run.python, "pytest " + run.pytest, "Selenium " + run.selenium, run.browser].filter(Boolean).join("  ·  ");
  byId("meta").innerHTML = icon("clock") + esc(run.started.slice(0,16).replace("T", "  ") + " UTC") +
    ' <span>·</span> ' + run.cases.length + ' cases <span>·</span> ' +
    num(run.cases.reduce((a, c) => a + c.checks.length, 0)) + ' assertions';
}

function listCases(){
  const needle = byId("query").value.trim().toLowerCase();
  const layer = byId("layer").value;
  const base = run.cases.filter(t =>
    (!layer || t.layer === layer) &&
    [t.title, t.id, t.layer, ...t.checks.map(x => x.label)].join(" ").toLowerCase().includes(needle)
  );
  visible = base.filter(row => filter === "all" || ((filter === "passed") === (row.status === "passed")))
    .sort((a,b) => score(a)-score(b) || a.id.localeCompare(b.id));
  if (!visible.includes(active)) active = visible[0];
  byId("count").textContent = visible.length;
  const n = base.filter(t => t.status === "passed").length;
  byId("states").innerHTML = [
    ["all", "All " + base.length], ["issues", "Issues " + (base.length - n)], ["passed", "Passed " + n]
  ].map(([value,label]) => '<button type="button" data-filter="' + value + '" aria-pressed="' +
    (filter === value) + '">' + label + '</button>').join("");
  byId("list").innerHTML = visible.map(t =>
    '<button type="button" class="test" data-case="' + esc(t.id) + '" aria-pressed="' + (active === t) + '">' +
    mark(t.status) + '<span><span class="test-name">' + esc(t.title) + '</span><span class="test-meta">' +
    esc(t.id) + ' <span>·</span> ' + esc(t.layer) + '</span></span><span class="duration">' +
    esc(elapsed(t.duration_ms)) + '</span><span class="chevron">' + icon("go") + '</span></button>'
  ).join("") || '<div class="empty">No matching cases.<button type="button" data-clear>Clear filters</button></div>';
  byId("list").scrollTop = 0;
  inspect();
}

function diff(label, value, color){
  const printed = show(value);
  return '<section><div class="caption">' + label + '</div><code class="value ' + color +
    (printed.length > 12 ? " long" : "") + '">' + esc(printed) + '</code></section>';
}

function peers(id) {
  if (runs.length < 2) return "";
  const options = runs.map(other => {
    const match = other.cases.find(t => t.id === id);
    if (!match) return "";
    return '<button type="button" data-peer="' + esc(other.mode) + '"' + (other === run ? ' disabled' : '') +
      '>' + mark(match.status) + names[other.mode] + '</button>';
  });
  return '<p class="repro caption">Compare ' + esc(id) + ' across runs</p><div class="peers">' + options.join("") + '</div>';
}

function inspect(){
  const t = active;
  if (!t) {
    byId("details").innerHTML = '<p class="empty">Select a case to inspect its checks.</p>';
    return;
  }
  const bad = t.checks.find(c => !c.ok);
  const capture = t.screenshot && t.screenshot.startsWith("data:image/png;base64,");
  const detail = bad ? bad.label : t.error || (t.status === "skipped" ? "Skipped during this run." : "All recorded checks passed.");
  const replay = 'uv run python -m pytest -q --fault ' + run.mode + ' ' + (t.nodeid || "");
  byId("details").innerHTML =
    '<button type="button" class="back" id="back">↑ Back to test cases</button>' +
    '<div class="detail-head">' + mark(t.status) + '<span class="' + (t.status==="passed"?"good":"bad") + '">' +
    esc(t.status.toUpperCase()) + '</span> · ' + esc(t.id) + ' · ' + esc(t.layer) +
    '<span class="duration">' + esc(elapsed(t.duration_ms)) + '</span></div>' +
    '<h3>' + esc(t.title) + '</h3><p class="scenario">' + esc(detail) + '</p>' +
    (bad ? '<div class="diff">' + diff("Expected",bad.expected,"good") + icon("arrow") + diff("Observed",bad.actual,"bad") + '</div>' : "") +
    (capture ? '<div class="shot"><div class="shot-header"><span class="caption">Browser capture</span><span>Enlarge</span></div>' +
       '<button type="button" id="expand" aria-label="Enlarge browser capture"><img alt="Checkout page at the failing assertion" src="' +
       esc(t.screenshot) + '"><span class="expand">' + icon("expand") + '</span></button></div>' : "") +
    '<details ' + (!capture ? 'open' : '') + '><summary>Recorded checks (' + t.checks.length + ')</summary>' +
    t.checks.map(c => '<div class="check-row">' + mark(c.ok ? "passed":"failed") + '<div>' + esc(c.label) +
      '<code>' + (c.ok ? esc(show(c.actual)) : 'Expected ' + esc(show(c.expected)) + ' · Observed ' + esc(show(c.actual))) +
      '</code></div></div>').join("") + '</details>' +
    peers(t.id) + '<div class="repro caption">' + icon("code") + ' Reproduce locally</div>' +
    '<div class="command"><code id="command">' + esc(replay) + '</code><button type="button" id="copy" title="Copy command" aria-label="Copy command">' +
    icon("copy") + '</button></div>';
}

function choose(r) {
  run = r;
  filter = "all";
  active = null;
  byId("query").value = byId("layer").value = "";
  updateRuns();
  listCases();
}

byId("runs").addEventListener("click", event => {
  const target = event.target.closest("[data-mode]");
  if (!target) return;
  choose(runs.find(r => r.mode === target.dataset.mode));
  byId("runs").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
});
byId("states").addEventListener("click", event => {
  const button = event.target.closest("[data-filter]");
  if (!button) return;
  filter = button.dataset.filter;
  listCases();
  byId("states").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
});
byId("query").addEventListener("input",listCases);
byId("layer").addEventListener("change",listCases);
byId("list").addEventListener("click", event => {
  if (event.target.closest("[data-clear]")) {
    choose(run);
    byId("query").focus();
    return;
  }
  const button = event.target.closest("[data-case]");
  if (!button) return;
  active = visible.find(t => t.id === button.dataset.case);
  for (const b of byId("list").querySelectorAll(".test")) b.setAttribute("aria-pressed",String(b === button));
  inspect();
  if (matchMedia("(max-width:960px)").matches) {
    byId("inspector").focus({preventScroll:true});
    byId("inspector").scrollIntoView();
  }
});
byId("details").addEventListener("click", async event => {
  const peer = event.target.closest("[data-peer]");
  if (peer) {
    const id = active.id;
    choose(runs.find(r => r.mode === peer.dataset.peer));
    active = visible.find(t => t.id === id);
    listCases();
    byId("list").querySelector('[aria-pressed="true"]').scrollIntoView({block:"nearest"});
    byId("inspector").focus({preventScroll:true});
    byId("inspector").scrollIntoView({block:"start"});
  }
  if (event.target.closest("#expand")) {
    byId("capture-title").textContent = active.id + "  /  " + names[run.mode];
    byId("large").src = active.screenshot;
    byId("zoom").showModal();
  }
  if (event.target.closest("#back")) {
    const selected = byId("list").querySelector('[aria-pressed="true"]');
    byId("explorer").scrollIntoView();
    selected.scrollIntoView({block:"nearest"});
    selected.focus({preventScroll:true});
  }
  const button = event.target.closest("#copy");
  if (button) {
    const code = byId("command");
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      button.textContent = "Selected";
    }
  }
});
byId("close").addEventListener("click", () => byId("zoom").close());
byId("download").addEventListener("click", () => {
  const clean = JSON.stringify(runs, (key,value) => key === "screenshot" ? undefined : value, 2);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([clean], {type:"application/json"}));
  link.download = "checkout-results.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),1000);
});

byId("summary").innerHTML =
  (origin ? summary(passed(origin),origin.cases.length,"Baseline passed","#5bdfb3") : "") +
  (mutations.length ? summary(mutations.filter(r => !r.problems.length).length,mutations.length,"Faults caught","#89a4ff") : "");
choose(runs.find(r => r.problems.length) || runs.find(r => issues(r)) || runs[0]);
byId("app").hidden = false;
