//+------------------------------------------------------------------+
//|                                       Aura_FX_Executioner.mq5    |
//|                                 Copyright 2026, Aura FX AI       |
//|                         Hybrid AI-Quant Algorithmic Trading      |
//+------------------------------------------------------------------+
#property copyright "Copyright 2026, Aura FX AI"
#property link      "https://github.com"
#property version   "2.00"
#property strict

#include <Trade\Trade.mqh>

CTrade trade;

//--- Input Parameters
input group "=== Server Configuration ==="
input string   InpServerURL       = "http://127.0.0.1:8000/predict"; // Server Predict URL
input int      InpMagicNumber     = 777777;                           // Magic Number
input int      InpBarsToFetch     = 300;                              // Historical Bars for Context

input group "=== Risk Management ==="
input bool     InpUseDynamicRisk  = true;                             // Use Dynamic Equity Risk %
input double   InpRiskPercent     = 1.0;                              // Risk % of Equity per Trade
input double   InpFixedLotSize    = 0.01;                             // Fallback / Fixed Lot Size
input double   InpMaxSpreadPips   = 3.5;                              // Max Allowed Spread (Pips)

input group "=== Trade Controls ==="
input bool     InpAllowTrailing   = true;                             // Enable Server Trailing & BE
input int      InpSlippagePoints  = 20;                               // Max Slippage in Points

//--- Internal State
static datetime lastPollTime = 0;
static datetime lastBarLogged = 0;

//+------------------------------------------------------------------+
//| Auto-detect broker supported order filling mode                  |
//+------------------------------------------------------------------+
ENUM_ORDER_TYPE_FILLING GetBestFillingMode()
{
   uint filling = (uint)SymbolInfoInteger(_Symbol, SYMBOL_FILLING_MODE);
   if((filling & SYMBOL_FILLING_FOK) != 0) return ORDER_FILLING_FOK;
   if((filling & SYMBOL_FILLING_IOC) != 0) return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
}

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(InpSlippagePoints);
   trade.SetTypeFilling(GetBestFillingMode());

   Print("=== Aura FX AI Executioner v2.0 Initialized ===");
   Print("Connected to Server: ", InpServerURL);
   Print("Symbol: ", _Symbol, " | Digits: ", _Digits, " | Point: ", _Point);
   Print("Dynamic Risk: ", (InpUseDynamicRisk ? DoubleToString(InpRiskPercent, 1) + "% Equity" : "Fixed Lot " + DoubleToString(InpFixedLotSize, 2)));

   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   Print("Aura FX AI Executioner Deinitialized. Reason code: ", reason);
}

//+------------------------------------------------------------------+
//| Get Open Position Details for Current Symbol and Magic           |
//+------------------------------------------------------------------+
int GetOpenPositions(ulong &ticketOut, double &entryPriceOut, double &currentSLOut, double &currentTPOut)
{
   int count = 0;
   ticketOut = 0;
   entryPriceOut = 0.0;
   currentSLOut = 0.0;
   currentTPOut = 0.0;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber && PositionGetString(POSITION_SYMBOL) == _Symbol)
      {
         long type = PositionGetInteger(POSITION_TYPE);
         ticketOut = ticket;
         entryPriceOut = PositionGetDouble(POSITION_PRICE_OPEN);
         currentSLOut = PositionGetDouble(POSITION_SL);
         currentTPOut = PositionGetDouble(POSITION_TP);

         if(type == POSITION_TYPE_BUY) count += 1;
         if(type == POSITION_TYPE_SELL) count -= 1;
      }
   }
   return count;
}

//+------------------------------------------------------------------+
//| Get Floating Profit for Symbol                                   |
//+------------------------------------------------------------------+
double GetSymbolProfit()
{
   double profit = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber && PositionGetString(POSITION_SYMBOL) == _Symbol)
      {
         profit += PositionGetDouble(POSITION_PROFIT);
      }
   }
   return profit;
}

//+------------------------------------------------------------------+
//| Close all open positions for Magic Number                        |
//+------------------------------------------------------------------+
void CloseAllPositions()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber && PositionGetString(POSITION_SYMBOL) == _Symbol)
      {
         trade.PositionClose(ticket);
         Print("Closed Position #", ticket);
      }
   }
}

