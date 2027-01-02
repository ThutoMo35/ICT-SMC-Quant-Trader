// One explicitly bound local demo service. No network, order submission or startup execution.
void Heartbeat(string token,bool ready)
{
   string tmp="ICTSMC_adaptive_service_heartbeat.tmp",dst="ICTSMC_adaptive_service.heartbeat";
   int f=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE)return;
   string body=token+"\r\n"+I((long)TimeGMT())+"\r\n"+(ready?"ready":"waiting_demo_scope")+"\r\n";
   uint n=FileWriteString(f,body);FileFlush(f);FileClose(f);
   if(n>0)FileMove(tmp,FILE_COMMON,dst,FILE_COMMON|FILE_REWRITE);
}
void OnStart()
{
   int guard=FileOpen("ICTSMC_adaptive_service.lock",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(guard==INVALID_HANDLE){Print("ICTSMC service: another instance or lock unavailable.");return;}
   int cfg=FileOpen("ICTSMC_adaptive_service.scope",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(cfg==INVALID_HANDLE){FileClose(guard);Print("ICTSMC service: install scope missing.");return;}
   string version=FileReadString(cfg),token=FileReadString(cfg),server=FileReadString(cfg),login=FileReadString(cfg);
   FileClose(cfg);
   if(version!="ICTSMC_SERVICE_V1"||!IsNonce(token)||StringLen(login)==0||StringLen(server)==0){
      FileClose(guard);Print("ICTSMC service: invalid install scope.");return;
   }
   Print("ICTSMC service: started. Waiting for explicit local demo check requests.");
   string last_nonce="";long last_beat=0;
   while(!IsStopped()){
      bool ready=Scope(login,server);long tick=(long)GetTickCount64();
      if(tick-last_beat>=2000){Heartbeat(token,ready);last_beat=tick;}
      if(ready){
         int q=FileOpen("ICTSMC_adaptive_service.queue",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
         if(q!=INVALID_HANDLE){
            string qversion=FileReadString(q),qtoken=FileReadString(q),nonce=FileReadString(q);FileClose(q);
            if(qversion=="ICTSMC_SERVICE_V1"&&qtoken==token&&IsNonce(nonce)&&nonce!=last_nonce){
               last_nonce=nonce;
               // No automatic retry after a broker check or a staged interruption.
               ProcessChallenge(nonce,login,server);
               Heartbeat(token,Scope(login,server));last_beat=(long)GetTickCount64();
            }
         }
      }
      Sleep(500);
   }
   FileClose(guard);
   Print("ICTSMC service: stopped.");
}
