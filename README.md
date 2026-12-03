# agy-usage-eyes

Robot eyes (ESP32 + OLED) that show how much of your **Google Antigravity CLI (`agy`) quota** you have used. You stop typing `/usage` again and again, you just look at the eyes.

| Used | Eyes |
|---|---|
| under 40% | happy |
| 40% to 74% | tired |
| 75% to 99% | angry |
| 100% | asleep (eyes closed) |

Change the numbers at the top of the usage section in the `.ino` file. The simulator lets you tune them first.

## How it works

1. `agy` has an official **status line** feature. It runs a script of yours and pipes a JSON payload to it. The payload has a `quota` field with the remaining fraction and reset time of each quota bucket. Docs: https://antigravity.google/docs/cli/statusline/
2. `laptop/agy_usage_eyes.py` reads that JSON, takes the tightest Gemini bucket (5-hour or weekly, whichever is closer to empty), and sends `http://<esp32-ip>/usage?used=NN` to the ESP32.
3. The ESP32 changes the eyes. All the buttons of the old RoboEyes dashboard still work.

No undocumented endpoints, no tokens, no login. The script only sees what `agy` hands it, so numbers update **only while `agy` is running**.

## Parts

- `simulator/index.html` - open in a browser, drag the slider, watch the eyes. No hardware needed.
- `firmware/agy_usage_eyes/agy_usage_eyes.ino` - the RoboEyes ESP32 dashboard plus the `/usage` endpoint.
- `laptop/agy_usage_eyes.py` - the status line script (Python 3, standard library only).

## Setup

### 1. Try the simulator
Open `simulator/index.html` in Chrome or Firefox.

### 2. Flash the ESP32
Wiring: OLED SDA to GPIO 21, SCL to GPIO 22, address 0x3C (same as your dashboard).
In Arduino IDE install: Adafruit GFX Library, Adafruit SSD1306, FluxGarage RoboEyes. Board: ESP32 Dev Module.
Open `firmware/agy_usage_eyes/agy_usage_eyes.ino`, set `ssid` and `password`, flash. Open Serial Monitor at 115200 to see the IP address it prints.

Test it from the laptop (use your IP):
```
curl "http://192.168.1.50/usage?used=20"     # happy
curl "http://192.168.1.50/usage?used=60"     # tired
curl "http://192.168.1.50/usage?used=90"     # angry
curl "http://192.168.1.50/usage?used=100"    # asleep
curl "http://192.168.1.50/usage"             # shows current state as JSON
```

### 3. Look at what agy really sends (do this once)
Bucket names are not listed in the docs, so look at them first:
```
mkdir -p ~/.gemini/antigravity-cli
cp laptop/agy_usage_eyes.py ~/.gemini/antigravity-cli/agy_usage_eyes.py
chmod +x ~/.gemini/antigravity-cli/agy_usage_eyes.py
```
Edit `~/.gemini/antigravity-cli/settings.json` and add (keep your other settings; use your own path and ESP32 IP):
```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 ~/.gemini/antigravity-cli/agy_usage_eyes.py --host 192.168.1.50"
  }
}
```
Start `agy`, send one message, then run:
```
python3 ~/.gemini/antigravity-cli/agy_usage_eyes.py --dump
```
It prints the `quota` part and which buckets it will count. If the Gemini bucket names do not contain the word "gemini", add `--match <word>` or `--bucket <exact id>` to the command in `settings.json`.

The latest payload is saved at `~/.cache/agy-usage-eyes/last_payload.json` (it contains your email; do not share it).

### 4. Done
Use `agy` as usual. The status bar shows e.g. `eyes: 38% used (resets 2h10m)` and the eyes follow.

## Script options
```
--host IP         ESP32 address (or env AGY_EYES_HOST)
--match REGEX     which buckets count (default "gemini", env AGY_EYES_MATCH)
--bucket ID       use exactly one bucket
--dump            show what the script sees
--send PERCENT    send a number to the ESP32 (test)
--quiet           print nothing to the status bar
```
If the ESP32 is off, the script stays silent and agy is not affected. The same number is sent at most once a minute.

## Status of testing
- Tested: firmware compiles for ESP32 (arduino-cli, esp32 core 3.3.12); script tested with made-up payloads and a fake ESP32 server; simulator checked in headless Chrome.
- **Not tested on real hardware.**
- **Not tested with a real `agy` payload.** The `quota` field layout comes from the docs; the exact bucket names are a guess until you run `--dump`.
- If the ESP32 gets no update for 30 minutes while asleep it wakes up on its own, so it does not stay asleep after the quota resets.

## Credits
Eye animation: [FluxGarage RoboEyes](https://github.com/FluxGarage/RoboEyes). Dashboard: [RoboEyes-ESP32-Full-Web-Dashboard](https://github.com/nadeem9986/RoboEyes-ESP32-Full-Web-Dashboard). License: MIT.
