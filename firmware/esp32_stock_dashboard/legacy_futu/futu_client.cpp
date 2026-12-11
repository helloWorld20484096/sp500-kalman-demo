#include "futu_client.h"

#include <mbedtls/sha1.h>

namespace {

constexpr size_t kHeadLen = 44;
constexpr uint8_t kProtoFmtProtobuf = 0;
constexpr uint8_t kApiProtoVer = 0;
constexpr int32_t kClientVer = 300;  // OpenD 10.x SDK client version

// Futu protocol ids used by this client.
enum : uint32_t {
  PID_INIT_CONNECT = 1001,
  PID_KEEP_ALIVE = 1004,
  PID_TRD_GET_ACC_LIST = 2001,
  PID_TRD_GET_FUNDS = 2101,
  PID_TRD_GET_POSITION_LIST = 2102,
  PID_TRD_GET_MAX_TRD_QTYS = 2111,
  PID_TRD_GET_ORDER_LIST = 2201,
  PID_TRD_PLACE_ORDER = 2202,
  PID_TRD_MODIFY_ORDER = 2205,
  PID_QOT_GET_SECURITY_SNAPSHOT = 3203,
};

void sha1(const uint8_t *data, size_t len, uint8_t out[20]) {
  mbedtls_sha1_context ctx;
  mbedtls_sha1_init(&ctx);
  mbedtls_sha1_starts(&ctx);
  mbedtls_sha1_update(&ctx, data, len);
  mbedtls_sha1_finish(&ctx, out);
  mbedtls_sha1_free(&ctx);
}

void putU32(uint8_t *p, uint32_t v) {
  p[0] = (uint8_t)v;
  p[1] = (uint8_t)(v >> 8);
  p[2] = (uint8_t)(v >> 16);
  p[3] = (uint8_t)(v >> 24);
}

uint32_t getU32(const uint8_t *p) {
  return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
         ((uint32_t)p[3] << 24);
}

// Builds the 44-byte packet header.
void buildHead(uint8_t *h, uint32_t proto, uint32_t serial, uint32_t bodyLen,
               const uint8_t sha[20]) {
  memset(h, 0, kHeadLen);
  h[0] = 'F';
  h[1] = 'T';
  putU32(h + 2, proto);
  h[6] = kProtoFmtProtobuf;
  h[7] = kApiProtoVer;
  putU32(h + 8, serial);
  putU32(h + 12, bodyLen);
  memcpy(h + 16, sha, 20);
}

// ---- message builders -------------------------------------------------------

void buildTrdHeader(PbWriter &w, uint64_t accID, int32_t market) {
  w.fieldInt32(1, FUTU_TRD_SIMULATE);
  w.fieldVarint(2, accID);
  w.fieldInt32(3, market);
}

}  // namespace

bool FutuClient::fail(const char *msg) {
  strncpy(lastError_, msg, sizeof(lastError_) - 1);
  lastError_[sizeof(lastError_) - 1] = 0;
  return false;
}

bool FutuClient::begin(Stream *io, const char *clientID) {
  io_ = io;
  (void)clientID;
  connected_ = false;
  connID_ = 0;
  serial_ = 1;
  accounts.clear();
  positions.clear();
  funds = FutuFunds{};
  return true;
}

void FutuClient::end() {
  connected_ = false;
  connID_ = 0;
}

bool FutuClient::sendRequest(uint32_t proto, const PbWriter &body) {
  if (!io_) return fail("no transport");
  if (!body.ok()) return fail("request too large");
  uint8_t sha[20];
  sha1(body.data(), body.size(), sha);
  uint8_t head[kHeadLen];
  buildHead(head, proto, serial_++, (uint32_t)body.size(), sha);
  if (io_->write(head, kHeadLen) != kHeadLen) return fail("write head");
  if (body.size() && io_->write(body.data(), body.size()) != body.size())
    return fail("write body");
  io_->flush();
  return true;
}

