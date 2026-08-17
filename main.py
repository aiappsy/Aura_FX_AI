import os
import time
import json
import asyncio
import logging
from collections import deque
from typing import List, Dict, Optional
from dataclasses import dataclass, field, asdict
from dotenv import load_dotenv

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from pydantic import BaseModel
import uvicorn

# Load Environment Variables
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("AuraFX_Brain")

# Gemini Setup
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.7-flash")
AI_REGIME_REFRESH_SECONDS = int(os.getenv("AI_REGIME_REFRESH_MINUTES", "15")) * 60

gemini_client = None
if GEMINI_API_KEY:
    try:
        from google import genai
        gemini_client = genai.Client(api_key=GEMINI_API_KEY)
        logger.info(f"Gemini Client initialized successfully with model: {GEMINI_MODEL}")
    except Exception as e:
        logger.warning(f"Failed to initialize Google GenAI client: {e}. Running in Pure-Quant mode.")
else:
    logger.warning("No GEMINI_API_KEY found in .env. Running in Pure-Quant fallback mode.")

app = FastAPI(
    title="Aura FX AI Studio & Brain",
    version="2.1.0"
)

# ---------------------------------------------------------
# Dynamic Global Configuration
# ---------------------------------------------------------
@dataclass
class GlobalConfig:
    gemini_model: str = GEMINI_MODEL
    ai_refresh_minutes: int = int(os.getenv("AI_REGIME_REFRESH_MINUTES", "15"))
    risk_percent: float = 1.0
    sl_atr_multiplier: float = 1.5
    tp_atr_multiplier: float = 3.0
    be_profit_atr: float = 1.0
    enable_trailing_stop: bool = True
    max_spread_pips: float = 3.5

config = GlobalConfig()

# In-memory log feed
log_history = deque(maxlen=150)

def push_log(level: str, symbol: str, message: str):
    entry = {
        "timestamp": time.strftime("%H:%M:%S"),
        "level": level,
        "symbol": symbol,
        "message": message
    }
    log_history.appendleft(entry)
    logger.info(f"[{symbol}] {message}")

# ---------------------------------------------------------
# State Management
# ---------------------------------------------------------
@dataclass
class SymbolState:
    symbol: str
    current_price: float = 0.0
    current_profit: float = 0.0
    open_positions: int = 0
    entry_price: float = 0.0
    spread_pips: float = 0.0
    macro_bias: str = "NEUTRAL"          # BULLISH | BEARISH | NEUTRAL | AVOID_TRADING
    macro_confidence: int = 5            # 1 to 10
    macro_risk_mode: str = "NORMAL"      # NORMAL | HIGH_VOLATILITY | AVOID_TRADING
    macro_reason: str = "Awaiting initial AI regime..."
    last_gemini_update: float = 0.0
    is_updating_gemini: bool = False
    last_signal_bar_time: int = 0
    last_signal_action: str = "HOLD"
    last_signal_reason: str = "Scanning"
    last_signal_time: float = 0.0
    peak_profit: float = 0.0
    break_even_activated: bool = False
    rsi: float = 50.0
    macd: float = 0.0
    macd_hist: float = 0.0
    ema_50: float = 0.0
    ema_200: float = 0.0
    atr: float = 0.0
    z_score: float = 0.0

symbol_registry: Dict[str, SymbolState] = {}

def get_symbol_state(symbol: str) -> SymbolState:
    if symbol not in symbol_registry:
        symbol_registry[symbol] = SymbolState(symbol=symbol)
    return symbol_registry[symbol]

# ---------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------
class MarketData(BaseModel):
    symbol: str
    current_price: float
    current_profit: float
    open_positions: int         # > 0 for BUY, < 0 for SELL, 0 for FLAT
    entry_price: float = 0.0
    bar_time: int
    spread_pips: float = 0.0
    point_size: float = 0.0001
    digits: int = 5
    m5_opens: List[float]
    m5_highs: List[float]
    m5_lows: List[float]
    m5_closes: List[float]
    m5_volumes: List[int]
    m15_opens: List[float]
    m15_highs: List[float]
    m15_lows: List[float]
    m15_closes: List[float]
    m15_volumes: List[int]

