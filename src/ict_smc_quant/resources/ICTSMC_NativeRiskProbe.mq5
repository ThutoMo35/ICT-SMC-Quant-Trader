#property strict
#property script_show_inputs
#property version "1.00"
#property description "Read-only exact demo account inventory and stop-risk estimates."
input string Challenge="";
const int MAX_ROWS=200;
bool IsNonce(string x)
{
   if(StringLen(x)!=32) return false;
   for(int i=0;i<32;i++){ushort c=StringGetCharacter(x,i);if(!((c>=48&&c<=57)||(c>=97&&c<=102)))return false;}
   return true;
}
bool Scope(string login,string server)
{
   return TerminalInfoInteger(TERMINAL_CONNECTED)!=0
      && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))==login
      && AccountInfoString(ACCOUNT_SERVER)==server;
}
string D(double value){return DoubleToString(value,12);}
string I(long value){return IntegerToString(value);}
bool Row(bool pending,int idx,string &key,string &line,bool estimate)
{
   ulong ticket= pending ? OrderGetTicket(idx) : PositionGetTicket(idx);
   if(ticket==0) return false;
   if(pending){if(!OrderSelect(ticket))return false;}else{if(!PositionSelectByTicket(ticket))return false;}
   string symbol=pending?OrderGetString(ORDER_SYMBOL):PositionGetString(POSITION_SYMBOL);
   long type=pending?OrderGetInteger(ORDER_TYPE):PositionGetInteger(POSITION_TYPE);
   double lots=pending?OrderGetDouble(ORDER_VOLUME_CURRENT):PositionGetDouble(POSITION_VOLUME);
   double entry=pending?OrderGetDouble(ORDER_PRICE_OPEN):PositionGetDouble(POSITION_PRICE_OPEN);
   double sl=pending?OrderGetDouble(ORDER_SL):PositionGetDouble(POSITION_SL);
   double tp=pending?OrderGetDouble(ORDER_TP):PositionGetDouble(POSITION_TP);
   double stoplimit=pending?OrderGetDouble(ORDER_PRICE_STOPLIMIT):0.0;
   if(StringLen(symbol)<1||StringFind(symbol,"|")>=0||StringFind(symbol,"\r")>=0||StringFind(symbol,"\n")>=0
      ||!MathIsValidNumber(lots)||!MathIsValidNumber(entry)||!MathIsValidNumber(sl)||!MathIsValidNumber(tp)||!MathIsValidNumber(stoplimit)
      ||lots<=0||entry<=0||sl<0||tp<0||stoplimit<0)return false;
   string kind=pending?"O":"P";
   string side="unsupported";
   if(!pending){if(type==POSITION_TYPE_BUY)side="buy";if(type==POSITION_TYPE_SELL)side="sell";}
   else{
      if(type==ORDER_TYPE_BUY_LIMIT||type==ORDER_TYPE_BUY_STOP)side="buy";
      if(type==ORDER_TYPE_SELL_LIMIT||type==ORDER_TYPE_SELL_STOP)side="sell";
   }
   key=kind+"|"+I((long)ticket)+"|"+symbol+"|"+I(type)+"|"+D(lots)+"|"+D(entry)+"|"+D(sl)+"|"+D(tp)+"|"+D(stoplimit)+"\r\n";
   if(!estimate){line="";return true;}
   MqlTick tick;
   double bid=0,ask=0;long tick_msc=0;
   if(SymbolInfoTick(symbol,tick)&&MathIsValidNumber(tick.bid)&&MathIsValidNumber(tick.ask)&&tick.bid>0&&tick.ask>=tick.bid&&tick.time_msc>0){
      bid=tick.bid;ask=tick.ask;tick_msc=tick.time_msc;
   }
   double entry_loss=0,remaining_loss=0;
   string status="known";
   if(side=="unsupported")status="unsupported_type";
   else if(sl<=0)status="missing_stop";
   else if(!pending&&(bid<=0||ask<=0))status="quote_unavailable";
   else{
      double mark=pending?entry:(side=="buy"?bid:ask);
      if((side=="buy"&&sl>=mark)||(side=="sell"&&sl<=mark))status="stop_not_protective";
      else{
         ENUM_ORDER_TYPE direction=side=="buy"?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
         double p1=0,p2=0;
         if(!OrderCalcProfit(direction,symbol,lots,entry,sl,p1)
            ||!OrderCalcProfit(direction,symbol,lots,mark,sl,p2)
            ||!MathIsValidNumber(p1)||!MathIsValidNumber(p2))status="calculation_failed";
         else{entry_loss=MathMax(0,-p1);remaining_loss=MathMax(0,-p2);}
      }
   }
   line=kind+"|"+I((long)ticket)+"|"+symbol+"|"+side+"|"+D(lots)+"|"+D(entry)+"|"+D(sl)+"|"+D(tp)+"|"
      +D(bid)+"|"+D(ask)+"|"+I(tick_msc)+"|"+status+"|"+D(entry_loss)+"|"+D(remaining_loss)+"\r\n";
   return true;
}
bool Inventory(string &keys,string &lines,int &pos,int &orders,bool estimate)
{
   keys="";lines="";pos=PositionsTotal();orders=OrdersTotal();
   if(pos<0||orders<0||pos+orders>MAX_ROWS)return false;
   for(int i=0;i<pos+orders;i++){
      bool pending=i>=pos;string key,row;
      if(!Row(pending,pending?i-pos:i,key,row,estimate))return false;
      keys+=key;lines+=row;
   }
   return PositionsTotal()==pos&&OrdersTotal()==orders;
}
void OnStart()
{
   if(!IsNonce(Challenge)){Print("ICTSMC risk: invalid challenge.");return;}
   string base="ICTSMC_native_risk_"+Challenge,req=base+".req",tmp=base+".tmp",reply=base+".reply";
   if(FileIsExist(reply,FILE_COMMON)||FileIsExist(tmp,FILE_COMMON)){Print("ICTSMC risk: new challenge required.");return;}
   int h=FileOpen(req,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE){Print("ICTSMC risk: request unavailable.");return;}
   string version=FileReadString(h),nonce=FileReadString(h),server=FileReadString(h),login=FileReadString(h),issued=FileReadString(h);
   FileClose(h);
   long now=(long)TimeGMT(),issue=StringToInteger(issued);
   if(version!="ICTSMC_RISK_V1"||nonce!=Challenge||issue<=0||now<issue-5||now-issue>900||!Scope(login,server)){
      Print("ICTSMC risk: invalid request or wrong/offline demo account.");return;
   }
   string keys,lines,keys2,unused;int pos,orders,pos2,orders2;
   if(!Inventory(keys,lines,pos,orders,true)){Print("ICTSMC risk: inventory unavailable.");return;}
   string currency=AccountInfoString(ACCOUNT_CURRENCY);
   double balance=AccountInfoDouble(ACCOUNT_BALANCE),equity=AccountInfoDouble(ACCOUNT_EQUITY);
   double margin=AccountInfoDouble(ACCOUNT_MARGIN),free_margin=AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   // Broker-server day history: advisory only; not a verified risk-policy UTC baseline.
   datetime end=TimeTradeServer();MqlDateTime day;
   long start=0;bool history_ok=false;int trading=0,adjustments=0,other=0,total=0;
   double trade_net=0,cashflow=0;
   if(end>0&&TimeToStruct(end,day)){
      day.hour=0;day.min=0;day.sec=0;start=(long)StructToTime(day);
      if(start>0&&HistorySelect((datetime)start,end)){
         history_ok=true;total=HistoryDealsTotal();
         if(total<0||total>10000)history_ok=false;
         if(history_ok)for(int i=0;i<total;i++){
            ulong t=HistoryDealGetTicket(i);long kind=0;
            double profit=0,commission=0,swap=0,fee=0;
            if(t==0||!HistoryDealGetInteger(t,DEAL_TYPE,kind)||!HistoryDealGetDouble(t,DEAL_PROFIT,profit)
               ||!HistoryDealGetDouble(t,DEAL_COMMISSION,commission)||!HistoryDealGetDouble(t,DEAL_SWAP,swap)
               ||!HistoryDealGetDouble(t,DEAL_FEE,fee)||!MathIsValidNumber(profit)||!MathIsValidNumber(commission)
               ||!MathIsValidNumber(swap)||!MathIsValidNumber(fee)){history_ok=false;break;}
            double net=profit+commission+swap+fee;
            if(kind==DEAL_TYPE_BUY||kind==DEAL_TYPE_SELL){trading++;trade_net+=net;}
            else if(kind==DEAL_TYPE_BALANCE||kind==DEAL_TYPE_CREDIT||kind==DEAL_TYPE_CHARGE||kind==DEAL_TYPE_CORRECTION||kind==DEAL_TYPE_BONUS){adjustments++;cashflow+=net;}
            else other++;
         }
      }
   }
   if(!history_ok){total=0;trading=0;adjustments=0;other=0;trade_net=0;cashflow=0;}
   if(!Inventory(keys2,unused,pos2,orders2,false)||keys!=keys2||pos!=pos2||orders!=orders2||!Scope(login,server)){
      Print("ICTSMC risk: inventory/account changed during observation.");return;
   }
   h=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE){Print("ICTSMC risk: response unavailable.");return;}
   string body="ICTSMC_RISK_V1\r\n"+Challenge+"\r\n"+server+"\r\n"+login+"\r\n"
      +I((long)TimeGMT())+"\r\n"+currency+"\r\n"+D(balance)+"\r\n"+D(equity)+"\r\n"+D(margin)+"\r\n"+D(free_margin)+"\r\n"
      +I(TerminalInfoInteger(TERMINAL_BUILD))+"\r\n"+I(pos)+"\r\n"+I(orders)+"\r\ndemo\r\n"
      +(history_ok?"1":"0")+"|"+I(start)+"|"+I((long)end)+"|"+I(total)+"|"+I(trading)+"|"+I(adjustments)+"|"+I(other)+"|"+D(trade_net)+"|"+D(cashflow)+"\r\n"
      +lines+"END\r\n";
   uint written=FileWriteString(h,body);FileFlush(h);FileClose(h);
   if(written==0||!FileMove(tmp,FILE_COMMON,reply,FILE_COMMON)){Print("ICTSMC risk: publish failed.");return;}
   Print("ICTSMC risk: read-only position and order snapshot written. No order operations.");
}
