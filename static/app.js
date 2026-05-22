const newsEl = document.querySelector("#news");
const statusEl = document.querySelector("#status");
const collectBtn = document.querySelector("#collect");
const filters = [...document.querySelectorAll(".filter")];
const hasApi =
  ["127.0.0.1", "localhost", ""].includes(location.hostname) ||
  location.hostname.startsWith("192.168.") ||
  location.hostname.startsWith("10.") ||
  location.hostname.startsWith("172.");

let items = [];
let activeFilter = "all";
let staticMode = !hasApi;

function formatDate(value) {
  if (!value) return "date unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("ja-JP", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function render() {
  const visible =
    activeFilter === "all"
      ? items
      : items.filter((item) => (item.categories || []).includes(activeFilter));

  if (!visible.length) {
    newsEl.innerHTML = `<div class="empty">No saved items yet.</div>`;
    return;
  }

  newsEl.innerHTML = visible
    .map((item) => {
      const tags = (item.categories || ["news"])
        .map((category) => `<span class="tag">${escapeHtml(category)}</span>`)
        .join("");
      const summary = item.summary
        ? `<p class="summary">${escapeHtml(item.summary).slice(0, 420)}</p>`
        : "";
      return `
        <article class="item">
          <div class="item-header">
            <h2><a href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer">${escapeHtml(item.title)}</a></h2>
            <div>${tags}</div>
          </div>
          <div class="meta">
            <span>${escapeHtml(item.source)}</span>
            <span>${formatDate(item.published_at || item.fetched_at)}</span>
          </div>
          ${summary}
        </article>
      `;
    })
    .join("");
}

async function loadNews() {
  let response;
  if (hasApi) {
    response = await fetch("/api/news", { cache: "no-store" });
  }
  if (!response || !response.ok) {
    staticMode = true;
    response = await fetch("data/news.json", { cache: "no-store" });
  }
  items = await response.json();
  statusEl.textContent = `${items.length} saved items`;
  updateCollectButton();
  render();
}

async function collectNow() {
  collectBtn.disabled = true;
  collectBtn.textContent = "Collecting...";
  statusEl.textContent = "Collecting latest Eagles news...";
  try {
    const response = await fetch("/api/collect");
    const payload = await response.json();
    items = payload.items;
    const warning = payload.errors.length ? ` (${payload.errors.length} source warnings)` : "";
    statusEl.textContent = `Collected ${payload.count} items${warning}`;
    render();
  } finally {
    collectBtn.disabled = false;
    collectBtn.textContent = "Collect Now";
  }
}

filters.forEach((button) => {
  button.addEventListener("click", () => {
    filters.forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    activeFilter = button.dataset.filter;
    render();
  });
});

function updateCollectButton() {
  if (staticMode) {
    collectBtn.disabled = true;
    collectBtn.textContent = "Updated Daily";
  }
}

if (hasApi) {
  collectBtn.addEventListener("click", collectNow);
} else {
  updateCollectButton();
}
loadNews();
