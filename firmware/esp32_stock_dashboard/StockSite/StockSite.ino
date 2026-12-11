// ESP32-S3: eduroam uplink (fallback HKU) + local AP serving the stock site
// and a live network dashboard.
//
// AP:  StockSite / stocksite2026   -> http://192.168.4.1/
// Dashboard: http://192.168.4.1/dashboard
// Status:    http://192.168.4.1/api/status
#include <WiFi.h>
#include <WebServer.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <HTTPUpdate.h>
#include <Preferences.h>
#include <esp_wpa2.h>
#include <esp_system.h>
#include <ctype.h>
#include <time.h>

#include "site_data.h"
#include "eduroam_secret.h"
#include "version.h"
#include "futu_client.h"

#ifndef EAP_PROVISIONED
#define EAP_PROVISIONED 0
#endif

static const char *EDUROAM_SSID = "eduroam";
static const char *HKU_SSID = "HKU";
static const char *AP_SSID = "StockSite";
static const char *AP_PASSWORD = "stocksite2026";
static const char *SITE_BASE = "https://raw.githubusercontent.com/helloWorld20484096/sp500-kalman-demo/master/site";
static const char *OTA_MANIFEST_URL = "https://raw.githubusercontent.com/helloWorld20484096/sp500-kalman-demo/master/firmware/esp32_stock_dashboard/version.json";

static Preferences prefs;
static String ed_identity;
static String ed_username;
static String ed_password;
static String hku_identity;
static String hku_username;
static String hku_password;
static int ota_remote_build = 0;
static String ota_status = "idle";

// Injected into the live raw-repo HTML so the ESP32 dashboard link and
// status pill remain available after a daily fetch.
static const char ESP_PILL[] PROGMEM = R"ESP_PILL(
<style id="esp-pill-style">
#esp-pill{position:fixed;left:12px;bottom:calc(12px + env(safe-area-inset-bottom));z-index:99999;display:inline-flex;align-items:center;gap:8px;max-width:calc(100vw - 24px);background:#0c1526ee;color:#eef3fb;border:1px solid #2a3a55;border-radius:999px;padding:8px 12px;font:12px/1.2 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans TC",sans-serif;text-decoration:none;box-shadow:0 8px 24px #0008;backdrop-filter:blur(8px)}
#esp-pill .dot{width:8px;height:8px;border-radius:50%;background:#f5b942;flex:0 0 auto}
#esp-pill.ok .dot{background:#2dd4bf}
#esp-pill.bad .dot{background:#f87171}
#esp-pill span:last-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media(max-width:600px){#esp-pill{left:8px;bottom:calc(8px + env(safe-area-inset-bottom));font-size:11px;padding:7px 10px}}
</style>
<a id="esp-pill" href="/dashboard" title="ESP32 network dashboard"><span class="dot"></span><span id="esp-pill-text">ESP32 · connecting…</span></a>
<script>
(function(){
  var pill=document.getElementById('esp-pill'), txt=document.getElementById('esp-pill-text');
  function tick(){
    fetch('/api/status',{cache:'no-store'}).then(function(r){return r.json()}).then(function(s){
      var up=s.uplink||{}, w=s.wifi||{}, ap=s.ap||{};
      var st=up.state||'unknown';
      pill.className=(st==='connected'?'ok':'bad');
      var ssid=w.ssid||'offline', ip=w.ip||'—', rssi=(w.rssi&&w.rssi<0)?w.rssi+' dBm':'—';
      txt.textContent='ESP32 · '+ssid+' · '+ip+' · '+rssi+' · AP '+(ap.clients||0)+' client(s)';
    }).catch(function(){ pill.className='bad'; txt.textContent='ESP32 · status unavailable'; });
  }
  tick(); setInterval(tick,3000);
})();
</script>
)ESP_PILL";

WebServer server(80);

static String live_index;
static String live_picks;
static String live_perf;
static bool live_index_ok = false;
static bool live_picks_ok = false;
static bool live_perf_ok = false;
static int code_index = 0;
static int code_picks = 0;
static int code_perf = 0;
static unsigned long last_fetch_ms = 0;
static unsigned long next_fetch_at = 0;
static bool last_fetch_ok = false;
static const unsigned long FETCH_INTERVAL_OK_MS = 6UL * 60UL * 60UL * 1000UL;
static const unsigned long FETCH_INTERVAL_FAIL_MS = 15UL * 60UL * 1000UL;

enum UplinkState : uint8_t { TRY_EDUROAM, TRY_HKU, CONNECTED };
static UplinkState uplink = TRY_EDUROAM;
static const char *current_target = "eduroam";
static unsigned long attempt_started = 0;
static unsigned long connected_since = 0;
static unsigned long last_report = 0;
static uint32_t attempt_count = 0;
static uint32_t connect_count = 0;
static uint32_t loss_count = 0;
static uint32_t http_requests = 0;
static uint32_t last_request_ms = 0;

static bool eduroam_seen = false;
static bool hku_seen = false;
static int eduroam_rssi = 0;
static int hku_rssi = 0;
static int eduroam_channel = 0;
static int hku_channel = 0;

#define EVENT_COUNT 14
static char event_text[EVENT_COUNT][96];
static uint32_t event_at[EVENT_COUNT];
static uint8_t event_head = 0;
static uint8_t event_len = 0;

static void add_event(const char *fmt, ...) {
  char buf[96];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  strncpy(event_text[event_head], buf, sizeof(event_text[event_head]) - 1);
  event_text[event_head][sizeof(event_text[event_head]) - 1] = 0;
  event_at[event_head] = millis();
  event_head = (event_head + 1) % EVENT_COUNT;
  if (event_len < EVENT_COUNT) {
    event_len++;
  }
  Serial.println(buf);
}

static String json_escape(const String &in);

// ---- Futu OpenD link -------------------------------------------------------
// The ESP32 speaks the native Futu protocol over the CH343 serial link; the
// host runs tools/futu_usb_proxy.py as a dumb relay to 127.0.0.1:11111.
// SIMULATE only; no credentials are stored on the device.
#define FUTU_ENABLE 1
static FutuClient futu;
static unsigned long futu_bridge_seen = 0;
static unsigned long futu_next_connect = 0;
static unsigned long futu_next_keepalive = 0;
static unsigned long futu_next_poll = 0;
static uint64_t futu_acc_id = 0;
static bool futu_ever_online = false;
static char futu_state[28] = "offline";