class PredictionResponse(BaseModel):
    action: str                 # BUY | SELL | HOLD | CLOSE_ALL | MODIFY_STOPS
    sl_price: float = 0.0
    tp_price: float = 0.0
    trail_sl_price: float = 0.0
    lot_multiplier: float = 1.0
    message: str = ""
    macro_bias: str = "NEUTRAL"
    macro_confidence: int = 5

class EAGenerationRequest(BaseModel):
    strategy_name: str
    strategy_type: str          # Trend Pullback, Breakout, Scalping, SMC / Fair Value Gap
    target_symbols: str         # e.g. EURUSD, GBPUSD, XAUUSD
    timeframe: str              # M5, M15, H1
    risk_percent: float = 1.0
    max_spread: float = 3.5
    custom_instructions: str = ""

class ConfigUpdateRequest(BaseModel):
    gemini_model: Optional[str] = None
    ai_refresh_minutes: Optional[int] = None
    risk_percent: Optional[float] = None
    sl_atr_multiplier: Optional[float] = None
    tp_atr_multiplier: Optional[float] = None
    enable_trailing_stop: Optional[bool] = None
    max_spread_pips: Optional[float] = None

# ---------------------------------------------------------
# Technical Indicators Engine
# ---------------------------------------------------------
def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df['ema_50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['ema_200'] = df['close'].ewm(span=200, adjust=False).mean()

    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0.0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=14).mean()
    rs = gain / (loss + 1e-10)
    df['rsi_14'] = 100.0 - (100.0 / (1.0 + rs))

    ema12 = df['close'].ewm(span=12, adjust=False).mean()
    ema26 = df['close'].ewm(span=26, adjust=False).mean()
    df['macd'] = ema12 - ema26
    df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()
    df['macd_hist'] = df['macd'] - df['macd_signal']

    high_low = df['high'] - df['low']
    high_close = np.abs(df['high'] - df['close'].shift())
    low_close = np.abs(df['low'] - df['close'].shift())
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = np.max(ranges, axis=1)
    df['atr_14'] = true_range.rolling(14).mean()

    sma_40 = df['close'].rolling(window=40).mean()
    std_40 = df['close'].rolling(window=40).std()
    df['z_score'] = (df['close'] - sma_40) / (std_40 + 1e-10)

    return df

# ---------------------------------------------------------
# Asynchronous Tier 1: Gemini Macro Regime Analyzer
# ---------------------------------------------------------
async def update_symbol_regime_async(symbol: str, current_price: float, closed_m15: pd.Series, closed_m5: pd.Series):
    state = get_symbol_state(symbol)
    if state.is_updating_gemini or gemini_client is None:
        return

    state.is_updating_gemini = True
    try:
        prompt = f"""
You are a senior institutional Forex and Multi-Asset quantitative strategist.
Analyze the following multi-timeframe technical structure for symbol: {symbol} at price: {current_price:.5f}.

# M15 Higher Timeframe Context:
- Price: {closed_m15['close']:.5f}
- 50 EMA: {closed_m15['ema_50']:.5f}
- 200 EMA (Macro Trend Line): {closed_m15['ema_200']:.5f}
- RSI 14: {closed_m15['rsi_14']:.2f}
- MACD vs Signal: {closed_m15['macd']:.5f} vs {closed_m15['macd_signal']:.5f} (Hist: {closed_m15['macd_hist']:.5f})
- ATR 14: {closed_m15['atr_14']:.5f}

# M5 Short Timeframe Context:
- 50 EMA: {closed_m5['ema_50']:.5f}
- 200 EMA: {closed_m5['ema_200']:.5f}
- RSI 14: {closed_m5['rsi_14']:.2f}
- Z-Score: {closed_m5['z_score']:.2f}

# Instructions:
1. Determine the dominant Macro Bias:
   - "BULLISH": Strong uptrend above EMA 200, momentum expanding.
   - "BEARISH": Strong downtrend below EMA 200, momentum falling.
   - "NEUTRAL": Range-bound, choppy, or conflicting indicators.
   - "AVOID_TRADING": High risk of whipsaws or extreme exhaustion.
2. Confidence score from 1 (lowest) to 10 (highest).
3. Risk mode: "NORMAL", "HIGH_VOLATILITY", or "AVOID_TRADING".
4. Concise 1-sentence analytical reason.

Return ONLY valid JSON matching this structure:
{{
  "bias": "BULLISH" | "BEARISH" | "NEUTRAL" | "AVOID_TRADING",
  "confidence": 8,
  "risk_mode": "NORMAL" | "HIGH_VOLATILITY" | "AVOID_TRADING",
  "reason": "One clear sentence explaining the rationale."
}}
"""
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: gemini_client.models.generate_content(
                model=config.gemini_model,
                contents=prompt
            )
        )

        clean_text = response.text.replace('```json', '').replace('```', '').strip()
        data = json.loads(clean_text)

        state.macro_bias = data.get("bias", "NEUTRAL").upper()
        state.macro_confidence = int(data.get("confidence", 5))
        state.macro_risk_mode = data.get("risk_mode", "NORMAL").upper()
        state.macro_reason = data.get("reason", "AI regime updated.")
        state.last_gemini_update = time.time()
        push_log("INFO", symbol, f"AI Regime: {state.macro_bias} ({state.macro_confidence}/10) - {state.macro_reason}")

    except Exception as e:
        logger.error(f"[{symbol}] Error updating Gemini macro regime: {e}")
        if closed_m15['close'] > closed_m15['ema_200']:
            state.macro_bias = "BULLISH"
        elif closed_m15['close'] < closed_m15['ema_200']:
            state.macro_bias = "BEARISH"
        else:
            state.macro_bias = "NEUTRAL"
        state.macro_confidence = 6
        state.macro_reason = "Fallback quant macro trend."
    finally:
        state.is_updating_gemini = False

