//+------------------------------------------------------------------+
//| ICT-SMC Quant Trader - MT4 read-only telemetry bridge            |
//| No trading functions. Demo-account gate.                         |
//+------------------------------------------------------------------+
#property strict
#property version   "1.00"
#property description "Read-only MT4 demo telemetry bridge; no order operations."

int g_lastBridgeRttMs = 0;

input string ManagerUrl = "http://127.0.0.1:8765/api/mt4/heartbeat";
input string PairingToken = "";
input int HeartbeatSeconds = 5;

string JsonEscape(string s)
{
   StringReplace(s, "\\", "\\\\");
   StringReplace(s, "\"", "\\\"");
   StringReplace(s, "\r", "");
   StringReplace(s, "\n", " ");
   return s;
}

int OnInit()
{
   if(StringLen(PairingToken) < 32)
   {
      Print("PairingToken missing. Generate it in the local Broker Manager.");
      return(INIT_PARAMETERS_INCORRECT);
   }
   if(!IsDemo())
   {
      Print("SAFETY STOP: MT4 bridge only accepts demo accounts.");
      return(INIT_FAILED);
   }
   EventSetTimer(MathMax(2, HeartbeatSeconds));
   Print("MT4 read-only telemetry bridge active. No trade operations are implemented.");
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason) { EventKillTimer(); }

void OnTimer()
{
   if(!IsDemo() || !IsConnected()) return;
   uint started = GetTickCount();
   long ping = TerminalInfoInteger(TERMINAL_PING_LAST);
   string company = JsonEscape(AccountCompany());
   string server = JsonEscape(AccountServer());
   string currency = JsonEscape(AccountCurrency());
   string login = IntegerToString(AccountNumber());
   string body = "{"
      + "\"broker_company\":\"" + company + "\","
      + "\"server\":\"" + server + "\","
      + "\"login\":\"" + login + "\","
      + "\"currency\":\"" + currency + "\","
      + "\"balance\":" + DoubleToString(AccountBalance(), 2) + ","
      + "\"equity\":" + DoubleToString(AccountEquity(), 2) + ","
      + "\"free_margin\":" + DoubleToString(AccountFreeMargin(), 2) + ","
      + "\"leverage\":" + IntegerToString(AccountLeverage()) + ","
      + "\"is_demo\":true,"
      + "\"trading_allowed\":" + (IsTradeAllowed() ? "true" : "false") + ","
      + "\"terminal_ping_ms\":" + IntegerToString((int)(ping / 1000)) + ","
      + "\"bridge_rtt_ms\":" + IntegerToString(g_lastBridgeRttMs) + ","
      + "\"heartbeat_interval_ms\":" + IntegerToString(MathMax(2, HeartbeatSeconds) * 1000)
      + "}";
   char data[], result[];
   StringToCharArray(body, data, 0, WHOLE_ARRAY, CP_UTF8);
   ArrayResize(data, ArraySize(data) - 1);
   string headers = "Content-Type: application/json\r\nAuthorization: Bearer " + PairingToken + "\r\n";
   string response_headers;
   ResetLastError();
   int code = WebRequest("POST", ManagerUrl, headers, 3000, data, result, response_headers);
   int elapsed = (int)(GetTickCount() - started);
   if(code == -1)
   {
      Print("Local bridge request failed. Add http://127.0.0.1:8765 to MT4 Tools > Options > Expert Advisors > Allow WebRequest. Error=", GetLastError());
      return;
   }
   g_lastBridgeRttMs = elapsed;
   if(code != 200) Print("Local bridge rejected heartbeat. HTTP=", code);
}
