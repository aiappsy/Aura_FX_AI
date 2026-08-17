import asyncio
import time
import numpy as np
from main import (
    app, calculate_indicators, symbol_registry, predict, health, get_symbols, 
    get_dashboard, get_config, update_config, generate_ea, MarketData, EAGenerationRequest, ConfigUpdateRequest
)

def generate_mock_bars(count=300, base_price=1.1000, trend=0.0001, volatility=0.0005):
    closes, opens, highs, lows, volumes = [], [], [], [], []
    price = base_price
    for i in range(count):
        price += trend + np.random.normal(0, volatility)
        open_p = price - np.random.uniform(-0.0002, 0.0002)
        high_p = max(price, open_p) + np.random.uniform(0.0001, 0.0005)
        low_p = min(price, open_p) - np.random.uniform(0.0001, 0.0005)
        vol = int(np.random.uniform(100, 1500))
        opens.append(round(open_p, 5))
        highs.append(round(high_p, 5))
        lows.append(round(low_p, 5))
        closes.append(round(price, 5))
        volumes.append(vol)
    return opens, highs, lows, closes, volumes

async def run_tests():
    print("=== Testing Aura FX AI Web Studio & Engine ===", flush=True)
    
    # 1. Test Health Function
    h = await health()
    print("1. Health check PASSED:", h, flush=True)

    # 2. Test Predict for EURUSD
    m5_o, m5_h, m5_l, m5_c, m5_v = generate_mock_bars(300, base_price=1.0850, trend=0.00005)
    m15_o, m15_h, m15_l, m15_c, m15_v = generate_mock_bars(300, base_price=1.0800, trend=0.0001)

    data_eur = MarketData(
        symbol="EURUSD",
        current_price=m5_c[-1],
        current_profit=0.0,
        open_positions=0,
        entry_price=0.0,
        bar_time=int(time.time()),
        spread_pips=0.8,
        point_size=0.00001,
        digits=5,
        m5_opens=m5_o, m5_highs=m5_h, m5_lows=m5_l, m5_closes=m5_c, m5_volumes=m5_v,
        m15_opens=m15_o, m15_highs=m15_h, m15_lows=m15_l, m15_closes=m15_c, m15_volumes=m15_v
    )

    t0 = time.perf_counter()
    resp_eur = await predict(data_eur)
    latency_ms = (time.perf_counter() - t0) * 1000.0
    print(f"2. EURUSD Predict PASSED in {latency_ms:.2f}ms: Action = {resp_eur.action}", flush=True)

    # 3. Test Dashboard API
    dash = await get_dashboard()
    assert dash["status"] == "online"
    assert len(dash["symbols"]) >= 1
    print("3. Dashboard API PASSED: Symbols Tracked =", [s["symbol"] for s in dash["symbols"]], flush=True)

    # 4. Test Config API
    cfg = await get_config()
    assert "risk_percent" in cfg
    up_res = await update_config(ConfigUpdateRequest(risk_percent=1.5, max_spread_pips=4.0))
    assert up_res["config"]["risk_percent"] == 1.5
    print("4. Config Update API PASSED: New Risk =", up_res["config"]["risk_percent"], flush=True)

    # 5. Test AI EA Generator with Gemini 3.7 Flash
    print("5. Testing AI EA Generator with Gemini 3.7 Flash...", flush=True)
    ea_req = EAGenerationRequest(
        strategy_name="Aura_London_Breakout",
        strategy_type="High-Volatility Breakout & Momentum Expansion",
        target_symbols="EURUSD, GBPUSD",
        timeframe="M5",
        risk_percent=1.0,
        max_spread=3.0,
        custom_instructions="Trade London session breakouts with ATR trailing stop."
    )
    t_gen0 = time.perf_counter()
    ea_res = await generate_ea(ea_req)
    gen_time = time.perf_counter() - t_gen0
    assert len(ea_res["code"]) > 200, "Generated EA code must be non-empty"
    assert "OnInit" in ea_res["code"] or "OnTick" in ea_res["code"], "Generated EA code must contain standard MQL5 handlers"
    print(f"5. AI EA Generator PASSED in {gen_time:.2f}s: Generated {ea_res['filename']} ({len(ea_res['code'])} chars)", flush=True)

    # Wait for async background jobs
    await asyncio.sleep(2)
    print("\n>>> ALL TESTS (ENGINE + DASHBOARD + EA GENERATOR) PASSED SUCCESSFULLY! <<<", flush=True)

if __name__ == "__main__":
    asyncio.run(run_tests())
