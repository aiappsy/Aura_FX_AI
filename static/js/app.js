let currentEACode = "";
let currentEAName = "Aura_FX_Executioner.mq5";

// Tab Switching
function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));

  event.currentTarget.classList.add('active');
  document.getElementById(tabId + 'Tab').classList.add('active');

  if (tabId === 'config') {
    fetchConfig();
  }
}

// Fetch Live Dashboard State
async function fetchDashboardState() {
  try {
    const res = await fetch('/api/dashboard');
    if (!res.ok) return;
    const data = await res.json();

    // Update Header Metrics
    document.getElementById('activeSymbolsCount').innerText = data.active_symbols_count;
    document.getElementById('openTradesCount').innerText = data.open_trades_count;
    document.getElementById('aiModelBadge').innerText = data.gemini_model.toUpperCase();
    document.getElementById('serverTime').innerText = data.server_time;

    const profitEl = document.getElementById('floatingProfit');
    profitEl.innerText = `$${data.total_floating_profit >= 0 ? '+' : ''}${data.total_floating_profit.toFixed(2)}`;
    profitEl.className = `value ${data.total_floating_profit >= 0 ? 'profit-pos' : 'profit-neg'}`;

    // Render Symbol Cards
    const container = document.getElementById('symbolsContainer');
    if (data.symbols && data.symbols.length > 0) {
      container.innerHTML = data.symbols.map(sym => {
        let badgeClass = 'badge-neutral';
        if (sym.macro_bias === 'BULLISH') badgeClass = 'badge-bullish';
        if (sym.macro_bias === 'BEARISH') badgeClass = 'badge-bearish';

        let posText = 'FLAT';
        if (sym.open_positions > 0) posText = `<span style="color:var(--bullish); font-weight:bold;">BUY (${sym.open_positions})</span>`;
        if (sym.open_positions < 0) posText = `<span style="color:var(--bearish); font-weight:bold;">SELL (${Math.abs(sym.open_positions)})</span>`;

        return `
          <div class="symbol-card">
            <div class="card-header">
              <div class="symbol-title">
                <span>${sym.symbol}</span>
                <span class="badge ${badgeClass}">${sym.macro_bias} (${sym.macro_confidence}/10)</span>
              </div>
              <div class="symbol-price">${sym.current_price.toFixed(sym.symbol.includes('JPY') ? 3 : 5)}</div>
            </div>

            <div class="card-reason">
              ${sym.macro_reason}
            </div>

            <div class="indicators-table">
              <div class="indicator-item">
                <span class="name">RSI (14)</span>
                <span class="val" style="color: ${sym.rsi > 70 ? 'var(--bearish)' : sym.rsi < 30 ? 'var(--bullish)' : 'inherit'}">${sym.rsi}</span>
              </div>
              <div class="indicator-item">
                <span class="name">MACD Hist</span>
                <span class="val" style="color: ${sym.macd_hist >= 0 ? 'var(--bullish)' : 'var(--bearish)'}">${sym.macd_hist}</span>
              </div>
              <div class="indicator-item">
                <span class="name">EMA 200</span>
                <span class="val">${sym.ema_200.toFixed(4)}</span>
              </div>
              <div class="indicator-item">
                <span class="name">Z-Score</span>
                <span class="val">${sym.z_score}</span>
              </div>
            </div>

            <div class="card-footer">
              <span>Position: ${posText}</span>
              <span>Spread: ${sym.spread_pips.toFixed(1)} pips</span>
            </div>
          </div>
        `;
      }).join('');
    }

    // Render Logs
    const logContainer = document.getElementById('logStream');
    if (data.recent_logs && data.recent_logs.length > 0) {
      logContainer.innerHTML = data.recent_logs.map(log => `
        <div class="log-entry ${log.level}">
          <span class="log-time">[${log.timestamp}]</span>
          <span class="log-symbol">[${log.symbol}]</span>
          <span>${log.message}</span>
        </div>
      `).join('');
    }

  } catch (err) {
    console.error('Error polling dashboard:', err);
  }
}

// Generate Custom MQL5 EA
async function handleGenerateEA(event) {
  event.preventDefault();
  const btn = document.getElementById('btnGenerate');
  const codeBox = document.getElementById('codeBox');

  const payload = {
    strategy_name: document.getElementById('eaName').value,
    strategy_type: document.getElementById('eaType').value,
    target_symbols: document.getElementById('eaSymbols').value,
    timeframe: document.getElementById('eaTimeframe').value,
    risk_percent: parseFloat(document.getElementById('eaRisk').value),
    max_spread: parseFloat(document.getElementById('eaSpread').value),
    custom_instructions: document.getElementById('eaCustomPrompt').value
  };

  btn.disabled = true;
  btn.innerHTML = '<span>⏳ Gemini 3.7 Flash is Generating Code...</span>';
  codeBox.innerText = `// Generating customized MQL5 Expert Advisor with ${payload.strategy_type} logic...\n// Please wait 5-10 seconds...`;

  try {
    const res = await fetch('/api/generate-ea', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Generation failed');
    }

    const data = await res.json();
    currentEACode = data.code;
    currentEAName = data.filename;
    document.getElementById('generatedFilename').innerText = data.filename;
    codeBox.innerText = data.code;
  } catch (err) {
    codeBox.innerText = `// Error generating EA:\n// ${err.message}`;
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>🚀 Generate Production MQL5 EA</span>';
  }
}

