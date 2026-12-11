// Futu OpenD client for the ESP32, speaking the native OpenD protocol
// (protobuf over TCP framing) over a byte-pipe transport.
//
// The transport is a serial link to a host running a dumb serial<->TCP relay
// (`tools/futu_usb_proxy.py`) to 127.0.0.1:11111. No Futu SDK or OpenD runs
// on the ESP32; all protocol handling and trading logic live here.
//
// SIMULATE only: TrdEnv 0 is hard-coded.
#pragma once

#include <Arduino.h>
#include <Stream.h>

#include <vector>

#include "futu_proto.h"

enum FutuTrdEnv : int32_t { FUTU_TRD_SIMULATE = 0 };
enum FutuTrdMarket : int32_t { FUTU_MKT_HK = 1, FUTU_MKT_US = 2 };
enum FutuTrdSide : int32_t { FUTU_SIDE_BUY = 1, FUTU_SIDE_SELL = 2 };
enum FutuOrderType : int32_t { FUTU_ORDER_NORMAL = 1, FUTU_ORDER_MARKET = 2 };

struct FutuAcc {
  int32_t trdEnv = 0;
  uint64_t accID = 0;
  std::vector<int32_t> markets;
  int32_t simAccType = 0;
};

struct FutuFunds {
  double power = 0;
  double totalAssets = 0;
  double cash = 0;
  double marketVal = 0;
};

struct FutuPosition {
  char code[24] = "";
  double qty = 0;
  double canSellQty = 0;
  double price = 0;
  double val = 0;
  double plVal = 0;
};

struct FutuOrderAck {
  uint64_t orderID = 0;
  char orderIDEx[32] = "";
};

struct FutuOrderInfo {
  uint64_t orderID = 0;
  char code[24] = "";
  int32_t status = 0;
  int32_t side = 0;
  double qty = 0;
  double fillQty = 0;
  double price = 0;
};

// Receives every non-packet byte consumed while waiting for a response, so
// the caller's line parser (heartbeat + commands) never loses input.
typedef void (*FutuTextSink)(char c);

class FutuClient {
 public:
  bool begin(Stream *io, const char *clientID);
  void end();
  void setTextSink(FutuTextSink sink) { textSink_ = sink; }
  bool connected() const { return connected_; }

  bool initConnect();
  bool keepAlive();
  bool getAccList();
  bool getFunds(uint64_t accID, int32_t market);
  bool getPositions(uint64_t accID, int32_t market);
  bool getMaxTrdQtys(uint64_t accID, int32_t market, int32_t orderType,
                     const char *code, double price, double *maxBuy,
                     double *maxSell);
  bool placeLimitOrder(uint64_t accID, int32_t market, const char *code,
                       int32_t side, double qty, double price,
                       const char *remark, FutuOrderAck *ack);
  bool cancelOrder(uint64_t accID, int32_t market, uint64_t orderID);
  bool getOrderList(uint64_t accID, int32_t market);
  // Last price (and previous close) for a US ticker such as "AAPL".
  bool getSnapshot(const char *ticker, double *lastPrice, double *prevClose,
                   bool *suspended);

  // Result of the last request.
  int32_t retType() const { return retType_; }
  const String &retMsg() const { return retMsg_; }
  unsigned long rttMs() const { return rttMs_; }
  const char *lastError() const { return lastError_; }

  // InitConnect results.
  int32_t serverVer() const { return serverVer_; }
  uint64_t loginUserID() const { return loginUserID_; }
  uint64_t connID() const { return connID_; }
  int32_t keepAliveInterval() const { return keepAliveInterval_; }

  std::vector<FutuAcc> accounts;
  FutuFunds funds;
  std::vector<FutuPosition> positions;
  std::vector<FutuOrderInfo> orders;

 private:
  bool sendRequest(uint32_t proto, const PbWriter &body);
  bool waitResponse(uint32_t expectProto, uint8_t *body, size_t cap,
                    size_t *outLen, uint32_t timeoutMs);
  bool request(uint32_t proto, const PbWriter &body, uint32_t timeoutMs);
  bool parseEnvelope(const uint8_t *body, size_t len);
  bool fail(const char *msg);
  void emitText(uint8_t b) {
    if (textSink_) textSink_((char)b);
  }

  Stream *io_ = nullptr;
  uint32_t serial_ = 1;
  uint64_t connID_ = 0;
  bool connected_ = false;
  int32_t serverVer_ = 0;
  uint64_t loginUserID_ = 0;
  int32_t keepAliveInterval_ = 0;
  int32_t retType_ = 0;
  String retMsg_;
  unsigned long rttMs_ = 0;
  char lastError_[96] = "";
  uint8_t rsp_[8192];
  size_t rspLen_ = 0;
  FutuTextSink textSink_ = nullptr;
};
