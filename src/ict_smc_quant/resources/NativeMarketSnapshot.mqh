// Read-only market snapshot handler, same demo scope and single native service.
// Copy position zero only to identify and exclude the still-forming bar.
bool MarketPeriod(string name,ENUM_TIMEFRAMES &tf,int &count)
{
   count=160;
   if(name=="D1"){tf=PERIOD_D1;count=320;}
   else if(name=="H4")tf=PERIOD_H4;
   else if(name=="H1")tf=PERIOD_H1;
   else if(name=="M30")tf=PERIOD_M30;
   else if(name=="M15")tf=PERIOD_M15;
   else if(name=="M1")tf=PERIOD_M1;
   else return false;
   return true;
}
void MarketHeartbeat(string token,bool ready)
{
   string tmp="ICTSMC_market_heartbeat.tmp",dst="ICTSMC_market_service.heartbeat";
   int f=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE)return;
   string body="ICTSMC_MARKET_V1\r\n"+token+"\r\n"+I((long)TimeGMT())+"\r\n"+(ready?"ready":"waiting_demo_scope")+"\r\n";
   uint n=FileWriteString(f,body);FileFlush(f);FileClose(f);
   if(n>0)FileMove(tmp,FILE_COMMON,dst,FILE_COMMON|FILE_REWRITE);
}
void ProcessMarketSnapshot(string nonce,string expected_login,string expected_server)
{
   if(!IsNonce(nonce))return;
   string base="ICTSMC_native_market_"+nonce,req=base+".req",tmp=base+".tmp",reply=base+".reply";
   if(FileIsExist(reply,FILE_COMMON)||FileIsExist(tmp,FILE_COMMON)||FileIsExist(base+".consumed",FILE_COMMON))return;
   int h=FileOpen(req,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE)return;
   string version=FileReadString(h),requested=FileReadString(h),server=FileReadString(h),login=FileReadString(h);
   string symbol=FileReadString(h),name=FileReadString(h),issued=FileReadString(h);FileClose(h);
   long start=(long)TimeGMT(),issue=StringToInteger(issued);
   ENUM_TIMEFRAMES tf=PERIOD_M1;int wanted=0;
   if(version!="ICTSMC_MARKET_V1"||requested!=nonce||login!=expected_login||server!=expected_server||
      issue<=0||start<issue-5||start-issue>900||!Scope(login,server)||!MarketPeriod(name,tf,wanted))return;
   // Stage exactly one read-only attempt. A timeout never triggers a retry of this nonce.
   h=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE)return;
   FileWriteString(h,"ATTEMPT\r\n");FileFlush(h);FileClose(h);
   MqlRates rates[];ArraySetAsSeries(rates,false);int got=0,closed=0;long current=0;
   string rows="",series_status="unavailable";
   bool selected=SymbolSelect(symbol,true);
   if(selected){
      got=CopyRates(symbol,tf,0,wanted+1,rates);
      if(got>=2&&got<=wanted+1){
         current=(long)rates[got-1].time;
         bool good=current>0;long prior=0;
         for(int i=0;i<got-1&&good;i++){
            MqlRates r=rates[i];long at=(long)r.time;
            if(at<=prior||at>=current||!MathIsValidNumber(r.open)||!MathIsValidNumber(r.high)||!MathIsValidNumber(r.low)||
               !MathIsValidNumber(r.close)||r.low<=0||r.low>MathMin(r.open,r.close)||r.high<MathMax(r.open,r.close)||
               r.high<r.low||r.tick_volume<0||r.real_volume<0||r.spread<0){good=false;break;}
            rows+="B|"+I(at)+"|"+D(r.open)+"|"+D(r.high)+"|"+D(r.low)+"|"+D(r.close)+"|"+
               I(r.tick_volume)+"|"+I(r.spread)+"|"+I(r.real_volume)+"\r\n";
            prior=at;
         }
         if(good){closed=got-1;series_status=closed==wanted?"requested_count_observed":"partial";}
         else{rows="";current=0;series_status="invalid";}
      }
   }
   long server_now=(long)TimeTradeServer();
   if(current>server_now+2){rows="";current=0;closed=0;series_status="invalid";}
   // Capture quote after history. Clock is terminal-calculated, not an attestation.
   MqlTick q;ZeroMemory(q);bool quote_ok=selected&&SymbolInfoTick(symbol,q)&&q.time_msc>0&&
      MathIsValidNumber(q.bid)&&MathIsValidNumber(q.ask)&&q.bid>0&&q.ask>=q.bid;
   string qs=quote_ok?(Fresh(q,server_now)?"server_clock_fresh":"stale"):"unavailable";
   double point=selected?SymbolInfoDouble(symbol,SYMBOL_POINT):0;
   double grid=selected?SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE):0;
   long digits=selected?SymbolInfoInteger(symbol,SYMBOL_DIGITS):0;
   long stops=selected?SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL):0;
   long freeze=selected?SymbolInfoInteger(symbol,SYMBOL_TRADE_FREEZE_LEVEL):0;
   long observed=(long)TimeGMT();
   if(!Scope(login,server)||IsStopped())return;
   h=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE)return;
   string body="ICTSMC_MARKET_V1\r\n"+nonce+"\r\n"+server+"\r\n"+login+"\r\n"+symbol+"\r\n"+name+"\r\n"+
      I(start)+"\r\n"+I(observed)+"\r\n"+I(server_now)+"\r\ndemo\r\n"+
      "Q|"+qs+"|"+I(quote_ok?q.time_msc:0)+"|"+D(quote_ok?q.bid:0)+"|"+D(quote_ok?q.ask:0)+"|"+
      D(point)+"|"+D(grid)+"|"+I(digits)+"|"+I(stops)+"|"+I(freeze)+"\r\n"+
      "S|"+series_status+"|"+I(wanted)+"|"+I(closed)+"|"+I(current)+"\r\n"+rows+"END\r\n";
   uint n=FileWriteString(h,body);FileFlush(h);FileClose(h);
   if(n>0&&FileMove(tmp,FILE_COMMON,reply,FILE_COMMON))Print("ICTSMC market: ",symbol," ",name," ",series_status,"; read-only.");
}