bool FutuClient::waitResponse(uint32_t expectProto, uint8_t *body, size_t cap,
                              size_t *outLen, uint32_t timeoutMs) {
  const unsigned long deadline = millis() + timeoutMs;
  uint8_t head[kHeadLen];
  // Scan for the b"FT" magic; the host relay also sends ASCII beacons.
  while (millis() < deadline) {
    if (!io_->available()) { yield(); continue; }
    int c = io_->read();
    if (c != 'F') {
      emitText((uint8_t)c);
      continue;
    }
    unsigned long d2 = millis() + 200;
    while (!io_->available() && millis() < d2) yield();
    if (!io_->available()) {
      emitText('F');
      continue;
    }
    int c2 = io_->read();
    if (c2 != 'T') {
      emitText('F');
      emitText((uint8_t)c2);
      continue;
    }

    size_t got = 2;
    const unsigned long hdrDeadline = millis() + 400;
    while (got < kHeadLen && millis() < hdrDeadline) {
      if (!io_->available()) { yield(); continue; }
      head[got++] = (uint8_t)io_->read();
    }
    if (got < kHeadLen) {
      // False magic (e.g. ASCII); hand the bytes back to the line parser.
      emitText('F');
      emitText('T');
      for (size_t i = 2; i < got; i++) emitText(head[i]);
      continue;
    }

    uint32_t proto = getU32(head + 2);
    uint32_t serial = getU32(head + 8);
    uint32_t blen = getU32(head + 12);
    if (head[6] != kProtoFmtProtobuf || proto < 1000 || proto > 3999 ||
        blen > cap) {
      for (size_t i = 0; i < kHeadLen; i++) emitText(head[i]);
      continue;  // false positive in the byte stream
    }
    if (proto != expectProto) {
      // Ignore unrelated packets (e.g. a late keep-alive response).
      size_t left = blen;
      while (left && millis() < deadline) {
        while (!io_->available() && millis() < deadline) yield();
        if (!io_->available()) break;
        io_->read();
        left--;
      }
      (void)serial;
      continue;
    }

    size_t gotBody = 0;
    while (gotBody < blen && millis() < deadline) {
      if (!io_->available()) { yield(); continue; }
      body[gotBody++] = (uint8_t)io_->read();
    }
    if (gotBody < blen) return fail("truncated body");

    uint8_t sha[20];
    sha1(body, blen, sha);
    if (memcmp(sha, head + 16, 20) != 0) return fail("sha1 mismatch");
    *outLen = blen;
    return true;
  }
  return fail("timeout");
}

bool FutuClient::parseEnvelope(const uint8_t *body, size_t len) {
  PbField f;
  retType_ = -400;
  retMsg_ = "";
  if (PbReader::findField(body, len, 1, f)) retType_ = PbReader::asInt32(f);
  if (PbReader::findField(body, len, 2, f)) {
    char tmp[192];
    size_t n = f.len < sizeof(tmp) - 1 ? f.len : sizeof(tmp) - 1;
    memcpy(tmp, f.data, n);
    tmp[n] = 0;
    retMsg_ = tmp;
  }
  return retType_ == 0;
}

bool FutuClient::request(uint32_t proto, const PbWriter &body,
                         uint32_t timeoutMs) {
  const unsigned long start = millis();
  if (!sendRequest(proto, body)) return false;
  if (!waitResponse(proto, rsp_, sizeof(rsp_), &rspLen_, timeoutMs)) return false;
  rttMs_ = millis() - start;
  const bool ok = parseEnvelope(rsp_, rspLen_);
  if (ok) {
    lastError_[0] = 0;
  } else {
    snprintf(lastError_, sizeof(lastError_), "retType=%d %s", (int)retType_,
             retMsg_.c_str());
  }
  return ok;
}

