# Автономная BLE-фоторамка для ESP32-S3 Mini + TFT 1.8" 128x160 (ST7735).
# Работает вместе с PWA-приложением index.html (Web Bluetooth).
#
# Возможности:
# - Хранение кадров (40 КБ RGB565) во внутренней Flash-памяти (папка /photos).
# - Автономное слайд-шоу с настраиваемым интервалом и порядком (config.json).
# - Управление по BLE: загрузка, просмотр списка, переключение, удаление, настройки.
# - Кнопка BOOT (GPIO 0 на ESP32-S3): короткое нажатие переключает следующее фото.
#
# Распиновка по умолчанию (ESP32-S3 SuperMini / S3-Zero / LOLIN S3 Mini):
#   VCC, LED -> 3.3V
#   GND      -> GND
#   SCK      -> GPIO 4
#   SDA/MOSI -> GPIO 6
#   CS       -> GPIO 7
#   A0/DC    -> GPIO 3
#   RESET    -> GPIO 2
#   BOOT     -> GPIO 0 (встроенная кнопка)

import os
import time
import struct
import binascii
import gc
import json
import random
import bluetooth
from micropython import const
from machine import Pin, SPI
import framebuf

# ---------------- НАСТРОЙКИ ----------------
BLE_NAME = "S3-Frame"
PHOTOS_DIR = "photos"
CONFIG_FILE = "frame_config.json"
BOOT_PIN = 0                             # На ESP32-S3 кнопка BOOT обычно на GPIO 0

_IRQ_CENTRAL_CONNECT = const(1)
_IRQ_CENTRAL_DISCONNECT = const(2)
_IRQ_GATTS_WRITE = const(3)
_IRQ_MTU_EXCHANGED = const(21)

_FLAG_WRITE = const(0x0008)
_FLAG_WRITE_NO_RESPONSE = const(0x0004)
_FLAG_NOTIFY = const(0x0010)

