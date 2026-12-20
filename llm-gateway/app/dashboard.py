"""Self-contained dashboard page served at GET /.

No external assets: inline CSS + vanilla JS + <canvas> charts.
It reads live numbers from /metrics; when no requests have been made
yet it shows clearly-labelled SAMPLE data so the layout is visible,
plus a button that sends a real demo request through the gateway.
"""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LLM Gateway — Dashboard</title>
<style>
  body { font-family: system-ui, -apple-system, Segoe UI, sans-serif;
         margin: 0; background: #0f172a; color: #e2e8f0; }
  header { padding: 20px 28px 4px; }
  h1 { margin: 0; font-size: 24px; }
  .sub { color: #94a3b8; margin-top: 4px; font-size: 14px; }
  .banner { margin: 14px 28px 0; padding: 10px 14px; border-radius: 8px;
            background: #713f12; color: #fde68a; font-size: 14px; display: none; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
          gap: 14px; padding: 18px 28px; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px;
          padding: 16px; }
  .card .label { color: #94a3b8; font-size: 12px; text-transform: uppercase;
                 letter-spacing: .06em; }
  .card .value { font-size: 28px; font-weight: 700; margin-top: 6px; }
  .panels { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 14px; padding: 0 28px 24px; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { text-align: left; padding: 8px 6px; border-bottom: 1px solid #334155; }
  th { color: #94a3b8; font-weight: 600; }
  button { background: #2563eb; color: #fff; border: 0; border-radius: 8px;
           padding: 10px 16px; font-size: 14px; cursor: pointer; }
  button:hover { background: #1d4ed8; }
  .actions { padding: 0 28px 8px; display: flex; gap: 10px; align-items: center; }
  #demoResult { color: #94a3b8; font-size: 13px; }
  canvas { width: 100%; height: 220px; }
</style>
</head>
<body>
<header>
  <h1>LLM Gateway with Smart Fallbacks</h1>
  <div class="sub">Per-team budgets &middot; token-bucket rate limits &middot;
  automatic provider failover &middot; mock providers by default (no API keys)</div>
</header>

<div class="banner" id="sampleBanner">
  SAMPLE DATA — no requests yet. Send a demo request below or POST to
  <code>/v1/chat</code> and this dashboard will show live gateway metrics.
</div>

<div class="actions">
  <button onclick="sendDemo(false)">Send demo request</button>
  <button onclick="sendDemo(true)">Send demo request (force OpenAI failure &rarr; fallback)</button>
  <span id="demoResult"></span>
</div>

<section class="grid" id="cards"></section>

<section class="panels">
  <div class="card">
    <div class="label">Estimated cost by team (USD)</div>
    <canvas id="teamChart" width="640" height="440"></canvas>
  </div>
  <div class="card">
    <div class="label">Per-team usage</div>
    <table><thead><tr><th>Team</th><th>Requests</th><th>Tokens</th><th>Cost est.</th></tr></thead>
    <tbody id="teamRows"></tbody></table>
  </div>
  <div class="card">
    <div class="label">Providers &amp; circuit breakers</div>
    <table><thead><tr><th>Provider</th><th>Mode</th><th>Requests</th><th>Circuit</th></tr></thead>
    <tbody id="providerRows"></tbody></table>
  </div>
</section>

<script>
// Clearly-labelled sample data, shown only until real requests exist.
const SAMPLE = {
  total_requests: 128, successful_requests: 124, failed_requests: 4,
  fallback_count: 9, latency_ms: { avg: 512.4, p95: 940.0 },
  total_tokens: 184320, total_cost_usd_estimate: 0.4123,
  per_team: {
    engineering: { requests: 64, total_tokens: 98304, cost_usd_estimate: 0.2310 },
    product:     { requests: 41, total_tokens: 53248, cost_usd_estimate: 0.1284 },
    support:     { requests: 19, total_tokens: 32768, cost_usd_estimate: 0.0529 }
  },
  per_provider: {
    openai:    { requests: 88, cost_usd_estimate: 0.3012 },
    anthropic: { requests: 27, cost_usd_estimate: 0.1111 },
    ollama:    { requests: 9,  cost_usd_estimate: 0.0 }
  },
  providers: {
    openai:    { mode: "mock", circuit_breaker: "closed", consecutive_failures: 0 },
    anthropic: { mode: "mock", circuit_breaker: "closed", consecutive_failures: 0 },
    ollama:    { mode: "mock", circuit_breaker: "closed", consecutive_failures: 0 }
  }
};

function card(label, value) {
  return `<div class="card"><div class="label">${label}</div>
          <div class="value">${value}</div></div>`;
}

function drawBars(canvasId, entries) {
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const max = Math.max(...entries.map(e => e[1]), 0.000001);
  const colors = ["#38bdf8", "#a78bfa", "#34d399", "#fbbf24"];
  const barW = canvas.width / (entries.length * 2);
  entries.forEach(([name, value], i) => {
    const h = (value / max) * (canvas.height - 70);
    const x = barW * (i * 2 + 0.5), y = canvas.height - 40 - h;
    ctx.fillStyle = colors[i % colors.length];
    ctx.fillRect(x, y, barW, h);
    ctx.fillStyle = "#e2e8f0"; ctx.font = "20px system-ui"; ctx.textAlign = "center";
    ctx.fillText("$" + value.toFixed(4), x + barW / 2, y - 8);
    ctx.fillStyle = "#94a3b8";
    ctx.fillText(name, x + barW / 2, canvas.height - 12);
  });
}

function render(m) {
  document.getElementById("cards").innerHTML = [
    card("Total requests", m.total_requests),
    card("Successful", m.successful_requests),
    card("Fallbacks", m.fallback_count),
    card("Latency avg / p95", m.latency_ms.avg + " / " + m.latency_ms.p95 + " ms"),
    card("Total tokens", m.total_tokens.toLocaleString()),
    card("Cost estimate", "$" + m.total_cost_usd_estimate.toFixed(4))
  ].join("");

  document.getElementById("teamRows").innerHTML =
    Object.entries(m.per_team).map(([team, u]) =>
      `<tr><td>${team}</td><td>${u.requests}</td>
       <td>${u.total_tokens.toLocaleString()}</td>
       <td>$${u.cost_usd_estimate.toFixed(4)}</td></tr>`).join("")
    || "<tr><td colspan='4'>No usage yet</td></tr>";

  document.getElementById("providerRows").innerHTML =
    Object.entries(m.providers).map(([name, p]) =>
      `<tr><td>${name}</td><td>${p.mode}</td>
       <td>${(m.per_provider[name] || {}).requests || 0}</td>
       <td>${p.circuit_breaker}</td></tr>`).join("");

  drawBars("teamChart",
    Object.entries(m.per_team).map(([t, u]) => [t, u.cost_usd_estimate]));
}

async function load() {
  try {
    const resp = await fetch("/metrics");
    const metrics = await resp.json();
    if (metrics.total_requests === 0) {
      document.getElementById("sampleBanner").style.display = "block";
      render(SAMPLE);
    } else {
      document.getElementById("sampleBanner").style.display = "none";
      render(metrics);
    }
  } catch (e) {
    document.getElementById("sampleBanner").style.display = "block";
    render(SAMPLE);
  }
}

async function sendDemo(forceFail) {
  const headers = { "Content-Type": "application/json" };
  if (forceFail) headers["X-Demo-Fail"] = "openai";
  const resp = await fetch("/v1/chat", {
    method: "POST", headers,
    body: JSON.stringify({
      team: "engineering", provider: "openai",
      messages: [{ role: "user", content: "Explain token buckets in one line." }]
    })
  });
  const data = await resp.json();
  document.getElementById("demoResult").textContent = resp.ok
    ? `Served by ${data.provider_used} (${data.model}), fallback=${data.fallback_used}, ` +
      `${data.usage.total_tokens} tokens, $${data.usage.cost_usd_estimate} est.`
    : "Error: " + JSON.stringify(data);
  load();
}

load();
</script>
</body>
</html>
"""