bool FutuClient::initConnect() {
  uint8_t c2sBuf[128];
  uint8_t reqBuf[160];
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldInt32(1, kClientVer);
  c2s.fieldString(2, "esp32-stock");
  c2s.fieldInt32(4, 0);  // PacketEncAlgo_None
  c2s.fieldInt32(5, 0);  // ProtoFmt_Protobuf
  c2s.fieldString(6, "C++");
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_INIT_CONNECT, req, 3000)) return false;

  PbField s2c;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  PbField f;
  if (PbReader::findField(s2c.data, s2c.len, 1, f)) serverVer_ = PbReader::asInt32(f);
  if (PbReader::findField(s2c.data, s2c.len, 2, f)) loginUserID_ = f.u64;
  if (PbReader::findField(s2c.data, s2c.len, 3, f)) connID_ = f.u64;
  if (PbReader::findField(s2c.data, s2c.len, 5, f))
    keepAliveInterval_ = PbReader::asInt32(f);
  connected_ = connID_ != 0;
  return connected_;
}

bool FutuClient::keepAlive() {
  uint8_t c2sOnly[32];
  uint8_t reqBuf[64];
  PbWriter c(c2sOnly, sizeof(c2sOnly));
  c.fieldVarint(1, (uint64_t)millis());
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c);
  return request(PID_KEEP_ALIVE, req, 2000);
}

bool FutuClient::getAccList() {
  uint8_t c2sBuf[64];
  uint8_t reqBuf[96];
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldVarint(1, 0);   // userID (unused)
  c2s.fieldInt32(2, 1);    // TrdCategory_Security
  c2s.fieldBool(3, true);  // needGeneralSecAccount
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_TRD_GET_ACC_LIST, req, 5000)) return false;

  accounts.clear();
  PbField s2c;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  PbReader r(s2c.data, s2c.len);
  PbField f;
  while (r.next(f)) {
    if (f.id != 1 || f.wire != 2) continue;
    FutuAcc acc;
    PbReader ar(f.data, f.len);
    PbField af;
    while (ar.next(af)) {
      switch (af.id) {
        case 1: acc.trdEnv = PbReader::asInt32(af); break;
        case 2: acc.accID = af.u64; break;
        case 3: acc.markets.push_back(PbReader::asInt32(af)); break;
        case 7: acc.simAccType = PbReader::asInt32(af); break;
      }
    }
    accounts.push_back(acc);
  }
  return true;
}

bool FutuClient::getFunds(uint64_t accID, int32_t market) {
  uint8_t hBuf[32];
  uint8_t c2sBuf[64];
  uint8_t reqBuf[96];
  PbWriter h(hBuf, sizeof(hBuf));
  buildTrdHeader(h, accID, market);
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, h);
  c2s.fieldBool(2, true);  // refreshCache
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_TRD_GET_FUNDS, req, 5000)) return false;

  PbField s2c, fundsF, f;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  if (!PbReader::findField(s2c.data, s2c.len, 2, fundsF)) return fail("no funds");
  FutuFunds out;
  if (PbReader::findField(fundsF.data, fundsF.len, 1, f)) out.power = PbReader::asDouble(f);
  if (PbReader::findField(fundsF.data, fundsF.len, 2, f)) out.totalAssets = PbReader::asDouble(f);
  if (PbReader::findField(fundsF.data, fundsF.len, 3, f)) out.cash = PbReader::asDouble(f);
  if (PbReader::findField(fundsF.data, fundsF.len, 4, f)) out.marketVal = PbReader::asDouble(f);
  funds = out;
  return true;
}