//+------------------------------------------------------------------+
//| Calculate Dynamic Lot Size based on Equity Risk and Stop Loss    |
//+------------------------------------------------------------------+
double CalculateLotSize(double slPrice, double lotMultiplier)
{
   if(!InpUseDynamicRisk || slPrice <= 0.0)
   {
      return InpFixedLotSize;
   }

   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double riskAmount = equity * (InpRiskPercent / 100.0);

   double currentPrice = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double slPoints = MathAbs(currentPrice - slPrice) / _Point;

   if(slPoints <= 10.0) return InpFixedLotSize;

   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_LOSS);
   double tickSize  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);

   if(tickValue <= 0 || tickSize <= 0) return InpFixedLotSize;

   double pointValuePerLot = (tickValue / tickSize) * _Point;
   double calculatedLots = riskAmount / (slPoints * pointValuePerLot);

   // Apply AI Confidence Multiplier
   calculatedLots *= lotMultiplier;

   // Broker limits normalization
   double minLot  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxLot  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double lotStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);

   calculatedLots = MathFloor(calculatedLots / lotStep) * lotStep;

   if(calculatedLots < minLot) calculatedLots = minLot;
   if(calculatedLots > maxLot) calculatedLots = maxLot;

   return NormalizeDouble(calculatedLots, 2);
}

//+------------------------------------------------------------------+
//| Helper to convert array to JSON string                           |
//+------------------------------------------------------------------+
string DoubleArrayToJson(double &arr[], int count)
{
   string json = "[";
   for(int i = 0; i < count; i++)
   {
      json += DoubleToString(arr[i], _Digits);
      if(i < count - 1) json += ",";
   }
   json += "]";
   return json;
}

string IntArrayToJson(long &arr[], int count)
{
   string json = "[";
   for(int i = 0; i < count; i++)
   {
      json += IntegerToString(arr[i]);
      if(i < count - 1) json += ",";
   }
   json += "]";
   return json;
}

//+------------------------------------------------------------------+
//| Robust JSON Value Extractors                                     |
//+------------------------------------------------------------------+
string ExtractJsonString(const string &json, const string key)
{
   string needle = "\"" + key + "\":\"";
   int pos = StringFind(json, needle);
   if(pos < 0) return "";
   int start = pos + StringLen(needle);
   int end = StringFind(json, "\"", start);
   if(end < 0) return "";
   return StringSubstr(json, start, end - start);
}

double ExtractJsonDouble(const string &json, const string key)
{
   string needle = "\"" + key + "\":";
   int pos = StringFind(json, needle);
   if(pos < 0) return 0.0;
   int start = pos + StringLen(needle);
   
   // Skip any leading whitespace or quotes
   while(start < StringLen(json) && (StringGetCharacter(json, start) == ' ' || StringGetCharacter(json, start) == '\"'))
      start++;

   int endComma = StringFind(json, ",", start);
   int endBrace = StringFind(json, "}", start);
   int endQuote = StringFind(json, "\"", start);

   int end = endComma;
   if(end < 0 || (endBrace >= 0 && endBrace < end)) end = endBrace;
   if(endQuote >= 0 && endQuote < end) end = endQuote;
   if(end < 0) end = StringLen(json);

   string valStr = StringSubstr(json, start, end - start);
   StringTrimLeft(valStr);
   StringTrimRight(valStr);
   return StringToDouble(valStr);
}