static void trade_command(const String &cmd);

static bool futu_bridge_alive() {
  return futu_bridge_seen && (millis() - futu_bridge_seen) < 12000;
}

// The relay sends a periodic "ESP_BRIDGE" beacon on the serial line; seeing
// it is what tells the firmware a host relay is attached.
static char bridge_line[64];
static size_t bridge_line_len = 0;
static char bridge_last_nonce[16] = "";

static void bridge_feed(char c) {
  if (c == '\n' || c == '\r') {
    bridge_line[bridge_line_len] = 0;
    if (strncmp(bridge_line, "FT_CMD:", 7) == 0) {
      // Framed as FT_CMD:<nonce>:<command>.  The relay retries until it sees
      // FT_ACK:<nonce>, and the nonce makes retries idempotent.
      char *p = bridge_line + 7;
      char *colon = strchr(p, ':');
      if (colon && (size_t)(colon - p) < sizeof(bridge_last_nonce)) {
        *colon = 0;
        if (strcmp(p, bridge_last_nonce) != 0) {
          strncpy(bridge_last_nonce, p, sizeof(bridge_last_nonce) - 1);
          Serial.printf("FT_ACK:%s\n", p);
          trade_command(String(colon + 1));
        }
      }
    } else if (strstr(bridge_line, "ESP_BRIDGE")) {
      futu_bridge_seen = millis();
    }
    bridge_line_len = 0;
  } else if (bridge_line_len < sizeof(bridge_line) - 1) {
    bridge_line[bridge_line_len++] = c;
  } else {
    bridge_line_len = 0;
  }
}

static void futu_text_sink(char c) { bridge_feed(c); }

static void futu_service_bridge() {
  while (Serial.available()) bridge_feed((char)Serial.read());
}

static bool futu_select_account() {
  futu_acc_id = 0;
  for (const FutuAcc &a : futu.accounts) {
    if (a.trdEnv != FUTU_TRD_SIMULATE) continue;
    for (int32_t m : a.markets) {
      if (m == FUTU_MKT_US) {
        futu_acc_id = a.accID;
        return true;
      }
    }
  }
  return false;
}

// ---- weekly rebalance ------------------------------------------------------
// Mirrors the host bridge: equal weight across the model's weekly picks,
// whole shares, sell before buy, 2% cash buffer, 0.5% limit-price buffer.
static Preferences trade_prefs;
static bool trade_enabled = false;
static String trade_signal_date;
static String trade_valid_from;
static String trade_valid_until;
static bool trade_cash_week = false;
static std::vector<String> trade_targets;
static bool trade_have_picks = false;
static String trade_signal_done;
static String trade_last_plan;
static String trade_last_error;
static unsigned long trade_next_run = 0;
static uint32_t trade_runs = 0;
static uint32_t trade_orders = 0;

static const double TRADE_CASH_BUFFER = 0.02;
static const double TRADE_LIMIT_BPS = 50.0;

static void trade_command(const String &cmd);