# ---------------------------------------------------------
# Predict Endpoint (MT5 Tick Integration)
# ---------------------------------------------------------
@app.post("/predict", response_model=PredictionResponse)
async def predict(data: MarketData):
    state = get_symbol_state(data.symbol)
    now = time.time()

    # Update live state metrics
    state.current_price = data.current_price
    state.current_profit = data.current_profit
    state.open_positions = data.open_positions
    state.entry_price = data.entry_price
    state.spread_pips = data.spread_pips

    df_m5 = pd.DataFrame({
        'open': data.m5_opens, 'high': data.m5_highs, 'low': data.m5_lows,
        'close': data.m5_closes, 'volume': data.m5_volumes
    })
    df_m15 = pd.DataFrame({
        'open': data.m15_opens, 'high': data.m15_highs, 'low': data.m15_lows,
        'close': data.m15_closes, 'volume': data.m15_volumes
    })

    df_m5 = calculate_indicators(df_m5)
    df_m15 = calculate_indicators(df_m15)

    latest_m5 = df_m5.iloc[-1]
    closed_m5 = df_m5.iloc[-2]
    closed_m15 = df_m15.iloc[-2]

    # Save calculated indicator values to state
    state.rsi = float(closed_m5['rsi_14']) if not pd.isna(closed_m5['rsi_14']) else 50.0
    state.macd = float(closed_m5['macd']) if not pd.isna(closed_m5['macd']) else 0.0
    state.macd_hist = float(closed_m5['macd_hist']) if not pd.isna(closed_m5['macd_hist']) else 0.0
    state.ema_50 = float(closed_m5['ema_50']) if not pd.isna(closed_m5['ema_50']) else 0.0
    state.ema_200 = float(closed_m5['ema_200']) if not pd.isna(closed_m5['ema_200']) else 0.0
    state.atr = float(closed_m5['atr_14']) if not pd.isna(closed_m5['atr_14']) else (data.current_price * 0.002)
    state.z_score = float(closed_m5['z_score']) if not pd.isna(closed_m5['z_score']) else 0.0

    # Trigger Async AI Regime Update if interval elapsed
    refresh_seconds = config.ai_refresh_minutes * 60
    if (now - state.last_gemini_update > refresh_seconds) and not state.is_updating_gemini:
        asyncio.create_task(update_symbol_regime_async(data.symbol, data.current_price, closed_m15, closed_m5))

    atr = state.atr
    sl_distance = atr * config.sl_atr_multiplier
    tp_distance = atr * config.tp_atr_multiplier

    # 1. In Active Position
    if data.open_positions != 0:
        is_buy = data.open_positions > 0
        state.last_signal_action = "HOLD"

        if data.current_profit > state.peak_profit:
            state.peak_profit = data.current_profit

        # Emergency Scram
        if is_buy and state.rsi < 35.0 and state.macd_hist < -0.0002 and closed_m5['close'] < state.ema_50:
            state.break_even_activated = False
            state.peak_profit = 0.0
            push_log("WARNING", data.symbol, f"SCRAM: Bearish breakdown against BUY (RSI {state.rsi:.1f})")
            return PredictionResponse(
                action="CLOSE_ALL",
                message=f"Quant Scram: Bearish breakdown (RSI {state.rsi:.1f})",
                macro_bias=state.macro_bias,
                macro_confidence=state.macro_confidence
            )
        elif (not is_buy) and state.rsi > 65.0 and state.macd_hist > 0.0002 and closed_m5['close'] > state.ema_50:
            state.break_even_activated = False
            state.peak_profit = 0.0
            push_log("WARNING", data.symbol, f"SCRAM: Bullish breakout against SELL (RSI {state.rsi:.1f})")
            return PredictionResponse(
                action="CLOSE_ALL",
                message=f"Quant Scram: Bullish breakout against SELL (RSI {state.rsi:.1f})",
                macro_bias=state.macro_bias,
                macro_confidence=state.macro_confidence
            )

        # Break-Even & Trailing Stop
        if config.enable_trailing_stop and data.entry_price > 0:
            price_profit = (data.current_price - data.entry_price) if is_buy else (data.entry_price - data.current_price)

            if price_profit >= (atr * config.be_profit_atr) and not state.break_even_activated:
                state.break_even_activated = True
                be_sl = data.entry_price + (atr * 0.2) if is_buy else data.entry_price - (atr * 0.2)
                push_log("INFO", data.symbol, f"Break-Even locked at {be_sl:.5f}")
                return PredictionResponse(
                    action="MODIFY_STOPS",
                    trail_sl_price=be_sl,
                    message=f"Break-Even Locked (+{price_profit/atr:.1f} ATR)",
                    macro_bias=state.macro_bias,
                    macro_confidence=state.macro_confidence
                )

            if price_profit >= (atr * 1.5):
                trail_sl = data.current_price - (atr * 1.5) if is_buy else data.current_price + (atr * 1.5)
                return PredictionResponse(
                    action="MODIFY_STOPS",
                    trail_sl_price=trail_sl,
                    message=f"Trailing Stop (+{price_profit/atr:.1f} ATR): {trail_sl:.5f}",
                    macro_bias=state.macro_bias,
                    macro_confidence=state.macro_confidence
                )

        return PredictionResponse(
            action="HOLD",
            message="Trade Active. Monitoring stops.",
            macro_bias=state.macro_bias,
            macro_confidence=state.macro_confidence
        )

    # 2. Looking for Entries (Flat)
    state.break_even_activated = False
    state.peak_profit = 0.0

    if data.bar_time == state.last_signal_bar_time:
        return PredictionResponse(
            action="HOLD",
            message=f"Waiting for next candle. Bias: {state.macro_bias}",
            macro_bias=state.macro_bias,
            macro_confidence=state.macro_confidence
        )

    if state.macro_risk_mode == "AVOID_TRADING" or state.macro_bias == "AVOID_TRADING" or state.macro_confidence < 4:
        return PredictionResponse(
            action="HOLD",
            message=f"Macro Filter: {state.macro_reason}",
            macro_bias=state.macro_bias,
            macro_confidence=state.macro_confidence
        )

    action = "HOLD"
    reason = ""

    is_m15_bullish = (closed_m15['close'] > closed_m15['ema_200']) and (closed_m15['ema_50'] > closed_m15['ema_200'])
    is_m5_pullback_oversold = (closed_m5['rsi_14'] <= 45.0) or (closed_m5['low'] <= closed_m5['ema_50'])
    is_m5_momentum_turning_up = (latest_m5['close'] > latest_m5['open']) and (closed_m5['macd_hist'] > df_m5.iloc[-3]['macd_hist'])

    is_m15_bearish = (closed_m15['close'] < closed_m15['ema_200']) and (closed_m15['ema_50'] < closed_m15['ema_200'])
    is_m5_pullback_overbought = (closed_m5['rsi_14'] >= 55.0) or (closed_m5['high'] >= closed_m5['ema_50'])
    is_m5_momentum_turning_down = (latest_m5['close'] < latest_m5['open']) and (closed_m5['macd_hist'] < df_m5.iloc[-3]['macd_hist'])

    if (state.macro_bias in ["BULLISH", "NEUTRAL"]) and is_m15_bullish and is_m5_pullback_oversold and is_m5_momentum_turning_up:
        action = "BUY"
        reason = f"Bullish Pullback (M15 > 200 EMA, RSI {state.rsi:.1f}, MACD Up)"
    elif (state.macro_bias in ["BEARISH", "NEUTRAL"]) and is_m15_bearish and is_m5_pullback_overbought and is_m5_momentum_turning_down:
        action = "SELL"
        reason = f"Bearish Pullback (M15 < 200 EMA, RSI {state.rsi:.1f}, MACD Down)"

    if action != "HOLD":
        state.last_signal_bar_time = data.bar_time
        state.last_signal_action = action
        state.last_signal_reason = reason
        state.last_signal_time = now

        sl = (data.current_price - sl_distance) if action == "BUY" else (data.current_price + sl_distance)
        tp = (data.current_price + tp_distance) if action == "BUY" else (data.current_price - tp_distance)
        lot_multiplier = round(0.5 + (state.macro_confidence / 10.0) * 0.7, 2)

        push_log("SUCCESS", data.symbol, f"SIGNAL {action}: {reason} | SL: {sl:.5f} | TP: {tp:.5f}")

        return PredictionResponse(
            action=action,
            sl_price=sl,
            tp_price=tp,
            lot_multiplier=lot_multiplier,
            message=f"{action} Triggered: {reason}",
            macro_bias=state.macro_bias,
            macro_confidence=state.macro_confidence
        )

    return PredictionResponse(
        action="HOLD",
        message=f"Scanning... Bias: {state.macro_bias} ({state.macro_confidence}/10)",
        macro_bias=state.macro_bias,
        macro_confidence=state.macro_confidence
    )

