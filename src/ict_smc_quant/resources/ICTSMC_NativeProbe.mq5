#property strict
#property script_show_inputs
#property version "1.00"
#property description "Read-only, one-shot, exact demo account diagnostic. No orders."
input string Challenge="";

bool IsHexNonce(string value)
{
   if(StringLen(value)!=32) return false;
   for(int i=0;i<32;i++)
   {
      ushort c=StringGetCharacter(value,i);
      if(!((c>=48 && c<=57)||(c>=97 && c<=102))) return false;
   }
   return true;
}
bool ExactDemo(string login,string server)
{
   return TerminalInfoInteger(TERMINAL_CONNECTED)!=0
      && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))==login
      && AccountInfoString(ACCOUNT_SERVER)==server;
}
void OnStart()
{
   if(!IsHexNonce(Challenge)) { Print("ICTSMC: invalid challenge"); return; }
   string base="ICTSMC_native_"+Challenge;
   string req=base+".req", tmp=base+".tmp", reply=base+".reply";
   if(FileIsExist(reply,FILE_COMMON)||FileIsExist(tmp,FILE_COMMON))
   { Print("ICTSMC: response exists; create a new challenge."); return; }
   int h=FileOpen(req,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE) { Print("ICTSMC: request file unavailable."); return; }
   string version=FileReadString(h), nonce=FileReadString(h), server=FileReadString(h);
   string login=FileReadString(h), symbol=FileReadString(h), created=FileReadString(h);
   FileClose(h);
   long now=(long)TimeGMT(), issued=StringToInteger(created);
   if(version!="ICTSMC_NATIVE_V1"||nonce!=Challenge||issued<=0||now<issued-5||now-issued>900)
   { Print("ICTSMC: invalid or expired request."); return; }
   if(!ExactDemo(login,server))
   { Print("ICTSMC: no connected matching demo account."); return; }
   // Single market snapshot, without changing symbol selection or placing orders.
   MqlTick tick;
   bool has_tick=SymbolInfoTick(symbol,tick);
   double bid=0.0, ask=0.0;
   long quote_msc=0;
   if(has_tick) { bid=tick.bid; ask=tick.ask; quote_msc=tick.time_msc; }
   string currency=AccountInfoString(ACCOUNT_CURRENCY);
   double balance=AccountInfoDouble(ACCOUNT_BALANCE), equity=AccountInfoDouble(ACCOUNT_EQUITY);
   double free_margin=AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   int pos=PositionsTotal(), orders=OrdersTotal();
   long build=TerminalInfoInteger(TERMINAL_BUILD);
   long leverage=AccountInfoInteger(ACCOUNT_LEVERAGE);
   if(!ExactDemo(login,server))
   { Print("ICTSMC: account changed during observation."); return; }
   h=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE) { Print("ICTSMC: unable to stage response."); return; }
   string body="ICTSMC_NATIVE_V1\r\n"+Challenge+"\r\n"+server+"\r\n"+login+"\r\n"
      +symbol+"\r\n"+IntegerToString((long)TimeGMT())+"\r\n"
      +"demo\r\n"+IntegerToString(build)+"\r\n"+currency+"\r\n"
      +DoubleToString(balance,8)+"\r\n"+DoubleToString(equity,8)+"\r\n"
      +DoubleToString(free_margin,8)+"\r\n"+IntegerToString(leverage)+"\r\n"
      +IntegerToString(pos)+"\r\n"+IntegerToString(orders)+"\r\n"
      +(has_tick?"1":"0")+"\r\n"+DoubleToString(bid,12)+"\r\n"+DoubleToString(ask,12)+"\r\n"
      +IntegerToString(quote_msc)+"\r\nEND\r\n";
   uint written=FileWriteString(h,body);
   FileFlush(h); FileClose(h);
   if(written==0 || !FileMove(tmp,FILE_COMMON,reply,FILE_COMMON))
   { Print("ICTSMC: response publish failed."); return; }
   Print("ICTSMC: one-shot read-only demo observation written. No orders submitted.");
}