// Whitespace-tolerant lookup of a JSON value start: after "key" and ':'.
static int json_value_pos(const String &s, const char *key, int from = 0) {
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

static String json_value_str(const String &s, const char *key, int from = 0) {
  int p = json_value_pos(s, key, from);
  if (p < 0 || s[p] != '"') return "";
  int e = s.indexOf('"', p + 1);
  if (e < 0) return "";
  return s.substring(p + 1, e);
}

static bool json_value_bool(const String &s, const char *key) {
  int p = json_value_pos(s, key);
  return p >= 0 && s.substring(p, p + 4) == "true";
}

static void trade_parse_picks() {
  trade_have_picks = false;
  if (!live_picks_ok || live_picks.isEmpty()) return;
  const String &s = live_picks;

  trade_signal_date = json_value_str(s, "signal_date");
  if (trade_signal_date.isEmpty()) return;
  trade_valid_from = json_value_str(s, "valid_from");
  trade_valid_until = json_value_str(s, "valid_until");
  trade_cash_week = json_value_bool(s, "cash");

  trade_targets.clear();
  int pi = json_value_pos(s, "picks");
  if (pi < 0 || s[pi] != '[') return;
  int arr_end = s.indexOf(']', pi);
  if (arr_end < 0) return;
  int pos = pi;
  while (true) {
    int t = json_value_pos(s, "ticker", pos);
    if (t < 0 || t > arr_end || s[t] != '"') break;
    int e = s.indexOf('"', t + 1);
    if (e < 0 || e > arr_end) break;
    trade_targets.push_back(s.substring(t + 1, e));
    pos = e + 1;
  }
  trade_have_picks = !trade_signal_date.isEmpty() &&
                     (trade_cash_week || !trade_targets.empty());
}

// US/Eastern market hours, 09:35-15:50, Mon-Fri.
static bool trade_market_open_now() {
  time_t now = time(nullptr);
  if (now < 1700000000) return false;  // NTP not synced yet
  struct tm g;
  gmtime_r(&now, &g);
  if (g.tm_wday == 0 || g.tm_wday == 6) return false;

  int month = g.tm_mon + 1;
  int first_sun = 1 + (7 - ((g.tm_wday - (g.tm_mday - 1) % 7 + 7) % 7)) % 7;
  bool dst = false;
  if (month > 3 && month < 11) dst = true;
  else if (month == 3) dst = g.tm_mday >= first_sun + 7;
  else if (month == 11) dst = g.tm_mday < first_sun;

  int et_minutes = (g.tm_hour * 60 + g.tm_min) - (dst ? 240 : 300);
  if (et_minutes < 0) et_minutes += 1440;
  return et_minutes >= 575 && et_minutes <= 950;
}

static String trade_today_et() {
  time_t now = time(nullptr);
  struct tm g;
  gmtime_r(&now, &g);
  int month = g.tm_mon + 1;
  int first_sun = 1 + (7 - ((g.tm_wday - (g.tm_mday - 1) % 7 + 7) % 7)) % 7;
  bool dst = false;
  if (month > 3 && month < 11) dst = true;
  else if (month == 3) dst = g.tm_mday >= first_sun + 7;
  else if (month == 11) dst = g.tm_mday < first_sun;
  time_t et = now + (dst ? -4 : -5) * 3600;
  struct tm e;
  gmtime_r(&et, &e);
  char buf[12];
  snprintf(buf, sizeof(buf), "%04d-%02d-%02d", e.tm_year + 1900, e.tm_mon + 1,
           e.tm_mday);
  return String(buf);
}

// Days since 1970-01-01 for a YYYY-MM-DD string (portable civil-date math).
static long trade_date_days(const String &iso) {
  if (iso.length() < 10) return -1;
  int y = iso.substring(0, 4).toInt();
  int m = iso.substring(5, 7).toInt();
  int d = iso.substring(8, 10).toInt();
  if (y < 1970 || m < 1 || m > 12 || d < 1 || d > 31) return -1;
  y -= (m <= 2) ? 1 : 0;
  const int era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = (unsigned)(y - era * 400);
  const unsigned doy =
      (153u * (unsigned)(m + (m > 2 ? -3 : 9)) + 2u) / 5u + (unsigned)d - 1u;
  const unsigned doe = yoe * 365u + yoe / 4u - yoe / 100u + doy;
  return (long)era * 146097L + (long)doe - 719468L;
}

static bool trade_target_has(const String &ticker) {
  for (const String &t : trade_targets) {
    if (t == ticker) return true;
  }
  return false;
}

static double trade_round_price(double p) {
  return p >= 1.0 ? round(p * 100.0) / 100.0 : round(p * 10000.0) / 10000.0;
}

static bool trade_any_live_order() {
  for (const FutuOrderInfo &o : futu.orders) {
    if (o.status == 1 || o.status == 2 || o.status == 5 || o.status == 10 ||
        o.status == 12 || o.status == 13) {
      return true;
    }
  }
  return false;
}

// Reconcile the account toward the weekly target.  Safe to re-run: it does
// nothing while an earlier order is still live, and stops once the portfolio
// matches the target.
static void trade_execute(bool force) {
  trade_last_error = "";
  trade_last_plan = "";
  if (!futu.connected() || futu_acc_id == 0) {
    trade_last_error = "futu offline";
    return;
  }
  if (!trade_have_picks) {
    trade_last_error = "no picks";
    return;
  }
  if (!force && trade_signal_done == trade_signal_date) return;
  if (!force && !trade_market_open_now()) return;
  if (!force && !trade_valid_until.isEmpty()) {
    String today = trade_today_et();
    if (today > trade_valid_until) {
      trade_last_error = "signal expired " + trade_valid_until;
      return;
    }
  }
  // Enter only in the first days of the signal's window; a late entry would
  // hold a different period from the backtest.
  if (!force && !trade_valid_from.isEmpty()) {
    long today = trade_date_days(trade_today_et());
    long start = trade_date_days(trade_valid_from);
    if (start > 0 && today >= 0 && (today < start || today > start + 3)) {
      trade_last_error = "outside entry window " + trade_valid_from;
      return;
    }
  }
  if (!trade_enabled && !force) {
    trade_last_error = "trading disabled";
    return;
  }

  if (!futu.getFunds(futu_acc_id, FUTU_MKT_US) ||
      !futu.getPositions(futu_acc_id, FUTU_MKT_US) ||
      !futu.getOrderList(futu_acc_id, FUTU_MKT_US)) {
    trade_last_error = String("query: ") + futu.lastError();
    return;
  }
  if (trade_any_live_order()) {
    char b[64];
    snprintf(b, sizeof(b), "waiting on %u live order(s)",
             (unsigned)futu.orders.size());
    trade_last_error = b;
    return;
  }

  trade_runs++;
  const double equity = futu.funds.totalAssets;
  const size_t n = trade_targets.size();
  double budget = (n && !trade_cash_week)
                      ? equity * (1.0 - TRADE_CASH_BUFFER) / (double)n
                      : 0.0;
  String plan;
  char buf[96];

  // 1) sells: anything not in the target, or all positions on a cash week.
  int sells_placed = 0;
  for (const FutuPosition &p : futu.positions) {
    if (p.qty <= 0) continue;
    bool keep = !trade_cash_week && trade_target_has(String(p.code).substring(3));
    if (keep) continue;
    double px = trade_round_price(p.price * (1.0 - TRADE_LIMIT_BPS / 10000.0));
    if (px <= 0) continue;
    snprintf(buf, sizeof(buf), "SELL %s x%.0f @ %.2f", p.code, p.qty, px);
    if (!trade_enabled) {
      plan += String(buf) + " (dry) ; ";
      continue;
    }
    FutuOrderAck ack;
    String remark = String("kalman_") + trade_signal_date + "_SELL";
    if (!futu.placeLimitOrder(futu_acc_id, FUTU_MKT_US, p.code, FUTU_SIDE_SELL,
                              p.qty, px, remark.c_str(), &ack)) {
      trade_last_error = String("sell ") + p.code + ": " + futu.lastError();
      plan += String(buf) + " FAILED ; ";
    } else {
      trade_orders++;
      sells_placed++;
      plan += String(buf) + " ok ; ";
    }
  }

  // Give the sells time to fill before sizing buys from cash.  This blocks
  // the loop for up to ~30s, but it only happens on a rebalance.
  if (trade_enabled && sells_placed > 0) {
    for (int i = 0; i < 15; i++) {
      delay(2000);
      futu.getPositions(futu_acc_id, FUTU_MKT_US);
      futu.getOrderList(futu_acc_id, FUTU_MKT_US);
      if (!trade_any_live_order()) break;
    }
    futu.getFunds(futu_acc_id, FUTU_MKT_US);
    futu.getPositions(futu_acc_id, FUTU_MKT_US);
    budget = (n && !trade_cash_week)
                 ? futu.funds.totalAssets * (1.0 - TRADE_CASH_BUFFER) / (double)n
                 : 0.0;
  }

  // 2) buys: top up every target to its equal-weight budget.
  if (!trade_cash_week && budget > 0) {
    for (const String &t : trade_targets) {
      String code = String("US.") + t;
      double held = 0;
      for (const FutuPosition &p : futu.positions) {
        if (String(p.code) == code) held = p.qty;
      }
      double px = 0, prev = 0;
      bool suspended = false;
      if (!futu.getSnapshot(t.c_str(), &px, &prev, &suspended) || px <= 0) {
        plan += String("quote ") + t + " failed ; ";
        continue;
      }
      if (suspended) {
        plan += String("skip ") + t + " suspended ; ";
        continue;
      }
      double want_qty = floor(budget / px);
      double delta = want_qty - held;
      if (delta < 1.0) continue;
      double limit = trade_round_price(px * (1.0 + TRADE_LIMIT_BPS / 10000.0));
      snprintf(buf, sizeof(buf), "BUY %s x%.0f @ %.2f", t.c_str(), delta, limit);
      if (!trade_enabled) {
        plan += String(buf) + " (dry) ; ";
        continue;
      }
      FutuOrderAck ack;
      String remark = String("kalman_") + trade_signal_date + "_BUY";
      if (!futu.placeLimitOrder(futu_acc_id, FUTU_MKT_US, code.c_str(),
                                FUTU_SIDE_BUY, delta, limit, remark.c_str(),
                                &ack)) {
        trade_last_error = String("buy ") + t + ": " + futu.lastError();
        plan += String(buf) + " FAILED ; ";
      } else {
        trade_orders++;
        plan += String(buf) + " ok ; ";
      }
    }
  }

  trade_last_plan = plan;
  if (plan.isEmpty()) {
    // Already at target: remember this signal.
    trade_signal_done = trade_signal_date;
    trade_prefs.putString("done", trade_signal_done);
    add_event("trade: %s at target (%.0f USD)", trade_signal_date.c_str(), equity);
  } else {
    add_event("trade plan: %s", plan.c_str());
  }
}

static void trade_selftest() {
  if (!futu.connected() || futu_acc_id == 0) {
    add_event("selftest: futu offline");
    return;
  }
  FutuOrderAck ack;
  if (!futu.placeLimitOrder(futu_acc_id, FUTU_MKT_US, "US.AAPL",
                            FUTU_SIDE_BUY, 1, 1.00, "kalman_selftest", &ack)) {
    add_event("selftest order failed: %s", futu.lastError());
    return;
  }
  add_event("selftest order ok id=%llu", (unsigned long long)ack.orderID);
  delay(1500);
  if (futu.cancelOrder(futu_acc_id, FUTU_MKT_US, ack.orderID)) {
    add_event("selftest cancel ok");
  } else {
    add_event("selftest cancel failed: %s", futu.lastError());
  }
}

static void trade_command(const String &cmd) {
  if (cmd == "ENABLE") {
    trade_enabled = true;
    trade_prefs.putBool("enabled", true);
    add_event("trade: enabled");
  } else if (cmd == "DISABLE") {
    trade_enabled = false;
    trade_prefs.putBool("enabled", false);
    add_event("trade: disabled");
  } else if (cmd == "RUN") {
    add_event("trade: manual run");
    trade_execute(true);
    add_event("trade: result err='%s' plan='%s'", trade_last_error.c_str(),
              trade_last_plan.c_str());
  } else if (cmd == "SELFTEST") {
    trade_selftest();
  } else if (cmd == "STATUS") {
    add_event("trade: %s done=%s enabled=%d orders=%u runs=%u err=%s",
              trade_signal_date.c_str(), trade_signal_done.c_str(),
              trade_enabled ? 1 : 0, (unsigned)trade_orders,
              (unsigned)trade_runs, trade_last_error.c_str());
  } else {
    add_event("trade: unknown command '%s'", cmd.c_str());
  }
}

static void trade_task() {
  if (!futu.connected() || futu_acc_id == 0) return;
  if ((long)(millis() - trade_next_run) < 0) return;
  if (!trade_enabled) return;
  if (trade_signal_done == trade_signal_date) return;
  trade_execute(false);
  // Retry quickly when healthy; back off after an error to avoid order spam.
  trade_next_run = millis() + (trade_last_error.isEmpty() ? 30000 : 300000);
}

static void futu_task() {
#if FUTU_ENABLE
  if (!futu_bridge_alive()) {
    if (futu.connected()) {
      futu.end();
      strcpy(futu_state, "bridge lost");
      add_event("futu: relay lost");
    }
    return;
  }
  if (!futu.connected()) {
    if ((long)(millis() - futu_next_connect) < 0) return;
    futu_next_connect = millis() + 15000;
    strcpy(futu_state, "connecting");
    futu.begin(&Serial, "esp32-stock");
    if (!futu.initConnect()) {
      strcpy(futu_state, "init failed");
      add_event("futu init: %s", futu.lastError());
      return;
    }
    if (!futu.getAccList()) {
      strcpy(futu_state, "account query failed");
      add_event("futu accounts: %s", futu.lastError());
      futu.end();
      return;
    }
    if (!futu_select_account()) {
      strcpy(futu_state, "no US simulate account");
      add_event("futu: no US simulate account (%u accounts)",
                (unsigned)futu.accounts.size());
      futu.end();
      return;
    }
    if (!futu.getFunds(futu_acc_id, FUTU_MKT_US)) {
      strcpy(futu_state, "funds query failed");
      add_event("futu funds: %s", futu.lastError());
      futu.end();
      return;
    }
    futu.getPositions(futu_acc_id, FUTU_MKT_US);
    strcpy(futu_state, "online");
    futu_ever_online = true;
    add_event("futu online: conn=%llu user=%llu acc=%llu cash=%.0f",
              (unsigned long long)futu.connID(),
              (unsigned long long)futu.loginUserID(),
              (unsigned long long)futu_acc_id, futu.funds.cash);
    futu_next_keepalive = millis() + 5000;
    futu_next_poll = millis() + 60000;
    return;
  }

  if ((long)(millis() - futu_next_keepalive) >= 0) {
    futu_next_keepalive = millis() + 5000;
    if (futu.keepAlive()) {
      // A successful request also proves the relay is alive, even if beacons
      // were missed while the main loop was blocked on TLS.
      futu_bridge_seen = millis();
    } else {
      add_event("futu keepalive failed: %s", futu.lastError());
      futu.end();
      strcpy(futu_state, "keepalive failed");
      futu_next_connect = millis() + 15000;
      return;
    }
  }

  if ((long)(millis() - futu_next_poll) >= 0) {
    futu_next_poll = millis() + 60000;
    futu.getFunds(futu_acc_id, FUTU_MKT_US);
    futu.getPositions(futu_acc_id, FUTU_MKT_US);
  }

  trade_task();
#endif
}

static void handleFutu() {
  count_request();
  String j;
  j.reserve(700);
  j = "{\"enabled\":";
  j += FUTU_ENABLE ? "true" : "false";
  j += ",\"bridge\":";
  j += futu_bridge_alive() ? "true" : "false";
  j += ",\"state\":\"" + json_escape(String(futu_state)) + "\"";
  j += ",\"online\":" + String(futu.connected() ? "true" : "false");
  j += ",\"server_ver\":" + String((long)futu.serverVer());
  j += ",\"conn_id\":" + String((unsigned long long)futu.connID());
  j += ",\"user_id\":" + String((unsigned long long)futu.loginUserID());
  j += ",\"acc_id\":" + String((unsigned long long)futu_acc_id);
  j += ",\"cash\":" + String(futu.funds.cash, 2);
  j += ",\"total_assets\":" + String(futu.funds.totalAssets, 2);
  j += ",\"market_val\":" + String(futu.funds.marketVal, 2);
  j += ",\"rtt_ms\":" + String(futu.rttMs());
  j += ",\"ret\":" + String((long)futu.retType());
  j += ",\"msg\":\"" + json_escape(futu.retMsg()) + "\"";
  j += ",\"trade\":{\"enabled\":";
  j += trade_enabled ? "true" : "false";
  j += ",\"signal\":\"" + json_escape(trade_signal_date) + "\"";
  j += ",\"done\":\"" + json_escape(trade_signal_done) + "\"";
  j += ",\"cash_week\":" + String(trade_cash_week ? "true" : "false");
  j += ",\"targets\":" + String((unsigned)trade_targets.size());
  j += ",\"runs\":" + String((unsigned long)trade_runs);
  j += ",\"orders\":" + String((unsigned long)trade_orders);
  j += ",\"plan\":\"" + json_escape(trade_last_plan) + "\"";
  j += ",\"error\":\"" + json_escape(trade_last_error) + "\"}";
  j += ",\"positions\":[";
  for (size_t i = 0; i < futu.positions.size(); i++) {
    const FutuPosition &p = futu.positions[i];
    if (i) j += ",";
    j += "{\"code\":\"" + json_escape(String(p.code)) + "\"";
    j += ",\"qty\":" + String(p.qty, 2);
    j += ",\"price\":" + String(p.price, 3);
    j += ",\"val\":" + String(p.val, 2);
    j += ",\"pl\":" + String(p.plVal, 2) + "}";
  }
  j += "]}";
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json; charset=utf-8", j);
}

static uint32_t count_request() {
  uint32_t previous = last_request_ms;
  http_requests++;
  last_request_ms = millis();
  return previous;
}

static String json_escape(const String &in) {
  String out;
  out.reserve(in.length() + 8);
  for (size_t i = 0; i < in.length(); i++) {
    char c = in[i];
    switch (c) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if ((unsigned char)c < 0x20) {
          char esc[8];
          snprintf(esc, sizeof(esc), "\\u%04x", (unsigned char)c);
          out += esc;
        } else {
          out += c;
        }
    }
  }
  return out;
}

