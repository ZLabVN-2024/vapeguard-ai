#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>

// ESP32 + LCD 20x4 I2C 0x27.
// Hai cam bien analog: MP=GPIO32, MQ=GPIO33.
// LED trang thai: xanh/an toan=GPIO19, do/canh bao=GPIO18.
// Buzzer chu dong=GPIO16, keu theo nhip 10 Hz khi canh bao.
constexpr uint8_t MP_PIN = 32;
constexpr uint8_t MQ_PIN = 33;
constexpr uint8_t LED_XANH_PIN = 19;
constexpr uint8_t LED_DO_PIN = 18;
constexpr uint8_t BUZZER_PIN = 16;
constexpr uint8_t SDA_PIN = 21;
constexpr uint8_t SCL_PIN = 22;
constexpr uint8_t LCD_ADDR = 0x27;
constexpr uint32_t I2C_HZ = 25000;

// Wi-Fi va Firebase Realtime Database REST API (khong dung auth token).
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif
constexpr uint32_t WIFI_CHO_KET_NOI_MS = 10000;
constexpr uint32_t WIFI_THU_LAI_MS = 10000;
constexpr uint32_t FIREBASE_CHU_KY_MS = 5000;
constexpr uint32_t FIREBASE_THU_LAI_NHANH_MS = 1000;

// Bat canh bao neu MP HOAC MQ vuot nguong.
constexpr uint16_t MP_NGUONG_BAO = 3500;
constexpr uint16_t MQ_NGUONG_BAO = 1800;

// Nguong tat thap hon nguong bat de tranh LED nhap nhay gan nguong.
constexpr uint16_t MP_NGUONG_TAT = 3300;
constexpr uint16_t MQ_NGUONG_TAT = 1600;

constexpr uint32_t XAC_NHAN_CANH_BAO_MS = 800;
constexpr uint32_t XAC_NHAN_AN_TOAN_MS = 5000;
constexpr uint32_t KHOI_DONG_MS = 3000;
constexpr uint8_t TAN_SO_BUZZER_HZ = 10;
constexpr uint32_t NUA_CHU_KY_BUZZER_MS = 1000UL / (TAN_SO_BUZZER_HZ * 2UL);
constexpr uint8_t SO_MAU_TRUNG_VI = 21; // Phai la so le.
constexpr uint8_t HE_SO_LOC_EMA = 8;    // Tang de muot hon, giam de nhanh hon.

LiquidCrystal_I2C lcd(LCD_ADDR, 20, 4);

enum class TrangThai : uint8_t { KHOI_DONG, AN_TOAN, CANH_BAO };

struct DuLieuCamBien {
  uint16_t mp = 0;       // Gia tri da loc, dung cho LCD va canh bao.
  uint16_t mq = 0;
  uint16_t mpTucThoi = 0;
  uint16_t mqTucThoi = 0;
  bool hopLe = false;
};

DuLieuCamBien duLieu;
TrangThai trangThai = TrangThai::KHOI_DONG;
bool i2cSanSang = false;
bool lcdSanSang = false;
bool canhBaoDaChot = false;
bool mpVuotNguong = false;
bool mqVuotNguong = false;
char dongCu[4][21] = {{0}, {0}, {0}, {0}};
uint32_t batDauLuc = 0;
uint32_t nguyHiemTuLuc = 0;
uint32_t anToanTuLuc = 0;
uint32_t lanDocADCCuoi = 0;
uint32_t lanCapNhatLCDCuoi = 0;
uint32_t lanGhiSerialCuoi = 0;
uint32_t lanDoiBuzzerCuoi = 0;
bool buzzerDangBat = false;
uint32_t lanThuWiFiCuoi = 0;
uint32_t batDauKetNoiWiFiLuc = 0;
uint32_t lanThuFirebaseCuoi = 0;
uint32_t lanGuiFirebaseThanhCong = 0;
bool wifiDaBaoKetNoi = false;
bool wifiDangChoLanDau = true;
bool cheDoOffline = false;
bool firebaseDaGuiLanDau = false;
bool viPhamDaGui = false;

bool kiemTraI2C(uint8_t diaChi) {
  Wire.beginTransmission(diaChi);
  return Wire.endTransmission() == 0;
}