bool FutuClient::getPositions(uint64_t accID, int32_t market) {
  uint8_t hBuf[32];
  uint8_t c2sBuf[64];
  uint8_t reqBuf[96];
  PbWriter h(hBuf, sizeof(hBuf));
  buildTrdHeader(h, accID, market);
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, h);
  c2s.fieldBool(5, true);  // refreshCache
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_TRD_GET_POSITION_LIST, req, 5000)) return false;

  positions.clear();
  PbField s2c;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  PbReader r(s2c.data, s2c.len);
  PbField f;
  while (r.next(f)) {
    if (f.id != 2 || f.wire != 2) continue;  // S2C.positionList
    FutuPosition p;
    PbReader pr(f.data, f.len);
    PbField pf;
    while (pr.next(pf)) {
      switch (pf.id) {
        case 3:
          if (pf.len < sizeof(p.code)) {
            memcpy(p.code, pf.data, pf.len);
            p.code[pf.len] = 0;
          }
          break;
        case 5: p.qty = PbReader::asDouble(pf); break;
        case 6: p.canSellQty = PbReader::asDouble(pf); break;
        case 7: p.price = PbReader::asDouble(pf); break;
        case 9: p.val = PbReader::asDouble(pf); break;
        case 10: p.plVal = PbReader::asDouble(pf); break;
      }
    }
    positions.push_back(p);
  }
  return true;
}

bool FutuClient::getMaxTrdQtys(uint64_t accID, int32_t market,
                               int32_t orderType, const char *code,
                               double price, double *maxBuy, double *maxSell) {
  uint8_t hBuf[32];
  uint8_t c2sBuf[160];
  uint8_t reqBuf[192];
  PbWriter h(hBuf, sizeof(hBuf));
  buildTrdHeader(h, accID, market);
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, h);
  c2s.fieldInt32(2, orderType);
  c2s.fieldString(3, strncmp(code, "US.", 3) == 0 ? code + 3 : code);
  c2s.fieldDouble(4, price);
  c2s.fieldInt32(8, 2);  // TrdSecMarket_US
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_TRD_GET_MAX_TRD_QTYS, req, 5000)) return false;

  PbField s2c, qtyF, f;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  if (!PbReader::findField(s2c.data, s2c.len, 2, qtyF)) return fail("no qtys");
  if (PbReader::findField(qtyF.data, qtyF.len, 1, f)) *maxBuy = PbReader::asDouble(f);
  if (PbReader::findField(qtyF.data, qtyF.len, 3, f)) *maxSell = PbReader::asDouble(f);
  return true;
}

bool FutuClient::placeLimitOrder(uint64_t accID, int32_t market,
                                 const char *code, int32_t side, double qty,
                                 double price, const char *remark,
                                 FutuOrderAck *ack) {
  uint8_t pkBuf[32];
  uint8_t hBuf[32];
  uint8_t c2sBuf[256];
  uint8_t reqBuf[288];

  PbWriter pk(pkBuf, sizeof(pkBuf));
  pk.fieldVarint(1, connID_);
  pk.fieldVarint(2, serial_++);  // replay-protection nonce

  PbWriter h(hBuf, sizeof(hBuf));
  buildTrdHeader(h, accID, market);

  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, pk);
  c2s.fieldMessage(2, h);
  c2s.fieldInt32(3, side);
  c2s.fieldInt32(4, FUTU_ORDER_NORMAL);
  // Trade API wants the bare ticker plus secMarket, not "US.AAPL".
  c2s.fieldString(5, strncmp(code, "US.", 3) == 0 ? code + 3 : code);
  c2s.fieldDouble(6, qty);
  c2s.fieldDouble(7, price);
  c2s.fieldInt32(10, 2);  // TrdSecMarket_US
  if (remark && *remark) c2s.fieldString(11, remark);
  c2s.fieldInt32(12, 0);  // TimeInForce_DAY

  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_TRD_PLACE_ORDER, req, 8000)) return false;

  PbField s2c, f;
  if (ack) {
    *ack = FutuOrderAck{};
    if (PbReader::findField(rsp_, rspLen_, 4, s2c)) {
      if (PbReader::findField(s2c.data, s2c.len, 2, f)) ack->orderID = f.u64;
      if (PbReader::findField(s2c.data, s2c.len, 3, f) &&
          f.len < sizeof(ack->orderIDEx)) {
        memcpy(ack->orderIDEx, f.data, f.len);
      }
    }
  }
  return true;
}