static const char *sta_status_text(int s) {
  switch (s) {
    case 0: return "idle";
    case 1: return "no SSID";
    case 2: return "scan completed";
    case 3: return "connected";
    case 4: return "connect failed";
    case 5: return "connection lost";
    case 6: return "disconnected";
    case 7: return "radio off";
    default: return "unknown";
  }
}

static const char *reset_reason_text(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON: return "power-on";
    case ESP_RST_EXT: return "external";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_INT_WDT: return "interrupt watchdog";
    case ESP_RST_TASK_WDT: return "task watchdog";
    case ESP_RST_WDT: return "watchdog";
    case ESP_RST_DEEPSLEEP: return "deep sleep";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_SDIO: return "SDIO";
    default: return "unknown";
  }
}

static const char *auth_text(wifi_auth_mode_t t) {
  switch (t) {
    case WIFI_AUTH_OPEN: return "open";
    case WIFI_AUTH_WEP: return "WEP";
    case WIFI_AUTH_WPA_PSK: return "WPA";
    case WIFI_AUTH_WPA2_PSK: return "WPA2";
    case WIFI_AUTH_WPA_WPA2_PSK: return "WPA/WPA2";
    case WIFI_AUTH_WPA2_ENTERPRISE: return "WPA2-Enterprise";
    case WIFI_AUTH_WPA3_PSK: return "WPA3";
    case WIFI_AUTH_WPA2_WPA3_PSK: return "WPA2/WPA3";
    default: return "other";
  }
}

