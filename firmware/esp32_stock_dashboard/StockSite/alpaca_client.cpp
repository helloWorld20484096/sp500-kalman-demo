#include "alpaca_client.h"

#include <HTTPClient.h>
#include <WiFiClientSecure.h>

namespace {

const char *kPaperBase = "https://paper-api.alpaca.markets";
const char *kDataBase = "https://data.alpaca.markets";

// ISRG Root X1 — validates paper-api.alpaca.markets (Let's Encrypt).
const char kRootCA[] PROGMEM = R"CERT(
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
)CERT";

int valuePos(const String &s, const char *key, int from = 0) {
  String pat = String("\"") + key + "\"";
  int p = s.indexOf(pat, from);
  if (p < 0) return -1;
  p += pat.length();
  while (p < (int)s.length() && isspace((unsigned char)s[p])) p++;
  if (p >= (int)s.length() || s[p] != ':') return -1;
  p++;
  while (p < (int)s.length() && isspace((unsigned char)s[p])) p++;
  return p;
}

String valueStr(const String &s, const char *key, int from = 0) {
  int p = valuePos(s, key, from);
  if (p < 0 || s[p] != '"') return "";
  int e = s.indexOf('"', p + 1);
  if (e < 0) return "";
  return s.substring(p + 1, e);
}

double valueNum(const String &s, const char *key, int from = 0) {
  int p = valuePos(s, key, from);
  if (p < 0) return 0;
  if (s[p] == '"') p++;
  return s.substring(p).toDouble();
}

bool valueBool(const String &s, const char *key, int from = 0) {
  int p = valuePos(s, key, from);
  return p >= 0 && s.substring(p, p + 4) == "true";
}

int matchBrace(const String &s, int start) {
  if (start < 0 || start >= (int)s.length() || s[start] != '{') return -1;
  int depth = 0;
  bool inStr = false;
  bool esc = false;
  for (int i = start; i < (int)s.length(); i++) {
    char c = s[i];
    if (inStr) {
      if (esc) {
        esc = false;
      } else if (c == '\\') {
        esc = true;
      } else if (c == '"') {
        inStr = false;
      }
      continue;
    }
    if (c == '"') {
      inStr = true;
    } else if (c == '{') {
      depth++;
    } else if (c == '}') {
      if (--depth == 0) return i;
    }
  }
  return -1;
}

void objectList(const String &s, std::vector<String> *out) {
  out->clear();
  int p = s.indexOf('[');
  if (p < 0) return;
  int i = p + 1;
  while (i < (int)s.length()) {
    char c = s[i];
    if (c == ']') break;
    if (c == '{') {
      int end = matchBrace(s, i);
      if (end < 0) break;
      out->push_back(s.substring(i, end + 1));
      i = end + 1;
      continue;
    }
    i++;
  }
}

void copyField(char *dst, size_t cap, const String &src) {
  size_t n = src.length() < cap - 1 ? src.length() : cap - 1;
  memcpy(dst, src.c_str(), n);
  dst[n] = 0;
}

}  // namespace

void AlpacaClient::begin(const String &keyId, const String &secret) {
  key_ = keyId;
  secret_ = secret;
}

bool AlpacaClient::request(const char *method, const String &path,
                           const String &body, String *out) {
  lastError_ = "";
  lastHttp_ = 0;
  if (!ready()) {
    lastError_ = "no api keys";
    return false;
  }

  WiFiClientSecure client;
  client.setCACert(kRootCA);
  client.setTimeout(12);

  HTTPClient http;
  http.setTimeout(12000);
  http.setConnectTimeout(8000);
  http.setReuse(false);
  const String url = String(kPaperBase) + path;
  if (!http.begin(client, url)) {
    lastError_ = "https begin failed";
    return false;
  }
  http.addHeader("APCA-API-KEY-ID", key_);
  http.addHeader("APCA-API-SECRET-KEY", secret_);
  if (body.length()) http.addHeader("Content-Type", "application/json");

  int code;
  if (strcmp(method, "GET") == 0) {
    code = http.GET();
  } else if (strcmp(method, "POST") == 0) {
    code = http.POST(body);
  } else if (strcmp(method, "DELETE") == 0) {
    code = http.sendRequest("DELETE");
  } else {
    code = http.sendRequest(method, body);
  }
  lastHttp_ = code;
  if (code > 0) {
    *out = http.getString();
  } else {
    out->clear();
    lastError_ = "http error " + String(code);
  }
  http.end();

  if (code >= 200 && code < 300) return true;
  if (!lastError_.length()) lastError_ = "http " + String(code);
  String msg = valueStr(*out, "message");
  if (!msg.length()) msg = valueStr(*out, "error");
  if (msg.length()) lastError_ += ": " + msg;
  return false;
}