uint16_t docTrungViADC(uint8_t chan) {
  uint16_t mau[SO_MAU_TRUNG_VI];

  // Bo lan doc dau sau khi chuyen kenh ADC de giam nhieu bo ghep kenh.
  analogRead(chan);
  delayMicroseconds(150);
  for (uint8_t i = 0; i < SO_MAU_TRUNG_VI; ++i) {
    mau[i] = analogRead(chan);
    delayMicroseconds(150);
  }

  // Sap xep chen, phu hop voi mang nho 21 phan tu.
  for (uint8_t i = 1; i < SO_MAU_TRUNG_VI; ++i) {
    const uint16_t giaTri = mau[i];
    int8_t j = i - 1;
    while (j >= 0 && mau[j] > giaTri) {
      mau[j + 1] = mau[j];
      --j;
    }
    mau[j + 1] = giaTri;
  }
  return mau[SO_MAU_TRUNG_VI / 2];
}

void docCamBien() {
  // Doc tung kenh thanh mot khoi de tranh xuyen nhieu ADC cua ESP32.
  duLieu.mpTucThoi = docTrungViADC(MP_PIN);
  duLieu.mqTucThoi = docTrungViADC(MQ_PIN);

  if (!duLieu.hopLe) {
    duLieu.mp = duLieu.mpTucThoi;
    duLieu.mq = duLieu.mqTucThoi;
  } else {
    duLieu.mp = (uint32_t(duLieu.mp) * (HE_SO_LOC_EMA - 1) +
                 duLieu.mpTucThoi + HE_SO_LOC_EMA / 2) /
                HE_SO_LOC_EMA;
    duLieu.mq = (uint32_t(duLieu.mq) * (HE_SO_LOC_EMA - 1) +
                 duLieu.mqTucThoi + HE_SO_LOC_EMA / 2) /
                HE_SO_LOC_EMA;
  }
  duLieu.hopLe = true;
}

void capNhatPhatHien() {
  const uint32_t hienTai = millis();

  // Khi da canh bao, dung nguong tat thap hon de tao hysteresis.
  const uint16_t mpNguong = canhBaoDaChot ? MP_NGUONG_TAT : MP_NGUONG_BAO;
  const uint16_t mqNguong = canhBaoDaChot ? MQ_NGUONG_TAT : MQ_NGUONG_BAO;
  mpVuotNguong = duLieu.hopLe && duLieu.mp >= mpNguong;
  mqVuotNguong = duLieu.hopLe && duLieu.mq >= mqNguong;

  // Dieu kien OR: chi can MP hoac MQ vuot nguong.
  const bool coCanhBao = mpVuotNguong || mqVuotNguong;
  if (coCanhBao) {
    anToanTuLuc = 0;
    if (nguyHiemTuLuc == 0) nguyHiemTuLuc = hienTai;
    if (hienTai - nguyHiemTuLuc >= XAC_NHAN_CANH_BAO_MS)
      canhBaoDaChot = true;
  } else {
    nguyHiemTuLuc = 0;
    if (canhBaoDaChot) {
      if (anToanTuLuc == 0) anToanTuLuc = hienTai;
      if (hienTai - anToanTuLuc >= XAC_NHAN_AN_TOAN_MS) {
        canhBaoDaChot = false;
        anToanTuLuc = 0;
      }
    }
  }

  if (canhBaoDaChot) trangThai = TrangThai::CANH_BAO;
  else if (hienTai - batDauLuc < KHOI_DONG_MS || !duLieu.hopLe)
    trangThai = TrangThai::KHOI_DONG;
  else
    trangThai = TrangThai::AN_TOAN;
}

void ghiLED(uint8_t chan, bool bat) {
  digitalWrite(chan, bat ? HIGH : LOW);
}

void capNhatLED() {
  switch (trangThai) {
    case TrangThai::AN_TOAN:
      ghiLED(LED_XANH_PIN, true);
      ghiLED(LED_DO_PIN, false);
      break;
    case TrangThai::CANH_BAO:
      ghiLED(LED_XANH_PIN, false);
      ghiLED(LED_DO_PIN, true);
      break;
    default:
      ghiLED(LED_XANH_PIN, false);
      ghiLED(LED_DO_PIN, false);
      break;
  }
}

void tatBuzzer() {
  buzzerDangBat = false;
  digitalWrite(BUZZER_PIN, LOW);
}