static void boot_scan() {
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(false, false);
  int n = WiFi.scanNetworks(false, true);
  eduroam_seen = hku_seen = false;
  for (int i = 0; i < n; i++) {
    String ssid = WiFi.SSID(i);
    if (ssid == EDUROAM_SSID) {
      eduroam_seen = true;
      eduroam_rssi = WiFi.RSSI(i);
      eduroam_channel = WiFi.channel(i);
    } else if (ssid == HKU_SSID) {
      hku_seen = true;
      hku_rssi = WiFi.RSSI(i);
      hku_channel = WiFi.channel(i);
    }
  }
  WiFi.scanDelete();
  add_event("boot scan: eduroam=%s hku=%s (%d APs)",
            eduroam_seen ? "yes" : "no",
            hku_seen ? "yes" : "no", n);
}

static void load_credentials() {
  prefs.begin("uplink", false);
  ed_identity = prefs.getString("ed_id", "");
  ed_username = prefs.getString("ed_user", "");
  ed_password = prefs.getString("ed_pass", "");
  hku_identity = prefs.getString("hku_id", "");
  hku_username = prefs.getString("hku_user", "");
  hku_password = prefs.getString("hku_pass", "");
#if EAP_PROVISIONED
  if (ed_password.length() == 0) {
    prefs.putString("ed_id", EAP_IDENTITY);
    prefs.putString("ed_user", EAP_USERNAME);
    prefs.putString("ed_pass", EAP_PASSWORD);
    ed_identity = EAP_IDENTITY;
    ed_username = EAP_USERNAME;
    ed_password = EAP_PASSWORD;
    add_event("eduroam credentials written to NVS");
  }
  if (hku_password.length() == 0) {
    prefs.putString("hku_id", HKU_IDENTITY);
    prefs.putString("hku_user", HKU_USERNAME);
    prefs.putString("hku_pass", HKU_PASSWORD);
    hku_identity = HKU_IDENTITY;
    hku_username = HKU_USERNAME;
    hku_password = HKU_PASSWORD;
    add_event("HKU credentials written to NVS");
  }
#endif
  prefs.end();
  add_event("creds: eduroam=%s hku=%s",
            ed_password.length() ? "yes" : "no",
            hku_password.length() ? "yes" : "no");
}

