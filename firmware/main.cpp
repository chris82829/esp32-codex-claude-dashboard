#include <Arduino.h>
#include <ArduinoJson.h>
#include <TFT_eSPI.h>
#include <Preferences.h>
#include "button_input.h"
#include "vaultboy_rgb565.h"
TFT_eSPI tft;TFT_eSprite frame(&tft);Preferences prefs;
struct Window{String label,reset;float used=0;};
struct Provider{String id,name,plan,status,error;int64_t fetched=0;Window windows[2];int count=0;} providers[2];
int active=0;String input;uint32_t lastFrame=0,lastDraw=0,lastHello=0;int64_t hostNow=0;bool received=false;int staleAfter=180;
DebouncedButton next(true),previous(true);
const uint16_t BG=TFT_WHITE,INK=0x1081,MUTED=0x6B4C,TRACK=0xFFF3,RED=0xC922,BLUE=0x2A96,YELLOW=0xFEA8;
String fit(String text,int width,int font=2){while(text.length()&&frame.textWidth(text,font)>width)text.remove(text.length()-1);return text;}
void hello(){Serial.printf("{\"event\":\"ready\",\"firmware\":\"usage-2.1\",\"active\":%d}\n",active);}
int64_t nowEpoch(){return hostNow?hostNow+(millis()-lastFrame)/1000:0;}
void drawQuotaPoints(float remaining){
 // Same source-space geometry as the desktop gauge, scaled to 228 x 152.
 frame.fillRoundRect(94,51,133,33,16,INK);frame.fillRoundRect(97,54,127,27,13,TRACK);
 for(int i=0;i<6;i++){
  int cx=int(roundf((749+i*132)*228.0f/1536)),cy=66,r=7;
  frame.fillCircle(cx,cy,9,INK);frame.fillCircle(cx,cy,r,TRACK);
  float fraction=constrain(remaining*6/100-i,0.0f,1.0f);int limit=cx-r+int(roundf((2*r+1)*fraction));
  for(int dy=-r;dy<=r;dy++){
   int half=int(sqrtf(float(r*r-dy*dy))),left=cx-half,right=min(cx+half,limit-1);
   if(right>=left)frame.drawFastHLine(left,cy+dy,right-left+1,YELLOW);
  }
 }
}
void draw(){
 auto &p=providers[active];frame.fillSprite(BG);
 bool paused=p.status=="paused",old=false;
 if(!received){frame.setTextColor(INK,BG);frame.drawString("USB-Dashboard starten",12,60,2);frame.setTextColor(MUTED,BG);frame.drawString("Warte auf Daten vom Computer",12,87,2);}
 else if(!p.count){
  frame.setTextColor(BLUE,BG);frame.drawString("Anmeldung erforderlich",12,51,2);frame.setTextColor(INK,BG);
  frame.drawString(active?"Claude anmelden starten":"Codex-Anmeldung pruefen",12,80,2);
  frame.setTextColor(MUTED,BG);frame.drawString(fit(p.error,294,1),12,110,1);
 }else{
  auto &w=p.windows[0];float remaining=constrain(100-w.used,0.0f,100.0f);int left=constrain(int(roundf(remaining)),0,100);
  old=!paused&&(p.status!="ok"||nowEpoch()-p.fetched>staleAfter);
  const uint16_t* artwork=remaining>=67?vault_full:remaining>=34?vault_mid:vault_empty;
  frame.setSwapBytes(true);frame.pushImage(0,18,VAULT_WIDTH,VAULT_HEIGHT,artwork);frame.setSwapBytes(false);
  drawQuotaPoints(remaining);
  frame.setTextColor(left<=10?RED:BLUE,BG);frame.drawRightString(String(left),315,44,6);
  frame.setTextColor(INK,BG);frame.drawRightString("% FREI",313,96,1);
  frame.setTextColor(MUTED,BG);frame.drawRightString(fit(w.label,84,1),313,114,1);frame.drawRightString(fit(w.reset,84,1),313,126,1);
  if(p.count>1){auto &second=p.windows[1];frame.setTextColor(INK,BG);frame.drawRightString("Woche "+String(int(roundf(100-second.used)))+"%",313,143,1);frame.setTextColor(MUTED,BG);frame.drawRightString(fit(second.reset,84,1),313,155,1);}
  else{int age=max(int64_t(0),nowEpoch()-p.fetched)/60;frame.drawRightString(age?"Vor "+String(age)+" Min":"Aktuell",313,149,1);}
 }
 frame.setTextColor(BLUE,BG);frame.drawString(active?"CLAUDE":"CODEX",6,1,2);
 frame.setTextColor(MUTED,BG);frame.drawString(paused?"PAUSE":old?"ALTER STAND":"",100,5,1);frame.drawRightString(fit(p.plan,60,1),262,5,1);
 frame.fillCircle(280,8,2,active==0?BLUE:TRACK);frame.fillCircle(289,8,2,active==1?BLUE:TRACK);
 frame.fillCircle(308,8,3,paused?YELLOW:received&&millis()-lastFrame<25000?BLUE:RED);
 frame.drawFastHLine(0,18,320,INK);frame.pushSprite(0,0);
}
void screenshot(){
 const uint32_t size=66+320*170*2;uint8_t header[66]={0x42,0x4d};
 auto le=[&](int at,uint32_t value){for(int i=0;i<4;i++)header[at+i]=(value>>(8*i))&255;};
 le(2,size);le(10,66);le(14,40);le(18,320);le(22,170);header[26]=1;header[28]=16;le(30,3);le(34,320*170*2);le(54,0xF800);le(58,0x07E0);le(62,0x001F);
 Serial.printf("{\"event\":\"bitmap\",\"bytes\":%lu}\n",size);Serial.write(header,sizeof(header));
 uint8_t line[640];for(int y=169;y>=0;y--){for(int x=0;x<320;x++){auto c=frame.readPixel(x,y);line[2*x]=c&255;line[2*x+1]=c>>8;}Serial.write(line,sizeof(line));}Serial.println();
}
void handleLine(){
 JsonDocument j;if(deserializeJson(j,input)){Serial.printf("{\"event\":\"rejected\",\"reason\":\"json\",\"bytes\":%u}\n",input.length());return;}
 if(j["cmd"]=="screenshot"){screenshot();return;}
 if(j["cmd"]=="select"){int selected=j["index"]|-1;if(selected>=0&&selected<2){active=selected;draw();}return;}
 if(j["v"]!=1||!j["providers"].is<JsonArray>()||j["providers"].size()!=2)return;
 Provider incoming[2];bool found[2]={false,false};
 for(JsonObject raw:j["providers"].as<JsonArray>()){
  String id=raw["id"]|"";int idx=id=="codex"?0:id=="claude"?1:-1;if(idx<0||found[idx])return;found[idx]=true;auto &p=incoming[idx];p.id=id;p.name=raw["name"]|"";p.plan=String(raw["plan"]|"").substring(0,18);p.status=raw["status"]|"error";p.error=String(raw["error"]|"").substring(0,160);p.fetched=raw["fetched"]|int64_t(0);
  for(JsonObject w:raw["windows"].as<JsonArray>()){
   if(p.count>=2)break;if(!w["used"].is<float>()&&!w["used"].is<int>())return;
   float used=w["used"];if(!isfinite(used)||used<0||used>100)return;
   auto &out=p.windows[p.count++];out.used=used;out.label=String(w["label"]|"LIMIT").substring(0,24);out.reset=String(w["resetText"]|"Reset unbekannt").substring(0,25);
  }
 }
 for(int i=0;i<2;i++)providers[i]=incoming[i];staleAfter=constrain(j["staleAfter"]|180,60,3600);hostNow=j["now"]|int64_t(0);lastFrame=millis();received=true;draw();
 Serial.printf("{\"event\":\"applied\",\"firmware\":\"usage-2.1\",\"active\":%d,\"windows\":%d,\"free\":%d,\"codexWindows\":%d,\"claudeWindows\":%d}\n",active,providers[active].count,providers[active].count?int(roundf(100-providers[active].windows[0].used)):-1,providers[0].count,providers[1].count);
}
void setup(){
 pinMode(15,OUTPUT);digitalWrite(15,HIGH);pinMode(0,INPUT_PULLUP);pinMode(14,INPUT_PULLUP);Serial.setRxBufferSize(16384);Serial.begin(115200);
 tft.init();tft.setRotation(3);tft.fillScreen(BG);frame.setColorDepth(16);frame.setAttribute(PSRAM_ENABLE,true);frame.createSprite(320,170);
 prefs.begin("ai-usage",false);active=constrain(prefs.getInt("active",0),0,1);input.reserve(4096);draw();hello();
}
void loop(){
 while(Serial.available()){
  char c=Serial.read();if(c=='\n'){handleLine();input="";}else if(c!='\r'){if(input.length()<8192)input+=c;else input="";}
 }
 uint32_t now=millis();auto a=next.sample(digitalRead(0)==LOW,now),b=previous.sample(digitalRead(14)==LOW,now);
 if(a==PressEvent::Short||b==PressEvent::Short){active=1-active;prefs.putInt("active",active);draw();Serial.printf("{\"event\":\"page\",\"active\":%d}\n",active);}
 if(a==PressEvent::Long)Serial.println("{\"event\":\"refresh\"}");
 if(!received&&now-lastHello>2000){lastHello=now;hello();}
 if(now-lastDraw>1000){lastDraw=now;draw();}delay(3);
}