//+------------------------------------------------------------------+
//| Core Communication and Execution Function                       |
//+------------------------------------------------------------------+
void PollAI()
{
   ulong activeTicket = 0;
   double activeEntry = 0.0, activeSL = 0.0, activeTP = 0.0;
   int openCount = GetOpenPositions(activeTicket, activeEntry, activeSL, activeTP);
   double totalProfit = GetSymbolProfit();

   // Throttling: 1 second during trade, 3 seconds when flat
   int minInterval = (openCount != 0) ? 1 : 3;
   if(TimeCurrent() - lastPollTime < minInterval) return;
   lastPollTime = TimeCurrent();

   // Calculate Spread in Pips
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double pipFactor = (_Digits == 5 || _Digits == 3) ? 10.0 : 1.0;
   double spreadPips = (ask - bid) / (_Point * pipFactor);

   datetime currentM5Bar = iTime(_Symbol, PERIOD_M5, 0);

   // Fetch Historical Bars
   int barsToGet = InpBarsToFetch;
   double m5_open[], m5_high[], m5_low[], m5_close[];
   long m5_vol[];
   ArraySetAsSeries(m5_open, false); ArraySetAsSeries(m5_high, false);
   ArraySetAsSeries(m5_low, false); ArraySetAsSeries(m5_close, false); ArraySetAsSeries(m5_vol, false);

   if(CopyOpen(_Symbol, PERIOD_M5, 0, barsToGet, m5_open) < barsToGet ||
      CopyHigh(_Symbol, PERIOD_M5, 0, barsToGet, m5_high) < barsToGet ||
      CopyLow(_Symbol, PERIOD_M5, 0, barsToGet, m5_low) < barsToGet ||
      CopyClose(_Symbol, PERIOD_M5, 0, barsToGet, m5_close) < barsToGet ||
      CopyTickVolume(_Symbol, PERIOD_M5, 0, barsToGet, m5_vol) < barsToGet)
   {
      Print("Warning: Insufficient M5 bar history loaded.");
      return;
   }

   double m15_open[], m15_high[], m15_low[], m15_close[];
   long m15_vol[];
   ArraySetAsSeries(m15_open, false); ArraySetAsSeries(m15_high, false);
   ArraySetAsSeries(m15_low, false); ArraySetAsSeries(m15_close, false); ArraySetAsSeries(m15_vol, false);

   if(CopyOpen(_Symbol, PERIOD_M15, 0, barsToGet, m15_open) < barsToGet ||
      CopyHigh(_Symbol, PERIOD_M15, 0, barsToGet, m15_high) < barsToGet ||
      CopyLow(_Symbol, PERIOD_M15, 0, barsToGet, m15_low) < barsToGet ||
      CopyClose(_Symbol, PERIOD_M15, 0, barsToGet, m15_close) < barsToGet ||
      CopyTickVolume(_Symbol, PERIOD_M15, 0, barsToGet, m15_vol) < barsToGet)
   {
      Print("Warning: Insufficient M15 bar history loaded.");
      return;
   }

   // Construct JSON Payload
   string json = "{";
   json += "\"symbol\":\"" + _Symbol + "\",";
   json += "\"current_price\":" + DoubleToString(bid, _Digits) + ",";
   json += "\"current_profit\":" + DoubleToString(totalProfit, 2) + ",";
   json += "\"open_positions\":" + IntegerToString(openCount) + ",";
   json += "\"entry_price\":" + DoubleToString(activeEntry, _Digits) + ",";
   json += "\"bar_time\":" + IntegerToString((long)currentM5Bar) + ",";
   json += "\"spread_pips\":" + DoubleToString(spreadPips, 2) + ",";
   json += "\"point_size\":" + DoubleToString(_Point, _Digits) + ",";
   json += "\"digits\":" + IntegerToString(_Digits) + ",";
   json += "\"m5_opens\":" + DoubleArrayToJson(m5_open, barsToGet) + ",";
   json += "\"m5_highs\":" + DoubleArrayToJson(m5_high, barsToGet) + ",";
   json += "\"m5_lows\":" + DoubleArrayToJson(m5_low, barsToGet) + ",";
   json += "\"m5_closes\":" + DoubleArrayToJson(m5_close, barsToGet) + ",";
   json += "\"m5_volumes\":" + IntArrayToJson(m5_vol, barsToGet) + ",";
   json += "\"m15_opens\":" + DoubleArrayToJson(m15_open, barsToGet) + ",";
   json += "\"m15_highs\":" + DoubleArrayToJson(m15_high, barsToGet) + ",";
   json += "\"m15_lows\":" + DoubleArrayToJson(m15_low, barsToGet) + ",";
   json += "\"m15_closes\":" + DoubleArrayToJson(m15_close, barsToGet) + ",";
   json += "\"m15_volumes\":" + IntArrayToJson(m15_vol, barsToGet);
   json += "}";

   // Transmit WebRequest to Python FastAPI Server
   char post[], result[];
   string headers = "Content-Type: application/json\r\n";
   StringToCharArray(json, post, 0, WHOLE_ARRAY, CP_UTF8);
   ArrayResize(post, ArraySize(post) - 1);

   string resultHeaders;
   int res = WebRequest("POST", InpServerURL, headers, 3000, post, result, resultHeaders);

   if(res == 200)
   {
      string responseStr = CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8);

      string action       = ExtractJsonString(responseStr, "action");
      double slPrice      = ExtractJsonDouble(responseStr, "sl_price");
      double tpPrice      = ExtractJsonDouble(responseStr, "tp_price");
      double trailSlPrice = ExtractJsonDouble(responseStr, "trail_sl_price");
      double lotMult      = ExtractJsonDouble(responseStr, "lot_multiplier");
      string msg          = ExtractJsonString(responseStr, "message");
      string macroBias    = ExtractJsonString(responseStr, "macro_bias");
      double confidence   = ExtractJsonDouble(responseStr, "macro_confidence");

      if(lotMult <= 0.0) lotMult = 1.0;

      // Print status log on new bar or actionable signals
      if(currentM5Bar != lastBarLogged || action != "HOLD")
      {
         PrintFormat("[%s] AI Bias: %s (%.0f/10) | Action: %s | Spread: %.1f pips | %s",
                     _Symbol, macroBias, confidence, action, spreadPips, msg);
         lastBarLogged = currentM5Bar;
      }

      // Check Spread Protection Filter before taking new entries
      if((action == "BUY" || action == "SELL") && spreadPips > InpMaxSpreadPips)
      {
         PrintFormat("Trade Skipped: Spread (%.1f pips) exceeds maximum threshold (%.1f pips)", spreadPips, InpMaxSpreadPips);
         return;
      }

      // 1. Execute BUY
      if(action == "BUY" && openCount == 0)
      {
         double lots = CalculateLotSize(slPrice, lotMult);
         slPrice = NormalizeDouble(slPrice, _Digits);
         tpPrice = NormalizeDouble(tpPrice, _Digits);

         if(trade.Buy(lots, _Symbol, ask, slPrice, tpPrice, "Aura FX BUY"))
         {
            PrintFormat(">>> BUY ORDER EXECUTED: Lots: %.2f | Ask: %.5f | SL: %.5f | TP: %.5f", lots, ask, slPrice, tpPrice);
         }
         else
         {
            Print("Error executing BUY: ", trade.ResultRetcodeDescription());
         }
      }
      // 2. Execute SELL
      else if(action == "SELL" && openCount == 0)
      {
         double lots = CalculateLotSize(slPrice, lotMult);
         slPrice = NormalizeDouble(slPrice, _Digits);
         tpPrice = NormalizeDouble(tpPrice, _Digits);

         if(trade.Sell(lots, _Symbol, bid, slPrice, tpPrice, "Aura FX SELL"))
         {
            PrintFormat(">>> SELL ORDER EXECUTED: Lots: %.2f | Bid: %.5f | SL: %.5f | TP: %.5f", lots, bid, slPrice, tpPrice);
         }
         else
         {
            Print("Error executing SELL: ", trade.ResultRetcodeDescription());
         }
      }
      // 3. Modify Stops (Trailing Stop / Break-Even)
      else if(action == "MODIFY_STOPS" && openCount != 0 && InpAllowTrailing && activeTicket > 0 && trailSlPrice > 0.0)
      {
         trailSlPrice = NormalizeDouble(trailSlPrice, _Digits);
         bool shouldModify = false;

         if(openCount > 0 && trailSlPrice > activeSL && trailSlPrice < bid)
         {
            shouldModify = true;
         }
         else if(openCount < 0 && (trailSlPrice < activeSL || activeSL == 0.0) && trailSlPrice > ask)
         {
            shouldModify = true;
         }

         if(shouldModify)
         {
            if(trade.PositionModify(activeTicket, trailSlPrice, activeTP))
            {
               PrintFormat(">>> SL TRAILED / LOCKED: Ticket #%d | New SL: %.5f | Current Price: %.5f", activeTicket, trailSlPrice, bid);
            }
         }
      }
      // 4. Emergency Scram / Close All
      else if(action == "CLOSE_ALL" && openCount != 0)
      {
         Print(">>> EMERGENCY SCRAM TRIGGERED: ", msg);
         CloseAllPositions();
      }
   }
   else
   {
      PrintFormat("HTTP Error %d. Ensure Python server is running at %s and listed in MT5 WebRequest URL options.", res, InpServerURL);
   }
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   PollAI();
}
