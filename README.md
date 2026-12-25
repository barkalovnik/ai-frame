# S3-Frame — Pocket Bluetooth Photo Frame

[English](#english) · [Русский](#русский) · [Español](#español)

---

## English

**S3-Frame** is a tiny, standalone digital photo frame built on an **ESP32-S3 Mini** and a **1.8" ST7735 TFT screen (128×160)**.

You plug it into any USB power source or power bank, and it quietly cycles through your photos on its own. Whenever you want to add new pictures, crop them, or change the slideshow interval, you just open the **PWA web app** in Chrome or Edge and send them over **Bluetooth (BLE)** — no Wi-Fi setup, no cables, and no mobile app store needed.

### What's inside
- **`frame-s3-bluetooth.py`** — MicroPython firmware for the ESP32-S3 Mini. It creates a BLE service (`S3-Frame`), stores `40 KB` RGB565 frames in internal Flash (`/photos`), runs the slideshow timer, and lets you skip to the next photo with the `BOOT` button (`GPIO 0`).
- **`index.html`** (+ `manifest.webmanifest`, `sw.js`, `icon.svg`) — installable Web Bluetooth PWA that works on Windows, macOS, Linux, and Android. Includes drag/zoom cropping, rotation (`-180°…180°` + `90°`), brightness/contrast sliders, a 180° flip-on-send option (handy if the frame is mounted upside down), and Flash memory management.
- **`send-image-by-bluetooth.py`** — optional Python CLI script for sending a folder of images from a PC (`pip install pillow bleak`).

### Wiring (ESP32-S3 Mini → ST7735)
| Display | ESP32-S3 |
|---|---|
| VCC, LED | 3.3V |
| GND | GND |
| SCK | GPIO 4 |
| SDA / MOSI | GPIO 6 |
| CS | GPIO 7 |
| A0 / DC | GPIO 3 |
| RESET | GPIO 2 |

### Quick start
1. Flash MicroPython onto your ESP32-S3 Mini and upload `frame-s3-bluetooth.py` as `main.py`.
2. Serve the web app locally (Web Bluetooth requires `http://localhost` or `HTTPS`):
   ```bash
   python -m http.server 8000
   ```
3. Open `http://localhost:8000` in Chrome or Edge, click **Connect**, pick `S3-Frame`, crop your photos, and hit **Save to frame**.

*(Tip: if red and blue appear swapped on your display, change `BGR = True` to `BGR = False` in `frame-s3-bluetooth.py`.)*

---

## Русский

**S3-Frame** — это миниатюрная автономная фоторамка на **ESP32-S3 Mini** и экране **TFT 1.8" ST7735 (128×160)**.

Она работает сама по себе от обычной USB-зарядки или пауэрбанка и крутит загруженные фотографии по таймеру. А чтобы закинуть новые снимки, подрезать их или поменять интервал слайд-шоу, достаточно открыть **PWA-сайт** в Chrome или Edge и подключиться по **Bluetooth (BLE)** — без настройки Wi-Fi, проводов и установки приложений из сторов.

### Что в проекте
- **`frame-s3-bluetooth.py`** — прошивка на MicroPython для ESP32-S3 Mini. Поднимает BLE-устройство `S3-Frame`, сохраняет кадры (`40 КБ` в RGB565) во встроенную Flash-память (`/photos`), крутит слайд-шоу и переключает фото по короткому нажатию кнопки `BOOT` (`GPIO 0`).
- **`index.html`** (+ `manifest.webmanifest`, `sw.js`, `icon.svg`) — устанавливаемое PWA-приложение на Web Bluetooth (ПК и Android). Умеет двигать и зумить фото пальцем или мышкой, поворачивать на любой угол, подкручивать яркость и контраст, переворачивать кадр на `180°` при отправке (если экранчик закреплён вверх ногами) и управлять памятью рамки.
- **`send-image-by-bluetooth.py`** — консольный Python-скрипт для отправки папки с картинками с ПК (`pip install pillow bleak`).

### Подключение экрана (ESP32-S3 Mini → ST7735)
| Дисплей | ESP32-S3 |
|---|---|
| VCC, LED | 3.3V |
| GND | GND |
| SCK | GPIO 4 |
| SDA / MOSI | GPIO 6 |
| CS | GPIO 7 |
| A0 / DC | GPIO 3 |
| RESET | GPIO 2 |

### Быстрый старт
1. Залейте `frame-s3-bluetooth.py` на ESP32-S3 Mini с MicroPython под именем `main.py` и перезагрузите плату.
2. Поднимите локальный сервер (Web Bluetooth работает на `http://localhost` или `HTTPS`):
   ```bash
   python -m http.server 8000
   ```
3. Откройте `http://localhost:8000` в Chrome или Edge, нажмите **Подключиться**, выберите `S3-Frame`, откадрируйте фото и сохраните в память рамки.

*(Подсказка: если на вашем экране перепутаны красный и синий цвета, поменяйте `BGR = True` на `BGR = False` в `frame-s3-bluetooth.py`.)*

---

## Español

**S3-Frame** es un pequeño marco de fotos digital autónomo basado en un **ESP32-S3 Mini** y una pantalla **TFT ST7735 de 1.8" (128×160)**.

Funciona de forma independiente conectado a cualquier puerto USB o batería portátil, cambiando tus fotos automáticamente según el intervalo configurado. Para subir fotos nuevas, recortarlas o ajustar el tiempo, solo tienes que abrir la **app web PWA** en Chrome o Edge y enviarlas por **Bluetooth (BLE)**, sin configurar Wi-Fi ni cables.

### Qué incluye
- **`frame-s3-bluetooth.py`** — firmware en MicroPython para ESP32-S3 Mini. Anuncia el dispositivo BLE `S3-Frame`, guarda los fotogramas (`40 KB` RGB565) en la memoria Flash (`/photos`), gestiona el pase de diapositivas y permite avanzar a la siguiente foto con el botón `BOOT` (`GPIO 0`).
- **`index.html`** (+ `manifest.webmanifest`, `sw.js`, `icon.svg`) — PWA instalable con Web Bluetooth para PC y Android. Incluye recorte con arrastre y zoom, rotación (`-180°…180°` y `90°`), brillo y contraste, opción de volteo de `180°` al enviar (por si la pantalla está montada boca abajo) y gestión de la memoria del marco.
- **`send-image-by-bluetooth.py`** — script opcional en Python para enviar una carpeta de imágenes desde el PC (`pip install pillow bleak`).

### Inicio rápido
1. Sube `frame-s3-bluetooth.py` como `main.py` a tu ESP32-S3 Mini con MicroPython.
2. Inicia un servidor local (Web Bluetooth requiere `http://localhost` o `HTTPS`):
   ```bash
   python -m http.server 8000
   ```
3. Abre `http://localhost:8000` en Chrome o Edge, pulsa conectar, elige `S3-Frame`, ajusta tus fotos y guárdalas en el marco.
