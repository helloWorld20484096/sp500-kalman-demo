// Minimal protobuf wire-format writer/reader for the Futu OpenD protocol.
//
// Only the subset needed by the ESP32 trading client is implemented, but the
// encoder/decoder are generic (varint, 64-bit, length-delimited, 32-bit).
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <string.h>

class PbWriter {
 public:
  PbWriter(uint8_t *buf, size_t cap) : buf_(buf), cap_(cap), len_(0), ok_(true) {}

  bool ok() const { return ok_; }
  size_t size() const { return len_; }
  const uint8_t *data() const { return buf_; }

  void putVarint(uint64_t v) {
    while (v >= 0x80) {
      put((uint8_t)((v & 0x7F) | 0x80));
      v >>= 7;
    }
    put((uint8_t)v);
  }

  void fieldVarint(uint32_t field, uint64_t v) {
    putVarint(((uint64_t)field << 3) | 0);
    putVarint(v);
  }
  void fieldInt32(uint32_t field, int32_t v) {
    fieldVarint(field, (uint64_t)(int64_t)v);
  }
  void fieldBool(uint32_t field, bool v) { fieldVarint(field, v ? 1 : 0); }
  void fieldDouble(uint32_t field, double v) {
    putVarint(((uint64_t)field << 3) | 1);
    uint64_t bits;
    memcpy(&bits, &v, sizeof(bits));
    for (int i = 0; i < 8; i++) put((uint8_t)(bits >> (8 * i)));
  }
  void fieldBytes(uint32_t field, const uint8_t *p, size_t n) {
    putVarint(((uint64_t)field << 3) | 2);
    putVarint(n);
    for (size_t i = 0; i < n; i++) put(p[i]);
  }
  void fieldString(uint32_t field, const char *s) {
    fieldBytes(field, (const uint8_t *)s, strlen(s));
  }
  void fieldMessage(uint32_t field, const PbWriter &m) {
    fieldBytes(field, m.data(), m.size());
  }

 private:
  void put(uint8_t b) {
    if (len_ < cap_) {
      buf_[len_++] = b;
    } else {
      ok_ = false;
    }
  }

  uint8_t *buf_;
  size_t cap_;
  size_t len_;
  bool ok_;
};

struct PbField {
  uint32_t id;
  uint32_t wire;
  uint64_t u64;         // varint value (wire 0)
  const uint8_t *data;  // length-delimited payload (wire 2)
  size_t len;
};

class PbReader {
 public:
  PbReader(const uint8_t *p, size_t n) : p_(p), end_(p + n), bad_(false) {}

  bool bad() const { return bad_; }

  bool next(PbField &out) {
    out = PbField{0, 0, 0, nullptr, 0};
    if (p_ >= end_) return false;
    uint64_t tag;
    if (!readVarint(&tag)) {
      bad_ = true;
      return false;
    }
    out.id = (uint32_t)(tag >> 3);
    out.wire = (uint32_t)(tag & 7);
    switch (out.wire) {
      case 0:
        if (!readVarint(&out.u64)) {
          bad_ = true;
          return false;
        }
        break;
      case 1:
        if (end_ - p_ < 8) {
          bad_ = true;
          return false;
        }
        out.data = p_;
        out.len = 8;
        p_ += 8;
        break;
      case 2: {
        uint64_t n;
        if (!readVarint(&n) || n > (uint64_t)(end_ - p_)) {
          bad_ = true;
          return false;
        }
        out.data = p_;
        out.len = (size_t)n;
        p_ += n;
        break;
      }
      case 5:
        if (end_ - p_ < 4) {
          bad_ = true;
          return false;
        }
        out.data = p_;
        out.len = 4;
        p_ += 4;
        break;
      default:
        bad_ = true;
        return false;
    }
    return true;
  }

  static bool findField(const uint8_t *p, size_t n, uint32_t id, PbField &out) {
    PbReader r(p, n);
    PbField f;
    while (r.next(f)) {
      if (f.id == id) {
        out = f;
        return true;
      }
    }
    return false;
  }

  static int32_t asInt32(const PbField &f) {
    return (int32_t)(uint32_t)f.u64;
  }
  static double asDouble(const PbField &f) {
    double d = 0;
    if (f.data && f.len == 8) memcpy(&d, f.data, 8);
    return d;
  }
  static bool asBool(const PbField &f) { return f.u64 != 0; }

 private:
  bool readVarint(uint64_t *v) {
    uint64_t result = 0;
    int shift = 0;
    while (p_ < end_ && shift < 64) {
      uint8_t b = *p_++;
      result |= (uint64_t)(b & 0x7F) << shift;
      if (!(b & 0x80)) {
        *v = result;
        return true;
      }
      shift += 7;
    }
    return false;
  }

  const uint8_t *p_;
  const uint8_t *end_;
  bool bad_;
};