static void start_eduroam() {
  if (ed_password.length() == 0) {
    add_event("no eduroam credentials in NVS");
    attempt_started = millis();
    return;
  }
  uplink = TRY_EDUROAM;
  current_target = "eduroam";
  attempt_count++;
  add_event("try eduroam #%u", attempt_count);
  WiFi.disconnect(false, false);
  WiFi.begin(EDUROAM_SSID, WPA2_AUTH_PEAP,
             ed_identity.c_str(), ed_username.c_str(), ed_password.c_str());
  attempt_started = millis();
}

static void start_hku() {
  if (hku_password.length() == 0) {
    add_event("no HKU credentials in NVS");
    attempt_started = millis();
    return;
  }
  uplink = TRY_HKU;
  current_target = "HKU";
  attempt_count++;
  add_event("try HKU #%u", attempt_count);
  WiFi.disconnect(false, false);
  WiFi.begin(HKU_SSID, WPA2_AUTH_PEAP,
             hku_identity.c_str(), hku_username.c_str(), hku_password.c_str());
  attempt_started = millis();
}

static bool fetch_text(const String &url, String &out, int &code) {
  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.setTimeout(12000);
  http.setReuse(false);
  if (!http.begin(client, url)) {
    code = -1;
    return false;
  }
  http.addHeader("Cache-Control", "no-cache");
  code = http.GET();
  bool ok = (code == 200);
  if (ok) {
    out = http.getString();
    ok = out.length() > 0;
  }
  http.end();
  return ok;
}

static void check_ota();

static bool fetch_live_site() {
  last_fetch_ms = millis();
  String stamp = "?ts=" + String(millis() / 1000);
  String base = SITE_BASE;
  String tmp;
  tmp.reserve(22000);

  live_index_ok = fetch_text(base + "/index.html" + stamp, tmp, code_index);
  if (live_index_ok) {
    int pos = tmp.lastIndexOf("</body>");
    if (pos >= 0) {
      tmp = tmp.substring(0, pos) + String(ESP_PILL) + tmp.substring(pos);
    } else {
      tmp += ESP_PILL;
    }
    live_index = tmp;
  }

  live_picks_ok = fetch_text(base + "/picks.json" + stamp, tmp, code_picks);
  if (live_picks_ok) {
    live_picks = tmp;
    trade_parse_picks();
  }

  live_perf_ok = fetch_text(base + "/kalman_union_perf.json" + stamp, tmp, code_perf);
  if (live_perf_ok) {
    live_perf = tmp;
  }

  last_fetch_ok = live_index_ok && live_picks_ok && live_perf_ok;
  add_event("fetch site: idx=%d picks=%d perf=%d", code_index, code_picks, code_perf);
  Serial.printf("fetch live: idx=%d picks=%d perf=%d sizes=%u/%u/%u heap=%u\n",
                code_index, code_picks, code_perf,
                (unsigned)live_index.length(), (unsigned)live_picks.length(),
                (unsigned)live_perf.length(), (unsigned)ESP.getFreeHeap());
  check_ota();
  return last_fetch_ok;
}

static int json_int_field(const String &s, const char *key) {
  int p = s.indexOf(key);
  if (p < 0) return -1;
  p += strlen(key);
  while (p < (int)s.length() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) p++;
  return s.substring(p).toInt();
}

static String json_str_field(const String &s, const char *key) {
  int p = s.indexOf(key);
  if (p < 0) return "";
  p += strlen(key);
  while (p < (int)s.length() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) p++;
  if (p >= (int)s.length() || s[p] != '"') return "";
  int q = s.indexOf('"', p + 1);
  if (q < 0) return "";
  return s.substring(p + 1, q);
}

static void check_ota() {
  String body;
  int code = 0;
  String url = String(OTA_MANIFEST_URL) + "?ts=" + String(millis() / 1000);
  if (!fetch_text(url, body, code)) {
    ota_status = "manifest HTTP " + String(code);
    add_event("OTA manifest HTTP %d", code);
    return;
  }
  int remote = json_int_field(body, "\"build\":");
  String bin = json_str_field(body, "\"url\":");
  String md5 = json_str_field(body, "\"md5\":");
  ota_remote_build = remote;
  if (remote > FW_BUILD && bin.length() > 0) {
    ota_status = "updating " + String(FW_BUILD) + " -> " + String(remote);
    add_event("OTA update %d -> %d", FW_BUILD, remote);
    WiFiClientSecure client;
    client.setInsecure();
    HTTPUpdate httpUpdate;
    httpUpdate.setFollowRedirects(HTTPC_FORCE_FOLLOW_REDIRECTS);
    httpUpdate.rebootOnUpdate(true);
    if (md5.length() > 0) {
      httpUpdate.setMD5sum(md5);
    }
    t_httpUpdate_return ret = httpUpdate.update(client, bin, String(FW_VERSION));
    if (ret != HTTP_UPDATE_OK) {
      ota_status = "failed " + String((int)ret);
      add_event("OTA failed %d", (int)ret);
    }
  } else {
    ota_status = "up to date " + String(FW_BUILD);
    add_event("OTA up to date %d", FW_BUILD);
  }
}

static void handleRoot() {
  count_request();
  server.sendHeader("Cache-Control", "no-store");
  if (live_index.length() > 0) {
    server.send(200, "text/html; charset=utf-8", live_index);
  } else {
    server.send(200, "text/html; charset=utf-8", INDEX_HTML);
  }
}

static void handleDashboard() {
  count_request();
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "text/html; charset=utf-8", DASHBOARD_HTML);
}

static void handlePicks() {
  count_request();
  server.sendHeader("Cache-Control", "no-store");
  if (live_picks.length() > 0) {
    server.send(200, "application/json; charset=utf-8", live_picks);
  } else {
    server.send(200, "application/json; charset=utf-8", PICKS_JSON);
  }
}