bool AlpacaClient::getAccount(AlpacaAccount *out) {
  String body;
  if (!request("GET", "/v2/account", "", &body)) return false;
  out->cash = valueNum(body, "cash");
  out->equity = valueNum(body, "equity");
  out->buying_power = valueNum(body, "buying_power");
  out->portfolio_value = valueNum(body, "portfolio_value");
  out->active = valueStr(body, "status") == "ACTIVE";
  return true;
}

bool AlpacaClient::getPositions(std::vector<AlpacaPosition> *out) {
  String body;
  if (!request("GET", "/v2/positions", "", &body)) return false;
  std::vector<String> objs;
  objectList(body, &objs);
  out->clear();
  for (const String &o : objs) {
    AlpacaPosition p;
    copyField(p.symbol, sizeof(p.symbol), valueStr(o, "symbol"));
    p.qty = valueNum(o, "qty");
    p.current_price = valueNum(o, "current_price");
    p.market_value = valueNum(o, "market_value");
    out->push_back(p);
  }
  return true;
}

bool AlpacaClient::getOpenOrders(std::vector<AlpacaOrder> *out) {
  String body;
  if (!request("GET", "/v2/orders?status=open&limit=50", "", &body)) return false;
  std::vector<String> objs;
  objectList(body, &objs);
  out->clear();
  for (const String &o : objs) {
    AlpacaOrder r;
    copyField(r.id, sizeof(r.id), valueStr(o, "id"));
    copyField(r.symbol, sizeof(r.symbol), valueStr(o, "symbol"));
    copyField(r.status, sizeof(r.status), valueStr(o, "status"));
    r.qty = valueNum(o, "qty");
    r.filled_qty = valueNum(o, "filled_qty");
    r.limit_price = valueNum(o, "limit_price");
    out->push_back(r);
  }
  return true;
}

bool AlpacaClient::getClock(bool *is_open) {
  String body;
  if (!request("GET", "/v2/clock", "", &body)) return false;
  *is_open = valueBool(body, "is_open");
  return true;
}

bool AlpacaClient::getLastPrices(const std::vector<String> &symbols,
                                 std::vector<double> *out) {
  out->assign(symbols.size(), 0.0);
  if (!symbols.size()) return true;

  String path = "/v2/stocks/snapshots?feed=iex&symbols=";
  for (size_t i = 0; i < symbols.size(); i++) {
    if (i) path += ",";
    path += symbols[i];
  }
  String body;
  const bool batchOk = request("GET", path, "", &body);
  if (batchOk) {
    for (size_t i = 0; i < symbols.size(); i++) {
      String key = String("\"") + symbols[i] + "\":";
      int p = body.indexOf(key);
      if (p < 0) continue;
      p += key.length();
      while (p < (int)body.length() && isspace((unsigned char)body[p])) p++;
      if (p >= (int)body.length() || body[p] != '{') continue;
      int lt = valuePos(body, "latestTrade", p);
      if (lt < 0 || body[lt] != '{') continue;
      double px = valueNum(body, "p", lt);
      if (px > 0) (*out)[i] = px;
    }
  }

  // Per-symbol fallback for any missing price.
  for (size_t i = 0; i < symbols.size(); i++) {
    if ((*out)[i] > 0) continue;
    String p2 = "/v2/stocks/" + symbols[i] + "/trades/latest?feed=iex";
    String b2;
    if (!request("GET", p2, "", &b2)) continue;
    int p = valuePos(b2, "trade");
    if (p < 0 || b2[p] != '{') continue;
    double px = valueNum(b2, "p", p);
    if (px > 0) (*out)[i] = px;
  }

  for (double px : *out) {
    if (px <= 0) return false;
  }
  return true;
}

bool AlpacaClient::placeLimitOrder(const char *symbol, const char *side,
                                   double qty, double limit_price,
                                   AlpacaOrder *out) {
  char qtyStr[24];
  snprintf(qtyStr, sizeof(qtyStr), "%.0f", qty);
  char pxStr[24];
  snprintf(pxStr, sizeof(pxStr), "%.2f", limit_price);
  String body = String("{\"symbol\":\"") + symbol + "\",\"qty\":\"" + qtyStr +
                "\",\"side\":\"" + side +
                "\",\"type\":\"limit\",\"time_in_force\":\"day\"" +
                ",\"limit_price\":\"" + pxStr + "\"}";
  String rsp;
  if (!request("POST", "/v2/orders", body, &rsp)) return false;
  if (out) {
    *out = AlpacaOrder{};
    copyField(out->id, sizeof(out->id), valueStr(rsp, "id"));
    copyField(out->symbol, sizeof(out->symbol), valueStr(rsp, "symbol"));
    copyField(out->status, sizeof(out->status), valueStr(rsp, "status"));
    out->qty = valueNum(rsp, "qty");
    out->limit_price = valueNum(rsp, "limit_price");
  }
  return true;
}

bool AlpacaClient::cancelOrder(const char *order_id) {
  String rsp;
  return request("DELETE", String("/v2/orders/") + order_id, "", &rsp);
}