# ---------------------------------------------------------
# Dashboard & Management APIs
# ---------------------------------------------------------
@app.get("/api/dashboard")
async def get_dashboard():
    symbols_data = []
    total_profit = 0.0
    active_positions_count = 0

    for sym, s in symbol_registry.items():
        total_profit += s.current_profit
        if s.open_positions != 0:
            active_positions_count += 1

        symbols_data.append({
            "symbol": sym,
            "current_price": s.current_price,
            "current_profit": s.current_profit,
            "open_positions": s.open_positions,
            "entry_price": s.entry_price,
            "spread_pips": s.spread_pips,
            "macro_bias": s.macro_bias,
            "macro_confidence": s.macro_confidence,
            "macro_risk_mode": s.macro_risk_mode,
            "macro_reason": s.macro_reason,
            "last_signal_action": s.last_signal_action,
            "last_signal_reason": s.last_signal_reason,
            "last_signal_time": s.last_signal_time,
            "rsi": round(s.rsi, 1),
            "macd_hist": round(s.macd_hist, 5),
            "ema_50": round(s.ema_50, 5),
            "ema_200": round(s.ema_200, 5),
            "atr": round(s.atr, 5),
            "z_score": round(s.z_score, 2),
            "last_gemini_update": s.last_gemini_update
        })

    return {
        "status": "online",
        "gemini_active": gemini_client is not None,
        "gemini_model": config.gemini_model,
        "active_symbols_count": len(symbol_registry),
        "open_trades_count": active_positions_count,
        "total_floating_profit": round(total_profit, 2),
        "symbols": symbols_data,
        "recent_logs": list(log_history)[:30],
        "config": asdict(config),
        "server_time": time.strftime("%Y-%m-%d %H:%M:%S")
    }

