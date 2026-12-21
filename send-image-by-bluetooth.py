#!/usr/bin/env python3
"""
Показ картинок из папки generated_images на ESP32-S3 Mini по Bluetooth (BLE).
Работает вместе с frame-s3-bluetooth.py на ESP32-S3.

Подготовка:
    pip install pillow bleak

Запуск:
    python send-image-by-bluetooth.py
    python send-image-by-bluetooth.py --name S3-Frame --interval 5 --shuffle
    python send-image-by-bluetooth.py --once
    python send-image-by-bluetooth.py другая_папка --fit contain
Остановить: Ctrl+C.
"""
import argparse
import asyncio
import os
import random
import sys
import zlib

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("Нужна библиотека Pillow:  pip install pillow")

try:
    from bleak import BleakClient, BleakScanner
except ImportError:
    sys.exit("Нужна библиотека Bleak:   pip install bleak")

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif")
DEFAULT_FOLDER = "generated_images"
DEFAULT_NAME = "S3-Frame"

NUS_RX_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NUS_TX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


def list_images(folder):
    if not os.path.isdir(folder):
        return []
    return sorted(os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(IMAGE_EXT))


def to_rgb565(img, w, h, fit):
    """Картинка -> байты RGB565 (старший байт первым), как нужно дисплею ST7735."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    if fit == "stretch":
        img = img.resize((w, h), Image.LANCZOS)
    elif fit == "contain":
        img = ImageOps.contain(img, (w, h), Image.LANCZOS)
        canvas = Image.new("RGB", (w, h), (0, 0, 0))
        canvas.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
        img = canvas
    else:
        img = ImageOps.fit(img, (w, h), Image.LANCZOS)
    px = img.tobytes()
    out = bytearray(w * h * 2)
    j = 0
    for i in range(0, len(px), 3):
        c = ((px[i] & 0xF8) << 8) | ((px[i + 1] & 0xFC) << 3) | (px[i + 2] >> 3)
        out[j] = c >> 8
        out[j + 1] = c & 0xFF
        j += 2
    return bytes(out)


class BLETransport:
    def __init__(self, client):
        self.client = client
        self._buf = bytearray()
        self._lines = asyncio.Queue()

    def _on_notify(self, _sender, data):
        self._buf.extend(data)
        while b"\n" in self._buf:
            idx = self._buf.index(b"\n")
            line = self._buf[:idx].decode("utf-8", "replace").strip()
            del self._buf[:idx + 1]
            self._lines.put_nowait(line)

    async def start(self):
        await self.client.start_notify(NUS_TX_UUID, self._on_notify)

    async def read_line(self, timeout=15.0):
        return await asyncio.wait_for(self._lines.get(), timeout=timeout)

    async def send_cmd(self, text):
        await self.client.write_gatt_char(NUS_RX_UUID, (text + "\n").encode(), response=True)


async def send_one(transport, path, fit, cache, chunk_size, delay_ms):
    await transport.send_cmd("READY?")
    parts = (await transport.read_line()).split()
    if len(parts) < 3 or parts[0] != "READY":
        raise RuntimeError("Неожиданный ответ платы: %s" % " ".join(parts))

    w, h = int(parts[1]), int(parts[2])
    esp_mtu = int(parts[3]) if len(parts) > 3 else 23
    # Ограничиваем размер чанка согласованным MTU на ESP32 (минус 3 байта ATT-заголовка)
    eff_chunk = min(chunk_size, max(20, esp_mtu - 3))

    key = (path, w, h, fit)
    if key not in cache:
        with Image.open(path) as img:
            img.load()
            cache[key] = to_rgb565(img, w, h, fit)
    payload = cache[key]
    crc = zlib.crc32(payload) & 0xFFFFFFFF

    await transport.send_cmd("IMG1 %d %d %08x" % (w, h, crc))
    go = await transport.read_line()
    if go != "GO":
        return go

    delay_s = delay_ms / 1000.0
    for i in range(0, len(payload), eff_chunk):
        await transport.client.write_gatt_char(
            NUS_RX_UUID,
            payload[i:i + eff_chunk],
            response=False,
        )
        if delay_s > 0:
            await asyncio.sleep(delay_s)

    return await transport.read_line(timeout=20.0)


async def run(args):
    images = list_images(args.folder)
    if not images:
        print("В папке %s нет картинок (%s)." % (args.folder, ", ".join(IMAGE_EXT)))
        return 1

    print("Поиск BLE-устройства %r..." % args.name)
    device = await BleakScanner.find_device_by_name(args.name, timeout=10.0)
    if device is None:
        print("Устройство %r не найдено. Проверь, что ESP32-S3 включён и запущен frame-s3-bluetooth.py." % args.name)
        return 1

    print("Подключение к %s (%s)..." % (device.name, device.address))
    cache = {}
    async with BleakClient(device) as client:
        transport = BLETransport(client)
        await transport.start()
        print("Картинок: %d, интервал %g с. Остановить: Ctrl+C" % (len(images), args.interval))

        while True:
            order = images[:]
            if args.shuffle:
                random.shuffle(order)
            for n, path in enumerate(order):
                reply = None
                for attempt in range(1, 4):
                    try:
                        reply = await send_one(transport, path, args.fit, cache, args.chunk, args.delay)
                    except Exception as e:
                        print("  ошибка передачи (%s), попытка %d из 3" % (e, attempt))
                        await asyncio.sleep(1.5)
                        continue
                    if reply == "OK":
                        break
                    print("  плата ответила: %s, повтор" % reply)
                if reply != "OK":
                    print("Не удалось отправить %s." % os.path.basename(path))
                    return 1
                print("[%d/%d] %s" % (n + 1, len(order), os.path.basename(path)))
                if not (args.once and n == len(order) - 1):
                    await asyncio.sleep(args.interval)
            if args.once:
                return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Показ картинок на ESP32-S3 Mini по Bluetooth (BLE)")
    parser.add_argument("folder", nargs="?", default=DEFAULT_FOLDER, help="папка с картинками (по умолчанию generated_images)")
    parser.add_argument("--name", default=DEFAULT_NAME, help="BLE-имя платы (по умолчанию S3-Frame)")
    parser.add_argument("--interval", type=float, default=10, help="секунд на каждую картинку (по умолчанию 10)")
    parser.add_argument("--fit", choices=("cover", "contain", "stretch"), default="cover",
                        help="cover - заполнить экран с обрезкой, contain - вписать целиком, stretch - растянуть")
    parser.add_argument("--chunk", type=int, default=240, help="макс. размер BLE-чанка в байтах (по умолчанию 240)")
    parser.add_argument("--delay", type=float, default=8.0, help="пауза между чанками в мс (по умолчанию 8)")
    parser.add_argument("--shuffle", action="store_true", help="показывать в случайном порядке")
    parser.add_argument("--once", action="store_true", help="показать каждую картинку один раз и выйти")
    args = parser.parse_args(argv)

    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\nОстановлено.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
