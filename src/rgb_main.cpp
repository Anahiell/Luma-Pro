#include <Arduino.h>

constexpr uint8_t DATA_PIN = 4;
constexpr uint8_t CLOCK_PIN = 5;

void sendByte(uint8_t value)
{
    for (int i = 7; i >= 0; --i)
    {
        digitalWrite(CLOCK_PIN, LOW);
        digitalWrite(DATA_PIN, (value >> i) & 1);
        delayMicroseconds(2);
        digitalWrite(CLOCK_PIN, HIGH);
        delayMicroseconds(2);
    }

    digitalWrite(CLOCK_PIN, LOW);
}

void sendZero()
{
    for (int i = 0; i < 4; ++i)
        sendByte(0);
}

void setRGB(uint8_t r, uint8_t g, uint8_t b)
{
    uint8_t flag = 0xC0;

    flag |= ((~b & 0xC0) >> 2);
    flag |= ((~g & 0xC0) >> 4);
    flag |= ((~r & 0xC0) >> 6);

    sendZero();

    sendByte(flag);
    sendByte(b);
    sendByte(g);
    sendByte(r);

    sendZero();
}

#include <BLEDevice.h>
#include <BLEServer.h>
#include "unit.h"
#define SERVICE_ID "707a75b2-0ae9-438b-8c7c-945c646c6a93"
#define COLOR_ID "707a75b2-0ae9-438b-8c7c-945c646c6a94"
struct Frame { uint8_t rgb[3]; };
QueueHandle_t incoming;
volatile bool advertiseAgain=false;
class ServerEvents: public BLEServerCallbacks {
    void onDisconnect(BLEServer*) override { advertiseAgain=true; }
};
class ColorEvents: public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic* c) override {
        auto data=c->getValue();
        if(data.size()!=11 || memcmp(data.data(),unit,8)) return;
        Frame f;
        memcpy(f.rgb,data.data()+8,3);
        xQueueOverwrite(incoming,&f);
    }
};
Frame target={},actual={};
uint32_t last=0,usb=0;
bool online=false;
void setup(){
    Serial.begin(115200);
    pinMode(DATA_PIN,OUTPUT);
    pinMode(CLOCK_PIN,OUTPUT);
    setRGB(0,0,0);
    incoming=xQueueCreate(1,sizeof(Frame));
    uint8_t mac[6];
    esp_read_mac(mac,ESP_MAC_WIFI_STA);
    char name[16];
    snprintf(name,sizeof(name),"Luma7-%02X%02X%02X",mac[3],mac[4],mac[5]);
    BLEDevice::init(name);
    auto server=BLEDevice::createServer();
    server->setCallbacks(new ServerEvents());
    auto svc=server->createService(SERVICE_ID);
    auto chr=svc->createCharacteristic(COLOR_ID,BLECharacteristic::PROPERTY_WRITE|BLECharacteristic::PROPERTY_WRITE_NR);
    chr->setCallbacks(new ColorEvents());
    svc->start();
    auto ad=BLEDevice::getAdvertising();
    ad->addServiceUUID(SERVICE_ID);
    ad->setScanResponse(true);
    BLEDevice::startAdvertising();
    Serial.println("RGB READY");
}
void loop(){
    uint32_t now=millis();
    if(advertiseAgain){advertiseAgain=false;BLEDevice::startAdvertising();}
    static char line[32]; static unsigned n=0;
    while(Serial.available()){
        int c=Serial.read();
        if(c=='\n'){
            line[n]=0;n=0;
            int r,g,b;
            if(sscanf(line,"%d,%d,%d",&r,&g,&b)==3){
                target={{uint8_t(constrain(r,0,255)),uint8_t(constrain(g,0,255)),uint8_t(constrain(b,0,255))}};
                online=true;usb=last=now;
            }else if(!strcmp(line,"?")){
                Serial.printf("LUMA %s %u,%u,%u\n",online?"ONLINE":"OFFLINE",actual.rgb[0],actual.rgb[1],actual.rgb[2]);
            }
        }else if(c!='\r' && n<31) line[n++]=char(c);
    }
    Frame f;
    if(xQueueReceive(incoming,&f,0)==pdTRUE && (!usb || now-usb>400)){
        target=f;online=true;last=now;
    }
    if(now-last>1800) online=false;
    static uint32_t tick=0;
    if(now-tick>=10){
        tick=now;
        if(!online){
            const uint8_t colors[][3]={{81,10,1},{70,33,3},{6,49,12},{0,27,42},{32,3,44},{74,2,13}};
            int index=now/3800%6;
            float t=(now%3800)/3800.f;
            t=t*t*(3-2*t);
            for(int i=0;i<3;i++){
                float value=colors[index][i]*(1-t)+colors[(index+1)%6][i]*t;
                target.rgb[i]=uint8_t(value*(.79f+.21f*sinf(now*.0026f)));
            }
        }
        for(int i=0;i<3;i++){
            int diff=int(target.rgb[i])-actual.rgb[i];
            actual.rgb[i]+=online?diff:constrain(diff,-2,2);
        }
        setRGB(actual.rgb[0],actual.rgb[1],actual.rgb[2]);
    }
    delay(1);
}