@app.get("/api/config")
async def get_config():
    return asdict(config)

@app.post("/api/config")
async def update_config(req: ConfigUpdateRequest):
    if req.gemini_model is not None: config.gemini_model = req.gemini_model
    if req.ai_refresh_minutes is not None: config.ai_refresh_minutes = req.ai_refresh_minutes
    if req.risk_percent is not None: config.risk_percent = req.risk_percent
    if req.sl_atr_multiplier is not None: config.sl_atr_multiplier = req.sl_atr_multiplier
    if req.tp_atr_multiplier is not None: config.tp_atr_multiplier = req.tp_atr_multiplier
    if req.enable_trailing_stop is not None: config.enable_trailing_stop = req.enable_trailing_stop
    if req.max_spread_pips is not None: config.max_spread_pips = req.max_spread_pips

    push_log("INFO", "CONFIG", f"Updated configuration: Risk={config.risk_percent}%, Model={config.gemini_model}")
    return {"status": "success", "config": asdict(config)}

@app.get("/api/logs")
async def get_logs():
    return list(log_history)

# ---------------------------------------------------------
# AI MQL5 Expert Advisor Generator Studio
# ---------------------------------------------------------
@app.post("/api/generate-ea")
async def generate_ea(req: EAGenerationRequest):
    if gemini_client is None:
        raise HTTPException(status_code=500, detail="Gemini Client is not active. Check GEMINI_API_KEY in .env.")

    prompt = f"""
You are an expert MQL5 algorithmic developer. Generate a complete, 100% production-ready MetaTrader 5 Expert Advisor (.mq5) file based on the following specifications:

# Strategy Name: {req.strategy_name}
# Strategy Type: {req.strategy_type}
# Target Symbols: {req.target_symbols}
# Primary Timeframe: {req.timeframe}
# Risk Management: {req.risk_percent}% Equity Risk per Trade
# Max Spread Filter: {req.max_spread} Pips
# Custom User Instructions:
{req.custom_instructions if req.custom_instructions else "Follow institutional trend-following and pullback entry standards with high risk:reward."}

# Architecture Requirements:
1. Complete, compilable MQL5 code (no missing functions, no placeholders).
2. Uses CTrade with automatic broker filling mode detection (FOK, IOC, Return).
3. Dynamic lot sizing based on AccountInfoDouble(ACCOUNT_EQUITY) * (InpRiskPercent/100.0) / (SL_Points * TickValue).
4. WebRequest client that serializes 300 bars of M5/M15 OHLCV into JSON and connects to the Aura FX AI Brain (http://127.0.0.1:8000/predict).
5. Robust JSON string parser functions for extracting action, sl_price, tp_price, trail_sl_price, lot_multiplier, message.
6. Handles BUY, SELL, MODIFY_STOPS (Trailing & Break-Even), and CLOSE_ALL (Emergency Scram).
7. Spread protection filter: rejects trades when current spread in pips > InpMaxSpreadPips.
8. Proper header properties: copyright, link, version 2.00, strict.

Output ONLY valid MQL5 source code. Do NOT enclose in backticks or markdown, or return plain text with code.
"""
    try:
        push_log("INFO", "EA_STUDIO", f"Generating MQL5 EA '{req.strategy_name}' using {config.gemini_model}...")
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: gemini_client.models.generate_content(
                model=config.gemini_model,
                contents=prompt
            )
        )

        code = response.text.replace('```mql5', '').replace('```cpp', '').replace('```', '').strip()
        push_log("SUCCESS", "EA_STUDIO", f"Generated MQL5 EA '{req.strategy_name}' successfully ({len(code)} bytes).")

        return {
            "strategy_name": req.strategy_name,
            "filename": f"{req.strategy_name.replace(' ', '_')}.mq5",
            "model_used": config.gemini_model,
            "code": code
        }
    except Exception as e:
        logger.error(f"EA Generation failed: {e}")
        push_log("ERROR", "EA_STUDIO", f"EA Generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ---------------------------------------------------------
# Static Frontend Mounting
# ---------------------------------------------------------
os.makedirs("static", exist_ok=True)
os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", response_class=FileResponse)
async def serve_index():
    if os.path.exists("static/index.html"):
        return FileResponse("static/index.html")
    return HTMLResponse("<h1>Aura FX AI Studio is building...</h1>")

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "gemini_active": gemini_client is not None,
        "model": config.gemini_model,
        "tracked_symbols": list(symbol_registry.keys()),
        "time": time.time()
    }

@app.get("/symbols")
async def get_symbols():
    return {
        sym: {
            "macro_bias": s.macro_bias,
            "macro_confidence": s.macro_confidence,
            "macro_risk_mode": s.macro_risk_mode,
            "macro_reason": s.macro_reason,
            "last_gemini_update": s.last_gemini_update,
            "last_signal_action": s.last_signal_action
        }
        for sym, s in symbol_registry.items()
    }

if __name__ == "__main__":
    host = os.getenv("SERVER_HOST", "127.0.0.1")
    port = int(os.getenv("SERVER_PORT", "8000"))
    logger.info(f"Starting Aura FX AI Studio on {host}:{port}...")
    uvicorn.run("main:app", host=host, port=port, reload=True)
