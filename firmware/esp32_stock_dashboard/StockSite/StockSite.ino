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

#include "site_data.h"
#include "eduroam_secret.h"
#include "version.h"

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
  delay(400);
  add_event("boot: reset=%s", reset_reason_text(esp_reset_reason()));
  load_credentials();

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

  wl_status_t status = WiFi.status();
  if (status == WL_CONNECTED) {
    if (uplink != CONNECTED) {
      uplink = CONNECTED;
      connect_count++;
      connected_since = millis();
      next_fetch_at = 0;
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

  if (millis() - last_report >= 10000) {
    last_report = millis();
    Serial.printf("STA status=%d ssid=%s ip=%s rssi=%d ap_clients=%d heap=%u\n",
                  (int)status, WiFi.SSID().c_str(),
                  WiFi.localIP().toString().c_str(), WiFi.RSSI(),
                  WiFi.softAPgetStationNum(), (unsigned)ESP.getFreeHeap());
  }
}
