#include <Arduino.h>
#include <ArduinoJson.h>
#include <TFT_eSPI.h>
#include <Preferences.h>
#include "button_input.h"
TFT_eSPI tft;TFT_eSprite frame(&tft);Preferences prefs;
struct Window{String label,reset;float used=0;};
struct Provider{String id,name,plan,status,error;int64_t fetched=0;Window windows[2];int count=0;} providers[2];
int active=0;String input;uint32_t lastFrame=0,lastDraw=0,lastHello=0;int64_t hostNow=0;bool received=false;int staleAfter=180;
DebouncedButton next(true),previous(true);
const uint16_t BG=0x0863,INK=0xF7BE,MUTED=0x8CB3,TRACK=0x19A7,RED=0xF36D;
String fit(String text,int width,int font=2){while(text.length()&&frame.textWidth(text,font)>width)text.remove(text.length()-1);return text;}
void hello(){Serial.printf("{\"event\":\"ready\",\"firmware\":\"usage-2.0\",\"active\":%d}\n",active);}
int64_t nowEpoch(){return hostNow?hostNow+(millis()-lastFrame)/1000:0;}
void draw(){
 auto &p=providers[active];uint16_t accent=active?0xF58E:0x97B7;
 frame.fillSprite(BG);frame.fillRoundRect(8,8,4,22,2,accent);frame.setTextColor(INK,BG);frame.drawString(active?"CLAUDE":"CODEX",20,5,4);
 frame.setTextColor(MUTED,BG);frame.drawRightString(fit(p.plan,75,1),292,11,1);
 frame.fillCircle(306,15,3,received&&millis()-lastFrame<25000?accent:RED);
 frame.drawFastHLine(8,34,304,TRACK);
 if(!received){frame.setTextColor(INK,BG);frame.drawString("USB-Dashboard starten",12,60,2);frame.setTextColor(MUTED,BG);frame.drawString("Warte auf Daten vom Computer",12,87,2);}
 else if(!p.count){
  frame.setTextColor(accent,BG);frame.drawString("Anmeldung erforderlich",12,51,2);frame.setTextColor(INK,BG);
  frame.drawString(active?"Claude anmelden starten":"Codex-Anmeldung pruefen",12,80,2);
  frame.setTextColor(MUTED,BG);frame.drawString(fit(p.error,294,1),12,110,1);
 }else{
  const auto &w=p.windows[0];int left=constrain(int(roundf(100-w.used)),0,100);bool paused=p.status=="paused";bool old=!paused&&(p.status!="ok"||nowEpoch()-p.fetched>staleAfter);
  frame.setTextColor(MUTED,BG);frame.drawString(w.label,12,41,1);
  uint16_t color=left<=10?RED:accent;
  frame.setTextColor(color,BG);frame.drawString(String(left),9,56,7);int x=12+frame.textWidth(String(left),7);frame.drawString("%",x+3,64,4);
  frame.setTextColor(INK,BG);frame.drawString("UEBRIG",174,52,2);
  frame.setTextColor(MUTED,BG);frame.drawString(String(w.used,0)+"% verbraucht",174,77,2);
  if(p.count>1)frame.drawString(w.reset,174,98,1);
  frame.fillRoundRect(12,110,296,8,4,TRACK);if(left)frame.fillRoundRect(12,110,max(8,296*left/100),8,4,color);
  frame.setTextColor(MUTED,BG);
  if(p.count>1){auto &second=p.windows[1];frame.drawString(second.label,12,129,1);frame.setTextColor(INK,BG);frame.drawString(String(int(roundf(100-second.used)))+"% frei",100,126,2);frame.setTextColor(MUTED,BG);frame.drawRightString(second.reset,307,131,1);}
  else{frame.drawString("RESET",12,131,1);frame.setTextColor(INK,BG);frame.drawString(w.reset,69,126,2);}
  frame.setTextColor(old?0xE5C8:MUTED,BG);
  int age=max(int64_t(0),nowEpoch()-p.fetched)/60;
  frame.drawString(paused?"PAUSIERT":old?"ALTER STAND - Abfrage folgt":age>0?"Stand vor "+String(age)+" Min":"Kontingent gerade aktualisiert",12,155,1);
 }
 frame.fillCircle(298,159,2,active==0?accent:TRACK);frame.fillCircle(308,159,2,active==1?accent:TRACK);
 frame.pushSprite(0,0);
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
 Serial.printf("{\"event\":\"applied\",\"firmware\":\"usage-2.0\",\"active\":%d,\"windows\":%d,\"free\":%d,\"codexWindows\":%d,\"claudeWindows\":%d}\n",active,providers[active].count,providers[active].count?int(roundf(100-providers[active].windows[0].used)):-1,providers[0].count,providers[1].count);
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