bool FutuClient::getSnapshot(const char *ticker, double *lastPrice,
                             double *prevClose, bool *suspended) {
  uint8_t secBuf[64];
  uint8_t c2sBuf[96];
  uint8_t reqBuf[128];
  PbWriter sec(secBuf, sizeof(secBuf));
  sec.fieldInt32(1, 11);  // QotMarket_US_Security
  sec.fieldString(2, ticker);
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, sec);
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_QOT_GET_SECURITY_SNAPSHOT, req, 5000)) return false;

  PbField s2c, snapF, basicF, f;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  if (!PbReader::findField(s2c.data, s2c.len, 1, snapF)) return fail("no snapshot");
  if (!PbReader::findField(snapF.data, snapF.len, 1, basicF)) return fail("no basic");
  *lastPrice = 0;
  *prevClose = 0;
  *suspended = false;
  if (PbReader::findField(basicF.data, basicF.len, 12, f))
    *lastPrice = PbReader::asDouble(f);
  if (PbReader::findField(basicF.data, basicF.len, 11, f))
    *prevClose = PbReader::asDouble(f);
  if (PbReader::findField(basicF.data, basicF.len, 3, f))
    *suspended = PbReader::asBool(f);
  return *lastPrice > 0;
}

bool FutuClient::cancelOrder(uint64_t accID, int32_t market, uint64_t orderID) {
  uint8_t pkBuf[32];
  uint8_t hBuf[32];
  uint8_t c2sBuf[96];
  uint8_t reqBuf[128];
  PbWriter pk(pkBuf, sizeof(pkBuf));
  pk.fieldVarint(1, connID_);
  pk.fieldVarint(2, serial_++);
  PbWriter h(hBuf, sizeof(hBuf));
  buildTrdHeader(h, accID, market);
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, pk);
  c2s.fieldMessage(2, h);
  c2s.fieldVarint(3, orderID);
  c2s.fieldInt32(4, 2);  // ModifyOrderOp_Cancel
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);
  return request(PID_TRD_MODIFY_ORDER, req, 8000);
}

bool FutuClient::getOrderList(uint64_t accID, int32_t market) {
  uint8_t hBuf[32];
  uint8_t c2sBuf[96];
  uint8_t reqBuf[128];
  PbWriter h(hBuf, sizeof(hBuf));
  buildTrdHeader(h, accID, market);
  PbWriter c2s(c2sBuf, sizeof(c2sBuf));
  c2s.fieldMessage(1, h);
  // Live statuses only: waiting/submitting/submitted/partially filled.
  c2s.fieldVarint(3, 1);
  c2s.fieldVarint(3, 2);
  c2s.fieldVarint(3, 5);
  c2s.fieldVarint(3, 10);
  PbWriter req(reqBuf, sizeof(reqBuf));
  req.fieldMessage(1, c2s);

  if (!request(PID_TRD_GET_ORDER_LIST, req, 5000)) return false;

  orders.clear();
  PbField s2c;
  if (!PbReader::findField(rsp_, rspLen_, 4, s2c)) return fail("no s2c");
  PbReader r(s2c.data, s2c.len);
  PbField f;
  while (r.next(f)) {
    if (f.id != 2 || f.wire != 2) continue;  // S2C.orderList
    FutuOrderInfo o;
    PbReader orr(f.data, f.len);
    PbField of;
    while (orr.next(of)) {
      switch (of.id) {
        case 1: o.side = PbReader::asInt32(of); break;
        case 3: o.status = PbReader::asInt32(of); break;
        case 4: o.orderID = of.u64; break;
        case 6:
          if (of.len < sizeof(o.code)) {
            memcpy(o.code, of.data, of.len);
            o.code[of.len] = 0;
          }
          break;
        case 8: o.qty = PbReader::asDouble(of); break;
        case 9: o.price = PbReader::asDouble(of); break;
        case 12: o.fillQty = PbReader::asDouble(of); break;
      }
    }
    orders.push_back(o);
  }
  return true;
}