static void handlePerf() {
  count_request();
  server.sendHeader("Cache-Control", "no-store");
  if (live_perf.length() > 0) {
    server.send(200, "application/json; charset=utf-8", live_perf);
  } else {
    server.send(200, "application/json; charset=utf-8", PERF_JSON);
  }
}

static void handleFavicon() {
  count_request();
  server.send(204, "text/plain", "");
}

static void handleNotFound() {
  count_request();
  server.send(404, "text/plain; charset=utf-8", "not found");
}

static void handleStatus() {
  uint32_t previous_request = count_request();
  String j;
  j.reserve(3000);
  uint32_t up_s = connected_since ? (millis() - connected_since) / 1000 : 0;

  j += "{\"device\":{";
  j += "\"chip\":\"" + json_escape(String(ESP.getChipModel())) + "\",";
  j += "\"revision\":" + String(ESP.getChipRevision()) + ",";
  j += "\"cpu_mhz\":" + String(ESP.getCpuFreqMHz()) + ",";
  j += "\"flash_bytes\":" + String((uint32_t)ESP.getFlashChipSize()) + ",";
  j += "\"psram_bytes\":" + String((uint32_t)ESP.getPsramSize()) + ",";
  j += "\"free_psram\":" + String((uint32_t)ESP.getFreePsram()) + ",";
  j += "\"free_heap\":" + String((uint32_t)ESP.getFreeHeap()) + ",";
  j += "\"min_free_heap\":" + String((uint32_t)ESP.getMinFreeHeap()) + ",";
  j += "\"max_alloc_heap\":" + String((uint32_t)ESP.getMaxAllocHeap()) + ",";
  j += "\"sketch_bytes\":" + String((uint32_t)ESP.getSketchSize()) + ",";
  j += "\"free_sketch\":" + String((uint32_t)ESP.getFreeSketchSpace()) + ",";
  j += "\"uptime_s\":" + String(millis() / 1000) + ",";
  j += "\"reset_reason\":\"" + String(reset_reason_text(esp_reset_reason())) + "\",";
  j += "\"mac\":\"" + json_escape(WiFi.macAddress()) + "\",";
  j += "\"firmware\":\"StockSite ESP32\",";
  j += "\"build\":\"" + String(__DATE__) + " " + String(__TIME__) + "\"";
  j += "},";

  j += "\"wifi\":{";
  j += "\"mode\":\"AP+STA\",";
  j += "\"sta_status\":" + String((int)WiFi.status()) + ",";
  j += "\"sta_status_text\":\"" + String(sta_status_text((int)WiFi.status())) + "\",";
  j += "\"ssid\":\"" + json_escape(WiFi.SSID()) + "\",";
  j += "\"bssid\":\"" + json_escape(WiFi.BSSIDstr()) + "\",";
  j += "\"ip\":\"" + json_escape(WiFi.localIP().toString()) + "\",";
  j += "\"rssi\":" + String((int)WiFi.RSSI()) + ",";
  j += "\"channel\":" + String((int)WiFi.channel()) + ",";
  j += "\"gateway\":\"" + json_escape(WiFi.gatewayIP().toString()) + "\",";
  j += "\"subnet\":\"" + json_escape(WiFi.subnetMask().toString()) + "\",";
  j += "\"dns\":\"" + json_escape(WiFi.dnsIP().toString()) + "\",";
  j += "\"mac\":\"" + json_escape(WiFi.macAddress()) + "\"";
  j += "},";

  j += "\"uplink\":{";
  j += "\"state\":\"" + String(uplink == CONNECTED ? "connected" : (uplink == TRY_HKU ? "hku" : "eduroam")) + "\",";
  j += "\"target\":\"" + String(current_target) + "\",";
  j += "\"attempts\":" + String(attempt_count) + ",";
  j += "\"connects\":" + String(connect_count) + ",";
  j += "\"losses\":" + String(loss_count) + ",";
  j += "\"connected_s\":" + String(up_s) + ",";
  j += "\"eduroam_seen\":" + String(eduroam_seen ? "true" : "false") + ",";
  j += "\"hku_seen\":" + String(hku_seen ? "true" : "false") + ",";
  j += "\"eduroam_rssi\":" + String(eduroam_rssi) + ",";
  j += "\"hku_rssi\":" + String(hku_rssi) + ",";
  j += "\"eduroam_channel\":" + String(eduroam_channel) + ",";
  j += "\"hku_channel\":" + String(hku_channel);
  j += "},";

  j += "\"ap\":{";
  j += "\"ssid\":\"" + String(AP_SSID) + "\",";
  j += "\"ip\":\"" + json_escape(WiFi.softAPIP().toString()) + "\",";
  j += "\"clients\":" + String(WiFi.softAPgetStationNum()) + ",";
  j += "\"channel\":" + String((int)WiFi.channel()) + ",";
  j += "\"mac\":\"" + json_escape(WiFi.softAPmacAddress()) + "\"";
  j += "},";

  j += "\"http\":{";
  j += "\"requests\":" + String(http_requests) + ",";
  j += "\"last_ms\":" + String(previous_request ? (millis() - previous_request) : 0);
  j += "},";

  j += "\"fetch\":{";
  j += "\"source\":\"";
  if (live_index.length() > 0) j += last_fetch_ok ? "live" : "partial"; else j += "embedded";
  j += "\",";
  j += "\"index\":" + String(live_index_ok ? "true" : "false") + ",";
  j += "\"picks\":" + String(live_picks_ok ? "true" : "false") + ",";
  j += "\"perf\":" + String(live_perf_ok ? "true" : "false") + ",";
  j += "\"last_s\":" + String(last_fetch_ms ? (millis() - last_fetch_ms) / 1000 : 0) + ",";
  j += "\"next_s\":" + String(next_fetch_at && next_fetch_at > millis() ? (next_fetch_at - millis()) / 1000 : 0) + ",";
  j += "\"code_index\":" + String(code_index) + ",";
  j += "\"code_picks\":" + String(code_picks) + ",";
  j += "\"code_perf\":" + String(code_perf) + ",";
  j += "\"interval_s\":" + String(FETCH_INTERVAL_OK_MS / 1000);
  j += "},";

  j += "\"ota\":{";
  j += "\"current\":" + String(FW_BUILD) + ",";
  j += "\"remote\":" + String(ota_remote_build) + ",";
  j += "\"status\":\"" + json_escape(ota_status) + "\"";
  j += "},";

  j += "\"futu\":{";
  j += "\"enabled\":" + String(FUTU_ENABLE ? "true" : "false") + ",";
  j += "\"bridge\":" + String(futu_bridge_alive() ? "true" : "false") + ",";
  j += "\"state\":\"" + json_escape(String(futu_state)) + "\",";
  j += "\"online\":" + String(futu.connected() ? "true" : "false") + ",";
  j += "\"server_ver\":" + String((long)futu.serverVer()) + ",";
  j += "\"conn_id\":" + String((unsigned long long)futu.connID()) + ",";
  j += "\"user_id\":" + String((unsigned long long)futu.loginUserID()) + ",";
  j += "\"acc_id\":" + String((unsigned long long)futu_acc_id) + ",";
  j += "\"cash\":" + String(futu.funds.cash, 2) + ",";
  j += "\"total_assets\":" + String(futu.funds.totalAssets, 2) + ",";
  j += "\"market_val\":" + String(futu.funds.marketVal, 2) + ",";
  j += "\"positions\":" + String((unsigned)futu.positions.size()) + ",";
  j += "\"rtt_ms\":" + String(futu.rttMs()) + ",";
  j += "\"trade_enabled\":" + String(trade_enabled ? "true" : "false") + ",";
  j += "\"signal\":\"" + json_escape(trade_signal_date) + "\",";
  j += "\"done\":\"" + json_escape(trade_signal_done) + "\",";
  j += "\"targets\":" + String((unsigned)trade_targets.size()) + ",";
  j += "\"plan\":\"" + json_escape(trade_last_plan) + "\",";
  j += "\"trade_error\":\"" + json_escape(trade_last_error) + "\"";
  j += "},";

  j += "\"events\":[";
  uint8_t start = event_len < EVENT_COUNT ? 0 : event_head;
  for (uint8_t k = 0; k < event_len; k++) {
    uint8_t idx = (start + k) % EVENT_COUNT;
    if (k) j += ",";
    j += "{\"age_s\":" + String((millis() - event_at[idx]) / 1000);
    j += ",\"text\":\"" + json_escape(String(event_text[idx])) + "\"}";
  }
  j += "]";
  j += "}";

  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json; charset=utf-8", j);
}