# Nordic UART Service (NUS) UUIDs
_NUS_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
_NUS_RX = (bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E"), _FLAG_WRITE | _FLAG_WRITE_NO_RESPONSE)
_NUS_TX = (bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E"), _FLAG_NOTIFY)
_NUS_SERVICE = (_NUS_UUID, (_NUS_TX, _NUS_RX))

# ---------------- ПИНЫ И НАСТРОЙКИ ЭКРАНА (ESP32-S3) ----------------
SCK_PIN = 4
MOSI_PIN = 6
DC_PIN = 3
CS_PIN = 7
RST_PIN = 2

ROTATION = 0
BGR = True
INVERT = False
COL_OFFSET = 0
ROW_OFFSET = 0
SPI_BAUD = 10000000

_MADCTL_ROT = (0xC0, 0xA0, 0x00, 0x60)


class ST7735:
    def __init__(self, spi, dc, cs, rst, rotation=0):
        self.spi = spi
        self.dc = Pin(dc, Pin.OUT, value=0)
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.rst = Pin(rst, Pin.OUT, value=1)
        self.rotation = rotation % 4
        if self.rotation % 2:
            self.width, self.height = 160, 128
        else:
            self.width, self.height = 128, 160
        self.buf = bytearray(self.width * self.height * 2)
        self.fb = framebuf.FrameBuffer(self.buf, self.width, self.height, framebuf.RGB565)
        self._init()

    def cmd(self, c, data=None):
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes([c]))
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def _init(self):
        self.rst(1); time.sleep_ms(50)
        self.rst(0); time.sleep_ms(50)
        self.rst(1); time.sleep_ms(150)
        self.cmd(0x01); time.sleep_ms(150)
        self.cmd(0x11); time.sleep_ms(255)
        self.cmd(0xB1, b"\x01\x2C\x2D")
        self.cmd(0xB2, b"\x01\x2C\x2D")
        self.cmd(0xB3, b"\x01\x2C\x2D\x01\x2C\x2D")
        self.cmd(0xB4, b"\x07")
        self.cmd(0xC0, b"\xA2\x02\x84")
        self.cmd(0xC1, b"\xC5")
        self.cmd(0xC2, b"\x0A\x00")
        self.cmd(0xC3, b"\x8A\x2A")
        self.cmd(0xC4, b"\x8A\xEE")
        self.cmd(0xC5, b"\x0E")
        self.cmd(0x21 if INVERT else 0x20)
        self.cmd(0x36, bytes([_MADCTL_ROT[self.rotation] | (0x08 if BGR else 0x00)]))
        self.cmd(0x3A, b"\x05")
        self.cmd(0xE0, b"\x02\x1c\x07\x12\x37\x32\x29\x2d\x29\x25\x2B\x39\x00\x01\x03\x10")
        self.cmd(0xE1, b"\x03\x1d\x07\x06\x2E\x2C\x29\x2D\x2E\x2E\x37\x3F\x00\x00\x02\x10")
        self.cmd(0x13); time.sleep_ms(10)
        self.cmd(0x29); time.sleep_ms(100)

    def _window(self, x0, y0, x1, y1):
        if self.rotation % 2:
            xo, yo = ROW_OFFSET, COL_OFFSET
        else:
            xo, yo = COL_OFFSET, ROW_OFFSET
        self.cmd(0x2A, struct.pack(">HH", x0 + xo, x1 + xo))
        self.cmd(0x2B, struct.pack(">HH", y0 + yo, y1 + yo))

    def show(self):
        self._window(0, 0, self.width - 1, self.height - 1)
        self.cs(0)
        self.dc(0)
        self.spi.write(b"\x2C")
        self.dc(1)
        self.spi.write(self.buf)
        self.cs(1)


gc.collect()
ble = bluetooth.BLE()
ble.active(True)
try:
    ble.config(mtu=512)
except Exception:
    pass
try:
    ble.config(gap_name=BLE_NAME)
except Exception:
    pass
gc.collect()

try:
    spi = SPI(1, baudrate=SPI_BAUD, polarity=0, phase=0, sck=Pin(SCK_PIN), mosi=Pin(MOSI_PIN))
except Exception:
    spi = SPI(2, baudrate=SPI_BAUD, polarity=0, phase=0, sck=Pin(SCK_PIN), mosi=Pin(MOSI_PIN))

d = ST7735(spi, DC_PIN, CS_PIN, RST_PIN, ROTATION)
W, H = d.width, d.height
FRAME_BYTES = W * H * 2
buf_mv = memoryview(d.buf)


def status(*lines):
    """Текст на чёрном экране (только латиница)."""
    d.fb.fill(0)
    y = H // 2 - len(lines) * 6
    for i, s in enumerate(lines):
        s = str(s)[:W // 8]
        d.fb.text(s, (W - len(s) * 8) // 2, y + i * 12, 0xFFFF if i else 0x60FC)
    d.show()


def ensure_photos_dir():
    try:
        os.mkdir(PHOTOS_DIR)
    except OSError:
        pass


def list_photos():
    ensure_photos_dir()
    try:
        files = [f for f in os.listdir(PHOTOS_DIR) if f.endswith(".rgb")]
        files.sort()
        return files
    except OSError:
        return []


def free_flash_kb():
    try:
        st = os.statvfs("/")
        return (st[0] * st[3]) // 1024
    except Exception:
        return 0


def safe_name(name):
    out = []
    for ch in name:
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch in ("_", "-", "."):
            out.append(ch)
    s = "".join(out)[:32]
    if not s or s.startswith("."):
        s = "img_" + str(time.ticks_ms())
    if not s.endswith(".rgb"):
        s += ".rgb"
    return s


def load_config():
    cfg = {"interval": 10, "shuffle": 0}
    try:
        with open(CONFIG_FILE, "r") as f:
            data = json.load(f)
            cfg["interval"] = max(1, int(data.get("interval", 10)))
            cfg["shuffle"] = 1 if data.get("shuffle", 0) else 0
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f)
        return True
    except Exception as e:
        print("Config save err:", e)
        return False


def show_photo_file(name):
    path = PHOTOS_DIR + "/" + name
    try:
        with open(path, "rb") as f:
            n = f.readinto(d.buf)
        if n == FRAME_BYTES:
            d.show()
            return True
    except OSError as e:
        print("Read photo err:", e)
    return False


def _adv_payload(name=None, services=None):
    payload = bytearray()

    def _append(adv_type, value):
        payload.extend(struct.pack("BB", len(value) + 1, adv_type))
        payload.extend(value)

    _append(0x01, b"\x06")
    if name:
        _append(0x09, name.encode())
    if services:
        for uuid in services:
            b = bytes(uuid)
            if len(b) == 2:
                _append(0x03, b)
            elif len(b) == 4:
                _append(0x05, b)
            elif len(b) == 16:
                _append(0x07, b)
    return payload


class BLEFrameServer:
    def __init__(self, cfg):
        self.cfg = cfg
        self.conn_handle = None
        self.mtu = 23
        self.receiving = False
        self.pos = 0
        self.expected_crc = 0
        self.save_target = None
        self.frame_ready = False
        self.cmd_queue = []

        ((self.tx_handle, self.rx_handle),) = ble.gatts_register_services((_NUS_SERVICE,))
        try:
            ble.gatts_set_buffer(self.rx_handle, 512, False)
        except Exception:
            pass

        ble.irq(self._irq)
        self._advertise()

    def _advertise(self):
        adv = _adv_payload(name=BLE_NAME)
        resp = _adv_payload(services=[_NUS_UUID])
        ble.gap_advertise(100_000, adv_data=adv, resp_data=resp)

    def notify(self, text):
        if self.conn_handle is not None:
            try:
                ble.gatts_notify(self.conn_handle, self.tx_handle, text.encode())
                time.sleep_ms(8)
            except OSError as e:
                print("notify error:", e)

    def _irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            conn_handle, _, _ = data
            self.conn_handle = conn_handle
            self.receiving = False
            self.pos = 0
            self.frame_ready = False
            print("BLE connected:", conn_handle)

        elif event == _IRQ_CENTRAL_DISCONNECT:
            conn_handle, _, _ = data
            print("BLE disconnected:", conn_handle)
            self.conn_handle = None
            self.receiving = False
            self.pos = 0
            self.frame_ready = False
            self._advertise()

        elif event == _IRQ_MTU_EXCHANGED:
            conn_handle, mtu = data
            if conn_handle == self.conn_handle:
                self.mtu = mtu
                print("BLE MTU:", mtu)

        elif event == _IRQ_GATTS_WRITE:
            conn_handle, value_handle = data
            if conn_handle != self.conn_handle or value_handle != self.rx_handle:
                return
            chunk = ble.gatts_read(self.rx_handle)
            if not chunk:
                return

            if self.receiving:
                take = min(len(chunk), FRAME_BYTES - self.pos)
                buf_mv[self.pos:self.pos + take] = chunk[:take]
                self.pos += take
                if self.pos >= FRAME_BYTES:
                    self.receiving = False
                    self.frame_ready = True
                return

            try:
                cmd = chunk.decode().strip()
            except Exception:
                return
            if cmd:
                self.cmd_queue.append(cmd)


def main():
    ensure_photos_dir()
    cfg = load_config()
    srv = BLEFrameServer(cfg)

    try:
        btn = Pin(BOOT_PIN, Pin.IN, Pin.PULL_UP)
    except Exception:
        btn = None
    btn_last = 1

    mac = ":".join("%02X" % b for b in ble.config("mac")[1])
    print("BLE ready:", BLE_NAME, mac)

    photos = list_photos()
    idx = 0
    if photos:
        show_photo_file(photos[0])
    else:
        status("BLE Ready", BLE_NAME, "No photos", "Use Web App")

    last_switch = time.ticks_ms()

    while True:
        # 1. Обработка входящих BLE-команд
        while srv.cmd_queue:
            cmd = srv.cmd_queue.pop(0)
            print("BLE CMD:", cmd)
            parts = cmd.split()
            op = parts[0] if parts else ""

            if op == "READY?":
                srv.notify("READY %d %d %d %d %d %d\n" % (
                    W, H, srv.mtu, cfg["interval"], cfg["shuffle"], free_flash_kb()
                ))

            elif op == "LIST":
                photos = list_photos()
                for name in photos:
                    srv.notify("ITEM %s\n" % name)
                srv.notify("ENDLIST\n")

            elif op in ("IMG1", "SAVE") and len(parts) >= 4:
                # IMG1 <w> <h> <crc>  или  SAVE <w> <h> <crc> [name]
                try:
                    w, h, crc = int(parts[1]), int(parts[2]), int(parts[3], 16)
                except ValueError:
                    srv.notify("ERR header\n")
                    continue
                if (w, h) != (W, H):
                    srv.notify("ERR size %dx%d\n" % (W, H))
                    continue
                srv.expected_crc = crc
                srv.save_target = safe_name(parts[4]) if (op == "SAVE" and len(parts) >= 5) else None
                srv.pos = 0
                srv.frame_ready = False
                srv.receiving = True
                srv.notify("GO\n")

            elif op == "SHOW" and len(parts) >= 2:
                name = safe_name(parts[1])
                if show_photo_file(name):
                    last_switch = time.ticks_ms()
                    if name in photos:
                        idx = photos.index(name)
                    srv.notify("OK\n")
                else:
                    srv.notify("ERR notfound\n")

            elif op == "DEL" and len(parts) >= 2:
                name = safe_name(parts[1])
                try:
                    os.remove(PHOTOS_DIR + "/" + name)
                    photos = list_photos()
                    idx = 0
                    if not photos:
                        status("BLE Ready", BLE_NAME, "No photos")
                    srv.notify("OK\n")
                except OSError:
                    srv.notify("ERR del\n")

            elif op == "CLEAR":
                for name in list_photos():
                    try:
                        os.remove(PHOTOS_DIR + "/" + name)
                    except OSError:
                        pass
                photos = []
                idx = 0
                status("BLE Ready", BLE_NAME, "Cleared")
                srv.notify("OK\n")

            elif op == "CFG" and len(parts) >= 3:
                try:
                    cfg["interval"] = max(1, int(parts[1]))
                    cfg["shuffle"] = 1 if int(parts[2]) else 0
                    save_config(cfg)
                    last_switch = time.ticks_ms()
                    srv.notify("OK\n")
                except ValueError:
                    srv.notify("ERR cfg\n")

            else:
                srv.notify("ERR cmd\n")

        # 2. Завершение приёма кадра по BLE
        if srv.frame_ready:
            srv.frame_ready = False
            crc = binascii.crc32(d.buf) & 0xFFFFFFFF
            if crc != srv.expected_crc:
                print("ERR crc:", hex(crc), hex(srv.expected_crc))
                srv.notify("ERR crc\n")
            else:
                if srv.save_target:
                    try:
                        with open(PHOTOS_DIR + "/" + srv.save_target, "wb") as f:
                            f.write(d.buf)
                        photos = list_photos()
                        if srv.save_target in photos:
                            idx = photos.index(srv.save_target)
                    except OSError as e:
                        print("Save file err:", e)
                        srv.notify("ERR flash\n")
                        continue
                d.show()
                last_switch = time.ticks_ms()
                srv.notify("OK\n")

        # 3. Кнопка BOOT — ручное переключение на следующее фото
        if btn is not None and not srv.receiving:
            val = btn.value()
            if btn_last == 1 and val == 0 and photos:
                idx = (idx + 1) % len(photos)
                show_photo_file(photos[idx])
                last_switch = time.ticks_ms()
                time.sleep_ms(180)
            btn_last = val

        # 4. Автономное слайд-шоу по таймеру
        if len(photos) > 1 and not srv.receiving:
            if time.ticks_diff(time.ticks_ms(), last_switch) >= cfg["interval"] * 1000:
                if cfg["shuffle"]:
                    nxt = random.randrange(len(photos))
                    if nxt == idx:
                        nxt = (idx + 1) % len(photos)
                    idx = nxt
                else:
                    idx = (idx + 1) % len(photos)
                show_photo_file(photos[idx])
                last_switch = time.ticks_ms()

        time.sleep_ms(10)


if __name__ == "__main__":
    main()
