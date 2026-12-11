#!/usr/bin/env python3
"""Dumb serial <-> Futu OpenD relay for the ESP32 trading client.

The ESP32 speaks the native Futu OpenD protocol (protobuf packets framed with
the 44-byte FT header) but is physically reachable only over USB serial.  This
relay forwards complete FT packets between the serial port and OpenD on
127.0.0.1:11111, passes ESP32 log lines through to stdout, and emits a
heartbeat line (ESP_BRIDGE) so the firmware knows the relay is alive.

It deliberately does not understand or modify any Futu message.

Usage:
    python3 tools/futu_usb_proxy.py [--port /dev/ttyACM0] [--baud 115200]
                                    [--tcp 127.0.0.1:11111]
"""

from __future__ import annotations

import argparse
import hashlib
import select
import socket
import struct
import sys
import time
import uuid

HEAD = struct.Struct("<1s1sI2B2I20s8s")  # 44 bytes
MAGIC = b"FT"
BEACON = b"ESP_BRIDGE\n"  # must not start with the FT packet magic
MAX_BODY = 1_000_000


def is_plausible(buf: bytearray, off: int) -> tuple[int, int] | None:
    """Return (proto_id, body_len) if buf[off:] starts a valid FT header."""
    if len(buf) - off < HEAD.size:
        return None
    f1, f2, proto, fmt, _ver, _serial, blen, _sha, _rsv = HEAD.unpack_from(buf, off)
    if f1 != b"F" or f2 != b"T":
        return None
    if fmt != 0 or not (1000 <= proto <= 3999) or blen > MAX_BODY:
        return None
    return proto, blen


def extract_packets(buf: bytearray, emit_text) -> list[bytes]:
    """Pop complete, SHA-valid FT packets from buf; print everything else."""
    out: list[bytes] = []
    while buf:
        i = buf.find(MAGIC)
        if i < 0:
            emit_text(bytes(buf))
            buf.clear()
            break
        if i > 0:
            emit_text(bytes(buf[:i]))
            del buf[:i]
        hdr = is_plausible(buf, 0)
        if hdr is None:
            emit_text(bytes(buf[:1]))
            del buf[:1]
            continue
        proto, blen = hdr
        total = HEAD.size + blen
        if len(buf) < total:
            break
        body = bytes(buf[HEAD.size:total])
        if hashlib.sha1(body).digest() != bytes(buf[16:36]):
            emit_text(bytes(buf[:1]))
            del buf[:1]
            continue
        out.append(bytes(buf[:total]))
        del buf[:total]
    return out


