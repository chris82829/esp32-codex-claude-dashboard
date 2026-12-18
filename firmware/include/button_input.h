#pragma once
#include <cstdint>

enum class PressEvent {None,Short,Long};
class DebouncedButton {
 public:
  explicit DebouncedButton(bool longPress=false):longPress_(longPress){}
  PressEvent sample(bool pressed,uint32_t now){
    if(pressed!=raw_){raw_=pressed;changed_=now;}
    if(raw_!=stable_&&uint32_t(now-changed_)>=35){
      stable_=raw_;
      if(stable_){down_=now;longSent_=false;}
      else if(!longSent_)return PressEvent::Short;
    }
    if(stable_&&raw_&&longPress_&&!longSent_&&uint32_t(now-down_)>=2000){longSent_=true;return PressEvent::Long;}
    return PressEvent::None;
  }
 private:
  bool longPress_,raw_=false,stable_=false,longSent_=false;
  uint32_t changed_=0,down_=0;
};