static void handleScan() {
  count_request();
  int n = WiFi.scanNetworks(false, true);
  String j;
  j.reserve(2200);
  j = "{\"networks\":[";
  if (n > 0) {
    for (int i = 0; i < n; i++) {
      if (i) j += ",";
      j += "{\"ssid\":\"" + json_escape(WiFi.SSID(i)) + "\",";
      j += "\"rssi\":" + String(WiFi.RSSI(i)) + ",";
      j += "\"channel\":" + String(WiFi.channel(i)) + ",";
      j += "\"security\":\"" + String(auth_text(WiFi.encryptionType(i))) + "\"}";
    }
  }
  j += "],\"count\":" + String(n) + "}";
  WiFi.scanDelete();
  add_event("manual scan: %d networks", n);
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json; charset=utf-8", j);
}

void setup() {
  Serial.begin(115200);
  futu.setTextSink(futu_text_sink);
  delay(400);
  add_event("boot: reset=%s", reset_reason_text(esp_reset_reason()));
  load_credentials();
  trade_prefs.begin("trade", false);
  trade_enabled = trade_prefs.getBool("enabled", false);
  trade_signal_done = trade_prefs.getString("done", "");

  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(false, false);
  boot_scan();

  WiFi.mode(WIFI_AP_STA);
  WiFi.setSleep(false);
  if (!WiFi.softAP(AP_SSID, AP_PASSWORD, 1, 0, 4)) {
    add_event("AP start failed");
  } else {
    add_event("AP %s up at %s", AP_SSID, WiFi.softAPIP().toString().c_str());
  }

  server.on("/", handleRoot);
  server.on("/dashboard", handleDashboard);
  server.on("/dashboard.html", handleDashboard);
  server.on("/api/status", handleStatus);
  server.on("/api/futu", handleFutu);
  server.on("/api/scan", handleScan);
  server.on("/picks.json", handlePicks);
  server.on("/kalman_union_perf.json", handlePerf);
  server.on("/favicon.ico", handleFavicon);
  server.onNotFound(handleNotFound);
  server.begin();
  add_event("HTTP server on port 80");

  if (eduroam_seen) {
    start_eduroam();
  } else if (hku_seen) {
    start_hku();
  } else {
    start_eduroam();
  }
}

void loop() {
  server.handleClient();
  futu_service_bridge();

  wl_status_t status = WiFi.status();
  if (status == WL_CONNECTED) {
    if (uplink != CONNECTED) {
      uplink = CONNECTED;
      connect_count++;
      connected_since = millis();
      next_fetch_at = 0;
      configTime(0, 0, "pool.ntp.org", "time.cloudflare.com");
      add_event("connected %s %s",
                WiFi.SSID().c_str(), WiFi.localIP().toString().c_str());
    }
  } else if (uplink == CONNECTED) {
    loss_count++;
    connected_since = 0;
    add_event("uplink lost");
    if (eduroam_seen) start_eduroam(); else start_hku();
  } else if (millis() - attempt_started > 20000) {
    if (uplink == TRY_EDUROAM) {
      start_hku();
    } else {
      start_eduroam();
    }
  }

  if (status == WL_CONNECTED &&
      (next_fetch_at == 0 || millis() >= next_fetch_at)) {
    bool ok = fetch_live_site();
    next_fetch_at = millis() + (ok ? FETCH_INTERVAL_OK_MS : FETCH_INTERVAL_FAIL_MS);
  }

  futu_task();

  if (millis() - last_report >= 10000) {
    last_report = millis();
    Serial.printf("STA status=%d ssid=%s ip=%s rssi=%d ap_clients=%d heap=%u\n",
                  (int)status, WiFi.SSID().c_str(),
                  WiFi.localIP().toString().c_str(), WiFi.RSSI(),
                  WiFi.softAPgetStationNum(), (unsigned)ESP.getFreeHeap());
  }
}