void capNhatBuzzer() {
  if (trangThai != TrangThai::CANH_BAO) {
    tatBuzzer();
    lanDoiBuzzerCuoi = millis();
    return;
  }

  const uint32_t hienTai = millis();
  if (hienTai - lanDoiBuzzerCuoi < NUA_CHU_KY_BUZZER_MS) return;
  lanDoiBuzzerCuoi = hienTai;
  buzzerDangBat = !buzzerDangBat;
  digitalWrite(BUZZER_PIN, buzzerDangBat ? HIGH : LOW);
}

void batDauKetNoiWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.persistent(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_TEN, WIFI_MAT_KHAU);
  batDauKetNoiWiFiLuc = lanThuWiFiCuoi = millis();
  wifiDangChoLanDau = true;
  cheDoOffline = false;
  Serial.println("[WIFI] Dang ket noi...");
}

void duyTriWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!wifiDaBaoKetNoi) {
      wifiDaBaoKetNoi = true;
      wifiDangChoLanDau = false;
      cheDoOffline = false;
      Serial.printf("[WIFI] Da ket noi. IP=%s RSSI=%d dBm\n",
                    WiFi.localIP().toString().c_str(), WiFi.RSSI());
    }
    return;
  }

  if (wifiDaBaoKetNoi) {
    wifiDaBaoKetNoi = false;
    cheDoOffline = true;
    Serial.println("[WIFI] Mat ket noi; he thong van giam sat tai cho.");
  }
  const uint32_t hienTai = millis();
  if (wifiDangChoLanDau &&
      hienTai - batDauKetNoiWiFiLuc >= WIFI_CHO_KET_NOI_MS) {
    wifiDangChoLanDau = false;
    cheDoOffline = true;
    Serial.println("[WIFI] Khong ket noi duoc; chuyen sang CHE DO OFFLINE.");
  }
  if (hienTai - lanThuWiFiCuoi < WIFI_THU_LAI_MS) return;
  lanThuWiFiCuoi = hienTai;
  Serial.println("[WIFI] Dang thu ket noi lai...");
  WiFi.disconnect();
  WiFi.begin(WIFI_TEN, WIFI_MAT_KHAU);
}

const char *tenTrangThaiFirebase() {
  switch (trangThai) {
    case TrangThai::AN_TOAN: return "AN_TOAN";
    case TrangThai::CANH_BAO: return "CANH_BAO";
    default: return "KHOI_DONG";
  }
}

