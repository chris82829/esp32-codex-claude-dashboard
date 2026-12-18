#include <Arduino.h>
#include <ArduinoJson.h>
#include <TFT_eSPI.h>
#include <Preferences.h>
#include "button_input.h"
#include "vaultboy_rgb565.h"
TFT_eSPI tft;TFT_eSprite frame(&tft);Preferences prefs;
#include "custom_images.h"
struct Window{String label,reset;float used=0;};
struct Provider{String id,name,plan,status,error;int64_t fetched=0;Window windows[2];int count=0;} providers[2];
int active=0;String input;uint32_t lastFrame=0,lastDraw=0,lastHello=0;int64_t hostNow=0;bool received=false;bool classic=false;bool custom=false;String background="auto";int staleAfter=180;
DebouncedButton next(true),previous(true);
const uint16_t BG=TFT_WHITE,INK=0x1081,MUTED=0x6B4C,TRACK=0xFFF3,RED=0xC922,BLUE=0x2A96,YELLOW=0xFEA8;
String fit(String text,int width,int font=2){while(text.length()&&frame.textWidth(text,font)>width)text.remove(text.length()-1);return text;}
void hello(){Serial.printf("{\"event\":\"ready\",\"firmware\":\"usage-2.5\",\"active\":%d}\n",active);}
int64_t nowEpoch(){return hostNow?hostNow+(millis()-lastFrame)/1000:0;}
void drawQuotaPoints(float remaining,int originX,int originY,int imageWidth){
 const float scale=imageWidth/1536.0f;
 int x=originX+roundf(644*scale),y=originY+roundf(233*scale),width=roundf(864*scale),height=roundf(194*scale),radius=roundf(95*scale);
 frame.fillRoundRect(x,y,width,height,radius,INK);frame.fillRoundRect(x+2,y+2,width-4,height-4,radius-2,TRACK);
 for(int i=0;i<6;i++){
  int cx=originX+roundf((749+i*132)*scale),cy=originY+roundf(325*scale),r=roundf(49*scale);
  frame.fillCircle(cx,cy,r+2,INK);frame.fillCircle(cx,cy,r,TRACK);
  float fraction=constrain(remaining*6/100-i,0.0f,1.0f);int limit=cx-r+int(roundf((2*r+1)*fraction));
  for(int dy=-r;dy<=r;dy++){
   int half=int(sqrtf(float(r*r-dy*dy))),left=cx-half,right=min(cx+half,limit-1);
   if(right>=left)frame.drawFastHLine(left,cy+dy,right-left+1,YELLOW);
  }
 }
}

bool validBackground(String value){
 if(value=="auto")return true;if(value.length()!=7||value[0]!='#')return false;
 for(int i=1;i<7;i++)if(!isxdigit(value[i]))return false;return true;
}
uint16_t backgroundColor(){
 if(background=="auto")return classic?0x0863:BG;
 uint32_t rgb=strtoul(background.c_str()+1,nullptr,16);return tft.color565(rgb>>16,(rgb>>8)&255,rgb&255);
}
bool isDark(uint16_t color){
 int r=((color>>11)&31)*255/31,g=((color>>5)&63)*255/63,b=(color&31)*255/31;
 return 299*r+587*g+114*b<140000;
}
uint16_t blend(uint16_t color,uint16_t bg,int alpha){
 if(alpha==0)return bg;if(alpha==255)return color;
 int r=(((color>>11)&31)*alpha+((bg>>11)&31)*(255-alpha)+127)/255;
 int g=(((color>>5)&63)*alpha+((bg>>5)&63)*(255-alpha)+127)/255;
 int b=((color&31)*alpha+(bg&31)*(255-alpha)+127)/255;
 return (r<<11)|(g<<5)|b;
}
void drawArtwork(bool five,float remaining,int x,int y,uint16_t bg,bool dark){
 const uint16_t* artwork;const uint8_t* alpha;
 if(five){
  artwork=remaining>=67?vault_five_full:remaining>=34?vault_five_mid:vault_five_empty;
  alpha=remaining>=67?vault_five_full_alpha:remaining>=34?vault_five_mid_alpha:vault_five_empty_alpha;
 }else{
  artwork=remaining>=67?vault_week_full:remaining>=34?vault_week_mid:vault_week_empty;
  alpha=remaining>=67?vault_week_full_alpha:remaining>=34?vault_week_mid_alpha:vault_week_empty_alpha;
 }
 int width=five?FIVE_WIDTH:VAULT_WIDTH,height=five?FIVE_HEIGHT:VAULT_HEIGHT;uint16_t line[VAULT_WIDTH];frame.setSwapBytes(true);
 for(int py=0;py<height;py++){
  for(int px=0;px<width;px++){
   int at=py*width+px,opacity=pgm_read_byte(alpha+at);uint16_t color=pgm_read_word(artwork+at);
   // Embedded lettering above the meter remains readable on dark backgrounds.
   if(dark&&opacity&&px*1536/width>850&&py*1024/height<220){
    int r=((color>>11)&31)*255/31,g=((color>>5)&63)*255/63,b=(color&31)*255/31;
    if(max(r,max(g,b))-min(r,min(g,b))<28){opacity=opacity*(255-min(r,min(g,b)))/255;color=TFT_WHITE;}
   }
   line[px]=blend(color,bg,opacity);
  }
  frame.pushImage(x,y+py,width,1,line);
 }
 frame.setSwapBytes(false);drawQuotaPoints(remaining,x,y,width);
}