// Copy Code Helper
function copyEACode() {
  if (!currentEACode) return;
  navigator.clipboard.writeText(currentEACode).then(() => {
    alert('MQL5 Code copied to clipboard! Paste into MetaTrader 5 MetaEditor.');
  });
}

// Download .mq5 File Helper
function downloadEACode() {
  if (!currentEACode) {
    alert('Please generate an EA first.');
    return;
  }
  const blob = new Blob([currentEACode], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = currentEAName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// Config Lab
async function fetchConfig() {
  try {
    const res = await fetch('/api/config');
    if (!res.ok) return;
    const cfg = await res.json();

    document.getElementById('cfgRisk').value = cfg.risk_percent;
    document.getElementById('cfgSL').value = cfg.sl_atr_multiplier;
    document.getElementById('cfgTP').value = cfg.tp_atr_multiplier;
    document.getElementById('cfgSpread').value = cfg.max_spread_pips;
    document.getElementById('cfgModel').value = cfg.gemini_model;
    document.getElementById('cfgRefresh').value = cfg.ai_refresh_minutes;
    document.getElementById('cfgTrailing').value = cfg.enable_trailing_stop.toString();
  } catch (err) {
    console.error('Error fetching config:', err);
  }
}

async function saveConfig() {
  const payload = {
    risk_percent: parseFloat(document.getElementById('cfgRisk').value),
    sl_atr_multiplier: parseFloat(document.getElementById('cfgSL').value),
    tp_atr_multiplier: parseFloat(document.getElementById('cfgTP').value),
    max_spread_pips: parseFloat(document.getElementById('cfgSpread').value),
    gemini_model: document.getElementById('cfgModel').value,
    ai_refresh_minutes: parseInt(document.getElementById('cfgRefresh').value),
    enable_trailing_stop: document.getElementById('cfgTrailing').value === 'true'
  };

  try {
    const res = await fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      alert('Live Strategy & Risk Configuration Saved!');
      fetchDashboardState();
    }
  } catch (err) {
    alert('Error saving configuration: ' + err.message);
  }
}

// Sandbox Simulations
async function runSimulation(symbol, scenario) {
  const output = document.getElementById('sandboxOutput');
  output.innerText = `Running simulation for ${symbol} [Scenario: ${scenario}]...\n`;

  // Synthetic 300-bar generation
  const count = 300;
  let price = symbol === 'XAUUSD' ? 2650.0 : 1.0850;
  const trend = scenario === 'BULLISH_PULLBACK' ? 0.0001 : (scenario === 'BEARISH_BREAKDOWN' ? -0.0002 : 0.0);
  
  let opens = [], highs = [], lows = [], closes = [], vols = [];
  for (let i = 0; i < count; i++) {
    price += trend + (Math.random() - 0.5) * 0.0004;
    opens.push(price);
    highs.push(price + 0.0003);
    lows.push(price - 0.0003);
    closes.push(price);
    vols.push(Math.floor(Math.random() * 500) + 100);
  }

  const payload = {
    symbol: symbol,
    current_price: closes[count - 1],
    current_profit: scenario === 'ACTIVE_TRADE_TRAILING' ? 120.0 : 0.0,
    open_positions: scenario === 'ACTIVE_TRADE_TRAILING' ? 1 : 0,
    entry_price: scenario === 'ACTIVE_TRADE_TRAILING' ? (price - 0.0050) : 0.0,
    bar_time: Math.floor(Date.now() / 1000),
    spread_pips: 1.2,
    point_size: 0.00001,
    digits: 5,
    m5_opens: opens, m5_highs: highs, m5_lows: lows, m5_closes: closes, m5_volumes: vols,
    m15_opens: opens, m15_highs: highs, m15_lows: lows, m15_closes: closes, m15_volumes: vols
  };

  try {
    const t0 = performance.now();
    const res = await fetch('/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const lat = (performance.now() - t0).toFixed(2);
    const data = await res.json();

    output.innerText = `Simulation Output (${lat}ms latency):\n` + JSON.stringify(data, null, 2);
    fetchDashboardState();
  } catch (err) {
    output.innerText = `Simulation Error: ${err.message}`;
  }
}

// Initial Loop
fetchDashboardState();
setInterval(fetchDashboardState, 2500);
