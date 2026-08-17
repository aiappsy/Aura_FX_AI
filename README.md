# Aura FX AI Studio ⚡

> **Hybrid AI-Quant Algorithmic Trading Platform & EA Management Studio for MetaTrader 5**  
> Powered by **FastAPI**, **Quantitative Technical Indicators**, and **Google Gemini 3.7 Flash**.

---

## 🌟 Overview

**Aura FX AI Studio** is an institutional-grade algorithmic trading suite combining sub-10ms deterministic quantitative execution with asynchronous AI macro regime intelligence.

It includes:
1. **Interactive Web Dashboard**: Monitor live MT5 charts, technical indicators (RSI, MACD, EMA 50/200, Z-Score), AI macro bias, open positions, and streaming logs.
2. **AI MQL5 EA Generator Studio**: Generate 100% production-ready, compilable `.mq5` Expert Advisors powered by **Gemini 3.7 Flash** from natural language prompts.
3. **High-Precision Quant Engine**: Multi-timeframe trend pullback execution, ATR-based dynamic risk sizing, automatic Break-Even locking, and Chandelier Trailing Stops.
4. **Strategy & Risk Lab**: Live dynamic adjustment of risk percentages, Stop Loss / Take Profit ATR multipliers, and AI model selection.

---

## 🏛️ Architecture

```mermaid
flowchart TD
    subgraph WebApp["Web Studio (http://127.0.0.1:8000)"]
        Dash["📊 Live Trading Dashboard"]
        EAGen["⚡ AI EA Generator Studio"]
        Config["⚙️ Strategy & Risk Lab"]
        Sim["🧪 Signal Sandbox Simulator"]
    end

    subgraph Backend["FastAPI AI Brain (main.py)"]
        Server["FastAPI REST & WebSockets"]
        GeminiEngine["Gemini 3.7 Flash (Async Macro Regime)"]
        QuantEngine["300-Bar Quant Engine (EMA/RSI/MACD/ATR/Z-Score)"]
        State["Multi-Symbol Isolated Registry"]
    end

    subgraph MT5["MetaTrader 5 Terminal"]
        EA1["Aura_FX_Executioner.mq5 (EURUSD)"]
        EA2["Custom Generated EA (XAUUSD)"]
    end

    WebApp <-->|REST & UI Sync| Server
    Server <--> GeminiEngine
    Server <--> QuantEngine
    Server <--> State
    MT5 <-->|JSON WebRequest (Sub-10ms)| Server
```

---

## 🚀 Quick Start

### 1. Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/YOUR_USERNAME/Aura_FX_AI.git
   cd Aura_FX_AI
   ```

2. **Run the automated setup script:**
   * Double-click `setup.bat` (or run `python -m venv venv && pip install -r requirements.txt`).

3. **Configure your API Key:**
   * Open `.env` and add your Google Gemini API key:
     ```ini
     GEMINI_API_KEY=your_gemini_api_key_here
     GEMINI_MODEL=gemini-3.7-flash
     ```

### 2. Launching the Web Studio

* Double-click `start_server.bat` (or run `python main.py`).
* Open your browser and navigate to:
  👉 **`http://127.0.0.1:8000`**

---

## 📈 MetaTrader 5 Setup

1. **Allow WebRequests in MT5:**
   * In MetaTrader 5, go to **Tools -> Options -> Expert Advisors**.
   * Check **Allow WebRequest for listed URL**.
   * Add: `http://127.0.0.1:8000`

2. **Install & Compile the EA:**
   * Copy `Aura_FX_Executioner.mq5` (or any custom EA generated in the Web Studio) into your MT5 folder:
     `MQL5/Experts/`
   * Open **MetaEditor** (F4 in MT5), open the `.mq5` file, and click **Compile** (F7).
   * Drag and drop the compiled EA onto any chart (e.g. `EURUSD`, `GBPUSD`, `XAUUSD` on M5).
   * Enable **Algo Trading** in the MT5 top toolbar.

---

## 🛠️ Features

* **Sub-10ms Tick Latency**: Asynchronous architecture ensures LLM analysis does not block fast broker ticks.
* **Institutional Risk Sizing**: Automatically sizes lots based on exact account equity risk % and Stop Loss point distances.
* **Multi-Symbol Isolation**: Trade dozens of currency pairs and commodities simultaneously without state conflicts.
* **Spread & Rollover Protection**: Automatically pauses trade execution during wide spreads or volatile market rollover periods.
* **Natural Language EA Generation**: Turn custom trading ideas into production-grade `.mq5` files in seconds.

---

## 📄 License
MIT License. Copyright 2026 Aura FX AI.