void drawUserImage(int group,float remaining,int x,int y,uint16_t bg){
 int state=remaining>=67?0:remaining>=34?1:2;auto &image=userImages[group*3+state];if(!image.pixels)return;
 uint16_t line[VAULT_WIDTH];frame.setSwapBytes(true);
 for(int py=0;py<image.height;py++){
  for(int px=0;px<image.width;px++){
   int at=(py*image.width+px)*3;uint16_t color=image.pixels[at]|(uint16_t(image.pixels[at+1])<<8);line[px]=blend(color,bg,image.pixels[at+2]);
  }
  frame.pushImage(x,y+py,image.width,1,line);
 }
 frame.setSwapBytes(false);
}

String resetTime(String text){
 // The full reset date is available in the desktop app.
 if(text.length()>=5 && text.charAt(text.length()-3)==':')return text.substring(text.length()-5);
 return "--:--";
}
void draw(){
 auto &p=providers[active];uint16_t bg=backgroundColor();bool dark=isDark(bg);uint16_t fg=dark?TFT_WHITE:INK,accent=dark?0x97B7:BLUE;
 frame.fillSprite(bg);bool pendingCustom=false;
 bool current=received&&p.count&&p.status=="ok"&&millis()-lastFrame<25000&&nowEpoch()-p.fetched<=staleAfter;
 if(!received){frame.setTextColor(fg,bg);frame.drawString("USB-Dashboard starten",12,60,2);}
 else if(!p.count){frame.setTextColor(fg,bg);frame.drawString("Bitte am Computer anmelden",12,70,2);}
 else{
  auto &w=p.windows[0];float remaining=constrain(100-w.used,0.0f,100.0f);int left=constrain(int(roundf(remaining)),0,100);
  if(classic){
   frame.setTextColor(fg,bg);frame.drawString(w.label,12,35,2);
   String number=String(left);int width=frame.textWidth(number,6)+frame.textWidth("%",4)+5,x=(320-width)/2;
   frame.setTextColor(accent,bg);frame.drawString(number,x,58,6);frame.drawString("%",x+frame.textWidth(number,6)+5,76,4);
   frame.fillRoundRect(12,117,296,9,4,0x2147);if(left)frame.fillRoundRect(12,117,max(9,int(roundf(296*remaining/100))),9,4,accent);
   frame.setTextColor(fg,bg);frame.drawString("Reset "+resetTime(w.reset),12,143,2);
   if(p.count>1)frame.drawRightString("Woche "+String(int(roundf(100-p.windows[1].used)))+"%",308,143,2);
  }else{
   int weekly=-1,fiveHour=-1;
   for(int i=0;i<p.count;i++){
    if(p.windows[i].label=="WOCHE")weekly=i;
    if(p.windows[i].label=="5 STUNDEN"||p.windows[i].label=="5 Stunden")fiveHour=i;
   }
   if(weekly>=0){
    auto &week=p.windows[weekly];float remaining=constrain(100-week.used,0.0f,100.0f);
    if(custom){int slot=(active==0?0:3)+(remaining>=67?0:remaining>=34?1:2);if(!userImages[slot].pixels)pendingCustom=true;drawUserImage(active==0?0:1,remaining,0,18,bg);}else drawArtwork(false,remaining,0,18,bg,dark);
    if(active==0){frame.setTextColor(dark?0xAD55:MUTED,bg);frame.drawRightString("Reset "+week.reset,314,158,1);}
   }
   if(active==1&&fiveHour>=0){float remaining=constrain(100-p.windows[fiveHour].used,0.0f,100.0f);if(custom){int slot=6+(remaining>=67?0:remaining>=34?1:2);if(!userImages[slot].pixels)pendingCustom=true;drawUserImage(2,remaining,194,86,bg);}else drawArtwork(true,remaining,194,86,bg,dark);}
  }
 }
 frame.setTextColor(accent,bg);frame.drawString(active?"CLAUDE":"CODEX",6,1,2);
 if(pendingCustom){frame.setTextColor(fg,bg);frame.drawRightString("Bilder laden",292,5,1);}
 frame.fillCircle(308,9,4,current?0x24A6:RED);
 frame.drawFastHLine(0,18,320,dark?0x630C:INK);frame.pushSprite(0,0);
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
 if(handleImageCommand(j))return;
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
 String requested=j["background"]|"auto";if(validBackground(requested)&&requested!=background){background=requested;prefs.putString("background",background);}
 custom=String(j["design"]|"vaultboy")=="custom";classic=String(j["design"]|"vaultboy")=="classic";for(int i=0;i<2;i++)providers[i]=incoming[i];staleAfter=constrain(j["staleAfter"]|180,60,3600);hostNow=j["now"]|int64_t(0);lastFrame=millis();received=true;draw();
 Serial.printf("{\"event\":\"applied\",\"firmware\":\"usage-2.5\",\"active\":%d,\"windows\":%d,\"free\":%d,\"codexWindows\":%d,\"claudeWindows\":%d}\n",active,providers[active].count,providers[active].count?int(roundf(100-providers[active].windows[0].used)):-1,providers[0].count,providers[1].count);
}
void setup(){
 pinMode(15,OUTPUT);digitalWrite(15,HIGH);pinMode(0,INPUT_PULLUP);pinMode(14,INPUT_PULLUP);Serial.setRxBufferSize(16384);Serial.begin(115200);
 tft.init();tft.setRotation(3);tft.fillScreen(BG);frame.setColorDepth(16);frame.setAttribute(PSRAM_ENABLE,true);frame.createSprite(320,170);
 prefs.begin("ai-usage",false);background=prefs.getString("background","auto");if(!validBackground(background))background="auto";active=constrain(prefs.getInt("active",0),0,1);input.reserve(4096);draw();hello();
}
void loop(){
 expireImageUpload();
 while(Serial.available()){
  char c=Serial.read();if(c=='\n'){handleLine();input="";}else if(c!='\r'){if(input.length()<8192)input+=c;else input="";}
 }
 uint32_t now=millis();auto a=next.sample(digitalRead(0)==LOW,now),b=previous.sample(digitalRead(14)==LOW,now);
 if(a==PressEvent::Short||b==PressEvent::Short){active=1-active;prefs.putInt("active",active);draw();Serial.printf("{\"event\":\"page\",\"active\":%d}\n",active);}
 if(a==PressEvent::Long)Serial.println("{\"event\":\"refresh\"}");
 if(!received&&now-lastHello>2000){lastHello=now;hello();}
 if(now-lastDraw>1000){lastDraw=now;draw();}delay(3);
}