bool guiDuLieuFirebase() {
  if (WiFi.status() != WL_CONNECTED) return false;

  char json[512];
  const bool viPham = canhBaoDaChot;
  const char *lyDo = viPham ? "PHAT_HIEN_KHOI_HOAC_VAPE" : "KHONG_VI_PHAM";
  snprintf(json, sizeof(json),
           "{"
           "\"ten\":\"Phong hoc 1\","
           "\"vi_pham\":%s,"
           "\"trang_thai\":\"%s\","
           "\"ly_do\":\"%s\","
           "\"mp\":%u,\"mq\":%u,"
           "\"nguong_mp\":%u,\"nguong_mq\":%u,"
           "\"led_do\":%s,\"buzzer\":%s,"
           "\"wifi_rssi\":%d,"
           "\"thoi_gian_chay_ms\":%lu,"
           "\"cap_nhat_luc\":{\".sv\":\"timestamp\"}"
           "}",
           viPham ? "true" : "false", tenTrangThaiFirebase(), lyDo,
           duLieu.mp, duLieu.mq, MP_NGUONG_BAO, MQ_NGUONG_BAO,
           viPham ? "true" : "false", viPham ? "true" : "false",
           WiFi.RSSI(), (unsigned long)millis());

  WiFiClientSecure tls;
  // Van dung HTTPS/TLS, nhung bo kiem tra CA de ESP32 khong can dong ho/chung thu.
  tls.setInsecure();
  HTTPClient http;
  http.setConnectTimeout(4000);
  http.setTimeout(4000);
  if (!http.begin(tls, FIREBASE_URL)) {
    Serial.println("[FIREBASE] Khong khoi tao duoc ket noi HTTPS.");
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  const int maHTTP = http.PATCH(reinterpret_cast<uint8_t *>(json), strlen(json));
  const bool thanhCong = maHTTP == HTTP_CODE_OK || maHTTP == HTTP_CODE_NO_CONTENT;
  if (thanhCong) {
    Serial.printf("[FIREBASE] Da cap nhat /phong_hoc_1, vi_pham=%s\n",
                  viPham ? "true" : "false");
  } else {
    const String phanHoi = http.getString();
    Serial.printf("[FIREBASE] Loi HTTP %d: %s\n", maHTTP, phanHoi.c_str());
  }
  http.end();
  return thanhCong;
}

void guiFirebaseNeuCan() {
  if (WiFi.status() != WL_CONNECTED) return;
  const uint32_t hienTai = millis();
  const bool trangThaiThayDoi = !firebaseDaGuiLanDau ||
                                viPhamDaGui != canhBaoDaChot;
  const uint32_t choToiThieu = trangThaiThayDoi
                                  ? FIREBASE_THU_LAI_NHANH_MS
                                  : FIREBASE_CHU_KY_MS;
  if (hienTai - lanThuFirebaseCuoi < choToiThieu) return;
  lanThuFirebaseCuoi = hienTai;
  if (!guiDuLieuFirebase()) return;

  firebaseDaGuiLanDau = true;
  viPhamDaGui = canhBaoDaChot;
  lanGuiFirebaseThanhCong = hienTai;
}

void khoiTaoLCD() {
  lcdSanSang = false;
  if (!kiemTraI2C(LCD_ADDR)) {
    Serial.println("[LCD] Khong tim thay LCD tai 0x27. Gui ky tu L de thu lai.");
    return;
  }
  lcd.begin(20, 4);
  Wire.setClock(I2C_HZ);
  lcd.backlight();
  lcd.display();
  lcd.noBlink();
  lcd.noCursor();
  lcd.leftToRight();
  lcd.noAutoscroll();
  lcd.clear();
  memset(dongCu, 0, sizeof(dongCu));
  lcdSanSang = true;
  Serial.println("[LCD] Da khoi tao LCD 20x4 tai 0x27.");
}

void veDong(uint8_t hang, const char *noiDung) {
  if (!lcdSanSang || hang >= 4) return;
  char dong[21];
  snprintf(dong, sizeof(dong), "%-20.20s", noiDung);
  if (strcmp(dongCu[hang], dong) == 0) return;

  uint8_t cot = 0;
  while (cot < 20) {
    if (dongCu[hang][cot] == dong[cot]) {
      ++cot;
      continue;
    }
    lcd.setCursor(cot, hang);
    do {
      lcd.write(uint8_t(dong[cot]));
      delayMicroseconds(400);
      ++cot;
    } while (cot < 20 && dongCu[hang][cot] != dong[cot]);
  }
  memcpy(dongCu[hang], dong, sizeof(dong));
}

void canGiua(char *ketQua, const char *noiDung) {
  const size_t doDai = min(size_t(20), strlen(noiDung));
  const uint8_t leTrai = (20 - doDai) / 2;
  memset(ketQua, ' ', 20);
  memcpy(ketQua + leTrai, noiDung, doDai);
  ketQua[20] = '\0';
}

void capNhatLCD() {
  char dong[21];
  char dongCanGiua[21];
  veDong(0, "GIAM SAT KHOI & VAPE"); // Du 20 ky tu.

  if (wifiDangChoLanDau) {
    canGiua(dongCanGiua, "DANG KET NOI WIFI");
    veDong(1, dongCanGiua);
    canGiua(dongCanGiua, "DANG THIET LAP MANG");
    veDong(2, dongCanGiua);
    canGiua(dongCanGiua, "VUI LONG CHO...");
    veDong(3, dongCanGiua);
    return;
  }

  if (duLieu.hopLe)
    snprintf(dong, sizeof(dong), "MP:%4u    NG:%4u", duLieu.mp, MP_NGUONG_BAO);
  else
    strcpy(dong, "MP:----    NG:3500");
  veDong(1, dong);

  if (duLieu.hopLe)
    snprintf(dong, sizeof(dong), "MQ:%4u    NG:%4u", duLieu.mq, MQ_NGUONG_BAO);
  else
    strcpy(dong, "MQ:----    NG:1800");
  veDong(2, dong);

  switch (trangThai) {
    case TrangThai::AN_TOAN:
      if (cheDoOffline || WiFi.status() != WL_CONNECTED)
        strcpy(dong, "AN TOAN | OFFLINE");
      else
        strcpy(dong, "TRANG THAI: AN TOAN");
      break;
    case TrangThai::CANH_BAO:
      strcpy(dong, "PHAT HIEN KHOI/VAPE!");
      break;
    default:
      strcpy(dong, "DANG KHOI DONG...");
      break;
  }
  canGiua(dongCanGiua, dong);
  veDong(3, dongCanGiua);
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(MP_PIN, INPUT);
  pinMode(MQ_PIN, INPUT);
  pinMode(LED_XANH_PIN, OUTPUT);
  pinMode(LED_DO_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  ghiLED(LED_XANH_PIN, false);
  ghiLED(LED_DO_PIN, false);
  tatBuzzer();

  analogReadResolution(12);
  analogSetPinAttenuation(MP_PIN, ADC_11db);
  analogSetPinAttenuation(MQ_PIN, ADC_11db);

  Serial.println("\nHE THONG GIAM SAT KHOI/VAPE - ESP32");
  Serial.println("MP=D32 | MQ=D33 | LED XANH=D19 | LED DO=D18 | BUZZER=D16");
  batDauKetNoiWiFi();
  i2cSanSang = Wire.begin(SDA_PIN, SCL_PIN, I2C_HZ);
  if (!i2cSanSang) {
    Serial.println("[I2C] Khoi tao that bai. Kiem tra SDA21/SCL22.");
    return;
  }
  Wire.setTimeOut(100);
  khoiTaoLCD();
  veDong(0, "GIAM SAT KHOI & VAPE");
  veDong(1, "   DANG KHOI DONG");
  veDong(2, "   DOC MP VA MQ");
  veDong(3, "      XIN CHO");

  docCamBien();
  batDauLuc = millis();
  lanDocADCCuoi = lanCapNhatLCDCuoi = millis();
  capNhatPhatHien();
  capNhatLCD();

  Serial.println("Lenh: L = khoi tao lai LCD");
  Serial.printf("Dieu kien OR: MP >= %u HOAC MQ >= %u -> CANH BAO\n",
                MP_NGUONG_BAO, MQ_NGUONG_BAO);
  Serial.printf("Tat canh bao: MP < %u VA MQ < %u trong %lu ms\n",
                MP_NGUONG_TAT, MQ_NGUONG_TAT,
                (unsigned long)XAC_NHAN_AN_TOAN_MS);
  Serial.printf("Buzzer D16: nhip %u Hz khi co canh bao\n", TAN_SO_BUZZER_HZ);
}

void loop() {
  duyTriWiFi();
  if (!i2cSanSang) {
    delay(10);
    return;
  }

  while (Serial.available()) {
    const char kyTu = Serial.read();
    if (kyTu == 'l' || kyTu == 'L') {
      khoiTaoLCD();
      capNhatLCD();
    }
  }

  const uint32_t hienTai = millis();
  if (hienTai - lanDocADCCuoi >= 200UL) {
    lanDocADCCuoi = hienTai;
    docCamBien();
  }

  capNhatPhatHien();
  capNhatLED();
  capNhatBuzzer();
  guiFirebaseNeuCan();

  if (hienTai - lanCapNhatLCDCuoi >= 400UL) {
    lanCapNhatLCDCuoi = hienTai;
    capNhatLCD();
  }

  if (hienTai - lanGhiSerialCuoi >= 1000UL) {
    lanGhiSerialCuoi = hienTai;
    const char *tenTrangThai = trangThai == TrangThai::AN_TOAN ? "AN_TOAN" :
                               trangThai == TrangThai::CANH_BAO ? "CANH_BAO" :
                               "KHOI_DONG";
    Serial.printf("TRANG_THAI=%s | MP tuc_thoi/loc=%u/%u nguong=%u | "
                  "MQ tuc_thoi/loc=%u/%u nguong=%u | OR=%u\n",
                  tenTrangThai, duLieu.mpTucThoi, duLieu.mp, MP_NGUONG_BAO,
                  duLieu.mqTucThoi, duLieu.mq, MQ_NGUONG_BAO,
                  mpVuotNguong || mqVuotNguong);
  }

  delay(2);
}
