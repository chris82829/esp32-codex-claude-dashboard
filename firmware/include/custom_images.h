#pragma once
#include <esp_heap_caps.h>
#include <mbedtls/base64.h>
struct UserImage{uint8_t* pixels=nullptr;String hash;int width=0,height=0;} userImages[9];
struct ImageUpload{uint8_t* pixels=nullptr;String hash;int slot=-1,width=0,height=0;uint32_t size=0,received=0,crc=0,last=0;} imageUpload;
void draw();
void releaseUpload(){if(imageUpload.pixels)heap_caps_free(imageUpload.pixels);imageUpload=ImageUpload();}
void imageError(int slot,const char* reason){Serial.printf("{\"event\":\"image_error\",\"slot\":%d,\"reason\":\"%s\"}\n",slot,reason);}
void imageAck(){Serial.printf("{\"event\":\"image_ack\",\"slot\":%d,\"offset\":%lu}\n",imageUpload.slot,imageUpload.received);}
void imageDone(int slot){Serial.printf("{\"event\":\"image_done\",\"slot\":%d,\"hash\":\"%s\"}\n",slot,userImages[slot].hash.c_str());}
bool validImageHash(String value){if(value.length()!=64)return false;for(int i=0;i<64;i++)if(!isxdigit(value[i]))return false;return true;}
uint32_t imageCRC(const uint8_t* data,uint32_t length){
 uint32_t crc=0xffffffff;for(uint32_t i=0;i<length;i++){crc^=data[i];for(int bit=0;bit<8;bit++)crc=(crc>>1)^(0xedb88320u&uint32_t(-int(crc&1)));}return ~crc;
}
bool handleImageCommand(JsonDocument &j){
 String cmd=j["cmd"]|"";if(!cmd.startsWith("image_"))return false;
 if(cmd=="image_list"){
  JsonDocument out;out["event"]="images";JsonObject slots=out["slots"].to<JsonObject>();
  for(int i=0;i<9;i++)if(userImages[i].pixels)slots[String(i)]=userImages[i].hash;
  serializeJson(out,Serial);Serial.println();return true;
 }
 int slot=j["slot"]|-1;if(slot<0||slot>=9){imageError(slot,"slot");return true;}
 if(cmd=="image_begin"){
  String hash=j["hash"]|"";int width=j["width"]|0,height=j["height"]|0;uint32_t size=j["bytes"]|0u;
  int wantedWidth=slot>=6?126:228,wantedHeight=slot>=6?84:152;
  if(!validImageHash(hash)||width!=wantedWidth||height!=wantedHeight||size!=uint32_t(width*height*3)){imageError(slot,"format");return true;}
  if(userImages[slot].pixels&&userImages[slot].hash==hash){imageDone(slot);return true;}
  if(imageUpload.slot==slot&&imageUpload.hash==hash&&imageUpload.pixels){imageUpload.last=millis();imageAck();return true;}
  releaseUpload();imageUpload.pixels=(uint8_t*)heap_caps_malloc(size,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
  if(!imageUpload.pixels){imageError(slot,"memory");return true;}
  imageUpload.slot=slot;imageUpload.hash=hash;imageUpload.width=width;imageUpload.height=height;imageUpload.size=size;imageUpload.crc=j["crc"]|0u;imageUpload.last=millis();imageAck();return true;
 }
 if(cmd=="image_end"&&userImages[slot].pixels&&userImages[slot].hash==String(j["hash"]|"")){imageDone(slot);return true;}
 if(imageUpload.slot!=slot||!imageUpload.pixels){imageError(slot,"begin_required");return true;}
 imageUpload.last=millis();
 if(cmd=="image_chunk"){
  uint32_t offset=j["offset"]|0xffffffffu;const char* encoded=j["data"]|"";size_t length=0;static uint8_t decoded[3072];
  if(strlen(encoded)>4096||mbedtls_base64_decode(decoded,sizeof(decoded),&length,(const unsigned char*)encoded,strlen(encoded))!=0||!length){imageError(slot,"chunk");return true;}
  if(offset==imageUpload.received&&offset+length<=imageUpload.size){memcpy(imageUpload.pixels+offset,decoded,length);imageUpload.received+=length;}
  imageAck();return true;
 }
 if(cmd=="image_end"){
  if(imageUpload.received!=imageUpload.size||imageUpload.hash!=String(j["hash"]|"")||imageCRC(imageUpload.pixels,imageUpload.size)!=imageUpload.crc){releaseUpload();imageError(slot,"checksum");return true;}
  if(userImages[slot].pixels)heap_caps_free(userImages[slot].pixels);
  userImages[slot].pixels=imageUpload.pixels;userImages[slot].hash=imageUpload.hash;userImages[slot].width=imageUpload.width;userImages[slot].height=imageUpload.height;imageUpload.pixels=nullptr;releaseUpload();imageDone(slot);draw();return true;
 }
 imageError(slot,"command");return true;
}
void expireImageUpload(){if(imageUpload.pixels&&millis()-imageUpload.last>15000)releaseUpload();}