class TextSink:
    def __init__(self, on_line=None) -> None:
        self.pending = bytearray()
        self.on_line = on_line

    def __call__(self, data: bytes) -> None:
        self.pending += data
        while True:
            nl = self.pending.find(b"\n")
            if nl < 0:
                break
            line = bytes(self.pending[:nl]).rstrip(b"\r")
            del self.pending[: nl + 1]
            if line:
                text = line.decode("utf-8", "replace")
                print(f"esp32| {text}", flush=True)
                if self.on_line:
                    self.on_line(text)
        if len(self.pending) > 512:
            self.pending.clear()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--tcp", default="127.0.0.1:11111")
    ap.add_argument("--beacon", type=float, default=2.0)
    ap.add_argument(
        "--cmd",
        action="append",
        default=[],
        help="send FT_CMD:<cmd> to the firmware at startup "
        "(ENABLE, DISABLE, RUN, SELFTEST, STATUS); repeatable",
    )
    ap.add_argument(
        "--cmd-after",
        type=float,
        default=15.0,
        help="seconds to wait before sending --cmd lines (board boot + connect)",
    )
    args = ap.parse_args()

    try:
        import serial
    except ImportError:
        print("pyserial is required: pip install pyserial", file=sys.stderr)
        return 2

    host, port = args.tcp.rsplit(":", 1)
    try:
        sock = socket.create_connection((host, int(port)), timeout=5)
        sock.setblocking(False)
        print(f"openD: connected to {args.tcp}", flush=True)
    except OSError as exc:
        sock = None
        print(f"openD: not available ({exc}); serial-only mode", flush=True)

    ser = serial.Serial(
        args.port,
        args.baud,
        timeout=0,
        write_timeout=2,
        dsrdtr=False,
        rtscts=False,
    )
    try:
        ser.dtr = False
        ser.rts = False
    except Exception:
        pass
    print(f"serial: {args.port} @ {args.baud}", flush=True)

    acked: set[str] = set()

    def on_esp_line(text: str) -> None:
        if text.startswith("FT_ACK:"):
            acked.add(text[7:].strip())

    sink = TextSink(on_esp_line)
    ser_buf = bytearray()
    tcp_buf = bytearray()
    last_beacon = 0.0
    sent = recv = 0
    t_last = time.monotonic()
    start = time.monotonic()
    pending_cmds = [
        {
            "nonce": uuid.uuid4().hex[:8],
            "cmd": cmd,
            "tries": 0,
            "next": start + args.cmd_after,
        }
        for cmd in args.cmd
    ]

    while True:
        rlist = [ser] + ([sock] if sock is not None else [])
        try:
            readable, _, _ = select.select(rlist, [], [], 0.2)
        except (OSError, ValueError):
            break

        if ser in readable:
            try:
                chunk = ser.read(4096)
            except serial.SerialException as exc:
                print(f"serial error: {exc}", file=sys.stderr, flush=True)
                break
            if chunk:
                ser_buf += chunk
                for pkt in extract_packets(ser_buf, sink):
                    try:
                        sock.sendall(pkt)
                        sent += 1
                        proto = HEAD.unpack_from(pkt)[2]
                        print(f"esp32 -> OpenD proto={proto} len={len(pkt)}", flush=True)
                    except OSError as exc:
                        print(f"tcp send error: {exc}", file=sys.stderr, flush=True)

        if sock is not None and sock in readable:
            try:
                chunk = sock.recv(4096)
            except BlockingIOError:
                chunk = b""
            if not chunk:
                print("OpenD closed the connection", file=sys.stderr, flush=True)
                sock.close()
                sock = None
                continue
            tcp_buf += chunk
            for pkt in extract_packets(tcp_buf, lambda _b: None):
                try:
                    ser.write(pkt)
                    ser.flush()
                    recv += 1
                    proto = HEAD.unpack_from(pkt)[2]
                    print(f"OpenD -> esp32 proto={proto} len={len(pkt)}", flush=True)
                except serial.SerialException as exc:
                    print(f"serial write error: {exc}", file=sys.stderr, flush=True)
                    return 1

        now = time.monotonic()
        for item in list(pending_cmds):
            if item["nonce"] in acked:
                print(f"cmd: {item['cmd']} acknowledged", flush=True)
                pending_cmds.remove(item)
                continue
            if now < item["next"]:
                continue
            if item["tries"] >= 8:
                print(f"cmd: no ACK for {item['cmd']}", file=sys.stderr, flush=True)
                pending_cmds.remove(item)
                continue
            item["tries"] += 1
            item["next"] = now + 1.5
            print(
                f"cmd: send {item['cmd']} try {item['tries']} ({item['nonce']})",
                flush=True,
            )
            try:
                ser.write(f"FT_CMD:{item['nonce']}:{item['cmd']}\n".encode())
                ser.flush()
            except serial.SerialException:
                break

        if now - last_beacon >= args.beacon:
            last_beacon = now
            try:
                ser.write(BEACON)
            except serial.SerialException:
                break

        if now - t_last >= 30:
            print(f"stats: tx={sent} rx={recv}", flush=True)
            t_last = now

    try:
        if sock is not None:
            sock.close()
    finally:
        ser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
