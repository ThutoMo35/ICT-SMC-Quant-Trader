// Shared account scope and inventory functions are generated from the verified risk probe.
struct Observation {
   string status;
   int pos,orders,called,accepted,stable,retcode,last_error,age,mode,filling;
   double equity,existing_loss,candidate_loss,aggregate_loss,existing_notional,projected_leverage;
   double lots,bid,ask,sl,tp,margin,projected_free,projected_equity;
   double existing_stress,candidate_stress,stress_rate,dynamic_cap,max_lot,used_margin,free_margin,budget;
};
void InitObservation(Observation &e)
{
   ZeroMemory(e);e.status="blocked_unavailable";e.age=-1;e.mode=-1;e.filling=-1;e.retcode=-1;e.last_error=-1;
   e.existing_loss=-1;e.candidate_loss=-1;e.aggregate_loss=-1;e.existing_notional=-1;e.projected_leverage=-1;
   e.existing_stress=-1;e.candidate_stress=-1;e.stress_rate=-1;e.dynamic_cap=-1;e.max_lot=-1;e.used_margin=-1;e.free_margin=-1;e.budget=-1;
   e.lots=-1;e.bid=-1;e.ask=-1;e.sl=-1;e.tp=-1;e.margin=-1;e.projected_free=-1;e.projected_equity=-1;
}
bool Fresh(MqlTick &t,long now)
{
   return t.time_msc>0&&MathIsValidNumber(t.bid)&&MathIsValidNumber(t.ask)&&t.bid>0&&t.ask>=t.bid
      &&now>0&&now-(long)t.time>=-2&&now-(long)t.time<=5;
}
bool Notional(string symbol,string currency,double lots,double price,double &value)
{
   double size=0;long mode=0;
   if(!SymbolInfoDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE,size)||!SymbolInfoInteger(symbol,SYMBOL_TRADE_CALC_MODE,mode)
      ||!MathIsValidNumber(size)||size<=0||lots<=0||price<=0)return false;
   if(mode!=SYMBOL_CALC_MODE_FOREX&&mode!=SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE&&mode!=SYMBOL_CALC_MODE_CFD&&mode!=SYMBOL_CALC_MODE_CFDLEVERAGE)return false;
   string base=SymbolInfoString(symbol,SYMBOL_CURRENCY_BASE),profit=SymbolInfoString(symbol,SYMBOL_CURRENCY_PROFIT);
   if(currency==base&&(mode==SYMBOL_CALC_MODE_FOREX||mode==SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE))value=lots*size;
   else if(currency==profit)value=lots*size*price;
   else return false; // no invented or stale cross-currency conversion
   return MathIsValidNumber(value)&&value>0;
}
bool StressRate(string symbol,double bid,double ask,long now,double &fraction)
{
   MqlRates rates[];ArraySetAsSeries(rates,false);
   if(CopyRates(symbol,PERIOD_H1,1,15,rates)!=15||bid<=0||ask<bid)return false;
   if(now-(long)rates[14].time<3600||now-(long)rates[14].time>10800)return false;
   double sum=0;
   for(int i=1;i<15;i++){
      if(rates[i].time<=rates[i-1].time||rates[i].high<rates[i].low||rates[i].low<=0||rates[i-1].close<=0)return false;
      double tr=MathMax(rates[i].high-rates[i].low,MathMax(MathAbs(rates[i].high-rates[i-1].close),MathAbs(rates[i].low-rates[i-1].close)));
      if(!MathIsValidNumber(tr))return false;sum+=tr;
   }
   double atr=sum/14.0,mid=(bid+ask)/2;
   if(atr<=0||mid<=0)return false;
   fraction=MathMax(__STRESS_FLOOR__,MathMax(__ATR_MULTIPLIER__*atr/mid,__SPREAD_MULTIPLIER__*(ask-bid)/mid));
   return MathIsValidNumber(fraction)&&fraction>0;
}
bool Exposure(string lines,string currency,int count,long now,double &loss,double &notional,double &stress)
{
   loss=0;notional=0;stress=0;int seen=0;
   string rows[];int n=StringSplit(lines,10,rows);
   for(int i=0;i<n;i++){
      string row=rows[i];StringTrimRight(row);
      if(StringLen(row)==0)continue;
      string f[];if(StringSplit(row,124,f)!=14||f[11]!="known")return false;
      double bid=StringToDouble(f[8]),ask=StringToDouble(f[9]),lots=StringToDouble(f[4]);
      long tick=StringToInteger(f[10])/1000;
      if(bid<=0||ask<bid||tick<=0||now-tick<-2||now-tick>5)return false;
      double price=f[0]=="O"?MathMax(StringToDouble(f[5]),ask):ask;
      double v=0,r=StringToDouble(f[13]);
      if(!Notional(f[2],currency,lots,price,v)||!MathIsValidNumber(r)||r<0)return false;
      double fraction=0;if(!StressRate(f[2],bid,ask,now,fraction))return false;
      loss+=r;notional+=v;stress+=v*fraction;seen++;
   }
   return seen==count&&MathIsValidNumber(loss)&&MathIsValidNumber(notional)&&MathIsValidNumber(stress);
}
string Contract(string symbol)
{
   return I(SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE))+"|"+I(SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE))+"|"
      +I(SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE))+"|"+I(SymbolInfoInteger(symbol,SYMBOL_ORDER_MODE))+"|"
      +I(SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL))+"|"+I(SymbolInfoInteger(symbol,SYMBOL_DIGITS))+"|"
      +D(SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN))+"|"+D(SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX))+"|"
      +D(SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP))+"|"+D(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE))+"|"
      +D(SymbolInfoDouble(symbol,SYMBOL_POINT))+"|"+D(SymbolInfoDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE))+"|"
      +I(SymbolInfoInteger(symbol,SYMBOL_TRADE_CALC_MODE))+"|"+SymbolInfoString(symbol,SYMBOL_CURRENCY_BASE)+"|"+SymbolInfoString(symbol,SYMBOL_CURRENCY_PROFIT);
}
void Check(string login,string server,string symbol,string side,Observation &e)
{
   string keys,lines,keys2,unused;int p2,o2;
   string currency=AccountInfoString(ACCOUNT_CURRENCY);
   double balance=AccountInfoDouble(ACCOUNT_BALANCE);
   e.equity=AccountInfoDouble(ACCOUNT_EQUITY);
   if(!MathIsValidNumber(e.equity)||e.equity<=0||!MathIsValidNumber(balance)||balance<=0){e.status="blocked_account";return;}
   if(!Inventory(keys,lines,e.pos,e.orders,true)){e.status="blocked_inventory";return;}
   long now=(long)TimeTradeServer();
   double loss=0,notional=0,stress=0;
   if(!Exposure(lines,currency,e.pos+e.orders,now,loss,notional,stress)){e.status="blocked_inventory_risk_unavailable";return;}
   e.existing_loss=loss;e.existing_notional=notional;e.projected_leverage=notional/e.equity;
   e.existing_stress=stress;e.budget=e.equity*__DAILY_FRACTION__;
   e.used_margin=AccountInfoDouble(ACCOUNT_MARGIN);e.free_margin=AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   if(!MathIsValidNumber(e.used_margin)||!MathIsValidNumber(e.free_margin)||e.used_margin<0||e.free_margin<0){e.status="blocked_margin";return;}
   if(stress>=e.budget){e.status="blocked_existing_stress_budget";return;}
   if(e.used_margin>e.equity*__MAX_USED_MARGIN__||e.free_margin<e.equity*__MIN_FREE_MARGIN__){e.status="blocked_margin";return;}
   if(loss/e.equity>=__DAILY_FRACTION__){e.status="blocked_existing_stop_risk";return;}
   MqlTick quote,after;
   if(!SymbolInfoTick(symbol,quote)||!Fresh(quote,now)){e.status="blocked_quote";return;}
   e.bid=quote.bid;e.ask=quote.ask;e.age=(int)(now-(long)quote.time);
   if(!StressRate(symbol,e.bid,e.ask,now,e.stress_rate)){e.status="blocked_volatility_unavailable";return;}
   e.dynamic_cap=(notional+(e.budget-stress)/e.stress_rate)/e.equity;
   string contract=Contract(symbol);
   long mode=SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE),flags=SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE);
   long trade_mode=SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE),order_mode=SymbolInfoInteger(symbol,SYMBOL_ORDER_MODE);
   e.mode=(int)mode;
   if(mode<0||mode>3||flags<0||flags>7){e.status="blocked_contract";return;}
   bool buy=side=="buy";
   if((trade_mode!=SYMBOL_TRADE_MODE_FULL&&!(buy&&trade_mode==SYMBOL_TRADE_MODE_LONGONLY)&&!(!buy&&trade_mode==SYMBOL_TRADE_MODE_SHORTONLY))
      ||(order_mode&SYMBOL_ORDER_MARKET)==0||(order_mode&SYMBOL_ORDER_SL)==0||(order_mode&SYMBOL_ORDER_TP)==0){e.status="blocked_contract";return;}
   ENUM_ORDER_TYPE_FILLING filling;
   if(mode==SYMBOL_TRADE_EXECUTION_REQUEST||mode==SYMBOL_TRADE_EXECUTION_INSTANT||(flags&SYMBOL_FILLING_FOK)!=0)filling=ORDER_FILLING_FOK;
   else if((flags&SYMBOL_FILLING_IOC)!=0)filling=ORDER_FILLING_IOC;
   else if(mode==SYMBOL_TRADE_EXECUTION_EXCHANGE)filling=ORDER_FILLING_RETURN;
   else{e.status="blocked_contract";return;}
   e.filling=(int)filling;
   double minv=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN),maxv=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX),step=SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP);
   double ticksize=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE),point=SymbolInfoDouble(symbol,SYMBOL_POINT);
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);long stops=SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL);
   if(!MathIsValidNumber(minv)||!MathIsValidNumber(maxv)||!MathIsValidNumber(step)||!MathIsValidNumber(ticksize)||!MathIsValidNumber(point)
      ||minv<=0||maxv<minv||step<=0||ticksize<=0||point<=0||digits<0||digits>8||stops<0){e.status="blocked_contract";return;}
   double entry=buy?quote.ask:quote.bid;
   // Deterministic small commissioning geometry, NOT a strategy or proposed live trade.
   double distance=MathMax(MathMax(2.0*stops*point,3.0*(quote.ask-quote.bid)),10.0*ticksize);
   e.sl=NormalizeDouble((buy?MathFloor((quote.bid-distance)/ticksize):MathCeil((quote.ask+distance)/ticksize))*ticksize,digits);
   e.tp=NormalizeDouble((buy?MathCeil((entry+2*distance)/ticksize):MathFloor((entry-2*distance)/ticksize))*ticksize,digits);
   if(e.sl<=0||e.tp<=0||!MathIsValidNumber(e.sl)||!MathIsValidNumber(e.tp)){e.status="blocked_contract";return;}
   ENUM_ORDER_TYPE direction=buy?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   double pnl=0,candidate_notional=0,margin=0;
   if(!OrderCalcProfit(direction,symbol,minv,entry,e.sl,pnl)||!MathIsValidNumber(pnl)||pnl>=0
      ||!Notional(symbol,currency,minv,quote.ask,candidate_notional)
      ||!OrderCalcMargin(direction,symbol,minv,entry,margin)||!MathIsValidNumber(margin)||margin<0){e.status="blocked_candidate_valuation";return;}
   if(margin<=0||candidate_notional<=0){e.status="blocked_candidate_valuation";return;}
   double risk_per_lot=-pnl/minv,notional_per_lot=candidate_notional/minv,margin_per_lot=margin/minv;
   double stress_per_lot=notional_per_lot*e.stress_rate;
   double margin_room=MathMax(0,MathMin(e.equity*__MAX_USED_MARGIN__-e.used_margin,e.free_margin-e.equity*__MIN_FREE_MARGIN__));
   double cap=MathMin(maxv,MathMin(e.equity*__TRADE_FRACTION__/risk_per_lot,
                MathMin(MathMax(0,e.budget-loss)/risk_per_lot,MathMin(MathMax(0,e.budget-stress)/stress_per_lot,margin_room/margin_per_lot))));
   e.max_lot=MathFloor(cap/step+1e-10)*step;
   if(e.max_lot<minv){e.max_lot=0;e.status="blocked_autolot";return;}
   e.lots=MathFloor(cap*__UTILIZATION__/step+1e-10)*step;
   if(e.lots<minv){e.lots=0;e.status="blocked_autolot";return;}
   // Revalue chosen whole lot with the broker; do not scale a price-dependent margin estimate blindly.
   if(!OrderCalcProfit(direction,symbol,e.lots,entry,e.sl,pnl)||pnl>=0||!MathIsValidNumber(pnl)
      ||!Notional(symbol,currency,e.lots,quote.ask,candidate_notional)
      ||!OrderCalcMargin(direction,symbol,e.lots,entry,margin)||margin<=0||!MathIsValidNumber(margin)){e.status="blocked_candidate_valuation";return;}
   e.candidate_loss=-pnl;e.aggregate_loss=loss+e.candidate_loss;
   e.candidate_stress=candidate_notional*e.stress_rate;
   e.projected_leverage=(notional+candidate_notional)/e.equity;e.margin=margin;
   if(e.candidate_loss/e.equity>__TRADE_FRACTION__||e.aggregate_loss>=e.budget||stress+e.candidate_stress>=e.budget){e.status="blocked_gross_policy";return;}
   double current_free=AccountInfoDouble(ACCOUNT_MARGIN_FREE),current_used=AccountInfoDouble(ACCOUNT_MARGIN);
   if(!MathIsValidNumber(current_free)||!MathIsValidNumber(current_used)||current_free-margin<e.equity*__MIN_FREE_MARGIN__||current_used+margin>e.equity*__MAX_USED_MARGIN__){e.status="blocked_margin";return;}
   if(!Scope(login,server)||!Inventory(keys2,unused,p2,o2,true)||keys!=keys2||lines!=unused||p2!=e.pos||o2!=e.orders
      ||!SymbolInfoTick(symbol,after)||after.time_msc!=quote.time_msc||after.bid!=quote.bid||after.ask!=quote.ask||Contract(symbol)!=contract
      ||!Fresh(after,(long)TimeTradeServer())||AccountInfoDouble(ACCOUNT_BALANCE)!=balance){e.status="blocked_changed_before_check";return;}
   MqlTradeRequest request={};MqlTradeCheckResult result={};
   request.action=TRADE_ACTION_DEAL;request.symbol=symbol;request.volume=e.lots;request.type=direction;
   request.sl=e.sl;request.tp=e.tp;request.type_filling=filling;request.type_time=ORDER_TIME_GTC;
   if(mode!=SYMBOL_TRADE_EXECUTION_MARKET)request.price=entry;
   long started=(long)GetTickCount64();
   ResetLastError();e.called=1;bool ok=OrderCheck(request,result);e.last_error=GetLastError();e.retcode=(int)result.retcode;
   e.stable=(Scope(login,server)&&Inventory(keys2,unused,p2,o2,true)&&keys==keys2&&lines==unused&&p2==e.pos&&o2==e.orders
       &&SymbolInfoTick(symbol,after)&&after.time_msc==quote.time_msc&&after.bid==quote.bid&&after.ask==quote.ask
       &&Contract(symbol)==contract&&Fresh(after,(long)TimeTradeServer())&&AccountInfoDouble(ACCOUNT_BALANCE)==balance
       &&(long)GetTickCount64()-started<=5000)?1:0;
   if(MathIsValidNumber(result.margin_free)&&MathIsValidNumber(result.equity)){
      e.projected_free=result.margin_free;e.projected_equity=result.equity;
   }
   if(e.stable==0){e.status="check_invalidated";return;}
   if(!ok&&result.retcode==0){e.status="check_unknown";return;}
   if(!ok||result.retcode!=0){e.status="check_rejected";return;}
   if(e.projected_equity<=0||e.projected_free<e.equity*__MIN_FREE_MARGIN__){e.status="check_projection_unavailable";return;}
   e.accepted=1;e.status="check_passed";
}
void OnStart()
{
   if(!IsNonce(Challenge)){Print("ICTSMC check: invalid challenge.");return;}
   string base="ICTSMC_native_adaptive_"+Challenge,req=base+".req",tmp=base+".tmp",reply=base+".reply";
   if(FileIsExist(reply,FILE_COMMON)||FileIsExist(tmp,FILE_COMMON)){Print("ICTSMC check: new challenge required.");return;}
   int h=FileOpen(req,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE){Print("ICTSMC check: request unavailable.");return;}
   string version=FileReadString(h),nonce=FileReadString(h),server=FileReadString(h),login=FileReadString(h);
   string symbol=FileReadString(h),side=FileReadString(h),issued=FileReadString(h);FileClose(h);
   long now=(long)TimeGMT(),issue=StringToInteger(issued);
   if(version!="ICTSMC_ADAPTIVE_V1"||nonce!=Challenge||issue<=0||now<issue-5||now-issue>900
      ||(side!="buy"&&side!="sell")||!Scope(login,server)){Print("ICTSMC check: invalid request or demo account.");return;}
   // At most one check for this nonce even if interrupted before response.
   h=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE){Print("ICTSMC check: unable to stage attempt.");return;}
   FileWriteString(h,"ATTEMPT\r\n");FileFlush(h);FileClose(h);
   Observation e;InitObservation(e);Check(login,server,symbol,side,e);
   if(!Scope(login,server)){Print("ICTSMC check: account changed.");return;}
   h=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE)return;
   string body="ICTSMC_ADAPTIVE_V1\r\n"+Challenge+"\r\n"+server+"\r\n"+login+"\r\n"+symbol+"\r\n"+side+"\r\n"+I((long)TimeGMT())+"\r\ndemo\r\n"
      +e.status+"\r\n"+I(e.pos)+"|"+I(e.orders)+"|"+I(e.called)+"|"+I(e.accepted)+"|"+I(e.stable)+"|"+I(e.retcode)+"|"+I(e.last_error)+"|"+I(e.age)+"|"+I(e.mode)+"|"+I(e.filling)+"\r\n"
      +D(e.equity)+"|"+D(e.existing_loss)+"|"+D(e.candidate_loss)+"|"+D(e.aggregate_loss)+"|"+D(e.existing_notional)+"|"+D(e.projected_leverage)+"|"
      +D(e.lots)+"|"+D(e.bid)+"|"+D(e.ask)+"|"+D(e.sl)+"|"+D(e.tp)+"|"+D(e.margin)+"|"+D(e.projected_free)+"|"+D(e.projected_equity)+"|"+D(e.existing_stress)+"|"+D(e.candidate_stress)+"|"+D(e.stress_rate)+"|"+D(e.dynamic_cap)+"|"+D(e.max_lot)+"|"+D(e.used_margin)+"|"+D(e.free_margin)+"|"+D(e.budget)+"\r\nEND\r\n";
   uint written=FileWriteString(h,body);FileFlush(h);FileClose(h);
   if(written==0||!FileMove(tmp,FILE_COMMON,reply,FILE_COMMON)){Print("ICTSMC check: publish failed.");return;}
   Print("ICTSMC check: ",e.status,"; no order submitted.");
}
