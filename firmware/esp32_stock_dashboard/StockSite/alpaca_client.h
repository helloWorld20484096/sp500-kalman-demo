// Minimal Alpaca paper-trading REST client for the ESP32.
//
// Talks HTTPS directly to https://paper-api.alpaca.markets — no gateway,
// no host, no SDK.  Keys live in NVS and are never compiled into the image.
#pragma once

#include <Arduino.h>

#include <vector>

struct AlpacaAccount {
  double cash = 0;
  double equity = 0;
  double buying_power = 0;
  double portfolio_value = 0;
  bool active = false;
};

struct AlpacaPosition {
  char symbol[12] = "";
  double qty = 0;
  double current_price = 0;
  double market_value = 0;
};

struct AlpacaOrder {
  char id[40] = "";
  char symbol[12] = "";
  char status[24] = "";
  double qty = 0;
  double filled_qty = 0;
  double limit_price = 0;
};

class AlpacaClient {
 public:
  void begin(const String &keyId, const String &secret);
  bool ready() const { return key_.length() > 0 && secret_.length() > 0; }

  bool getAccount(AlpacaAccount *out);
  bool getPositions(std::vector<AlpacaPosition> *out);
  bool getOpenOrders(std::vector<AlpacaOrder> *out);
  bool getClock(bool *is_open);
  // Latest trade price per symbol (IEX feed, included in the free plan).
  bool getLastPrices(const std::vector<String> &symbols,
                     std::vector<double> *out);
  bool placeLimitOrder(const char *symbol, const char *side, double qty,
                       double limit_price, AlpacaOrder *out);
  bool cancelOrder(const char *order_id);

  int lastHttp() const { return lastHttp_; }
  const String &lastError() const { return lastError_; }

 private:
  bool request(const char *method, const String &path, const String &body,
               String *out);
  String key_;
  String secret_;
  int lastHttp_ = 0;
  String lastError_;
};
