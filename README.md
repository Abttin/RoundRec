<div align="center">

<img src="icon.png" width="120" alt="RoundRec icon" />

# RoundRec
![RoundRec screenshot](docs/screenshot.png)
**Record your screen as a Telegram round video message.**
A square camera follows your cursor, exports a 640×640 clip, and can send it straight to your Telegram chat.

Made by **CodeMate**

</div>

---

## Features

- Follows your mouse with smooth camera movement, across multiple monitors
- Exports exactly what Telegram video messages expect: 640×640, H.264, up to 60 seconds
- Optional microphone audio
- Draws the cursor on the video and highlights left clicks
- Global hotkey: **F9** starts and stops from any app
- Sends the finished clip to your Telegram bot chat, ready to forward
- Modern dark UI, no console window

## Download

Grab `RoundRec.exe` from the [Releases](../../releases) page and run it. Windows may show a SmartScreen warning the first time because the app is not code-signed. Choose **More info → Run anyway**.

## Run from source

Requires Windows and Python 3.10+.

```bash
git clone https://github.com/<Abttin>/RoundRec.git
cd RoundRec
pip install -r requirements.txt
```

Then double-click `roundrec.pyw` (no console window), or run `python roundrec.pyw`.

## Build the .exe yourself

Double-click `build_exe.bat`. The result is `dist\RoundRec.exe`.

You can also let GitHub build it: push a tag such as `v1.0.0` and the workflow in `.github/workflows/build.yml` attaches `RoundRec.exe` to a release.

## Usage

1. Pick a capture area with the slider. Smaller means more zoom on your cursor.
2. Press **F9** or click the big ring to start. The window minimizes.
3. Press **F9** again to stop. The clip is saved to `RoundRec` in your user folder.

## Send to Telegram

Telegram only shows a clip as a round video when it is sent as a _video note_, which needs a bot.

1. Message [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the **token**.
2. Open your new bot and send `/start`. The bot can't message you until you do.
3. Message [@userinfobot](https://t.me/userinfobot) to get your numeric **Chat ID**.
4. In RoundRec, turn on **Send to Telegram** and paste both values.

The round video arrives in your chat with the bot. Forward it to anyone.

## Privacy

- Recording and encoding happen locally.
- The bot token and Chat ID are saved as plain text in `~/.roundrec.json`. Don't share that file, and revoke the token with `/revoke` in BotFather if it leaks.
- The only network request is the optional upload to the Telegram Bot API.

## Troubleshooting

| Problem                 | Fix                                                                                                    |
| ----------------------- | ------------------------------------------------------------------------------------------------------ |
| "Bot token looks wrong" | Re-copy the token from BotFather                                                                       |
| "Telegram said no"      | Open your bot and send `/start` first, then check the Chat ID                                          |
| Saved without sound     | No microphone was found. Check Windows sound input settings                                            |
| Antivirus flags the exe | The app listens for a global hotkey, which some scanners dislike. Run from source or build it yourself |

## Roadmap

- [ ] Choose a microphone
- [ ] Custom hotkey
- [ ] Countdown before recording
- [ ] Code-signed releases

## License

[MIT](LICENSE) © 2026 CodeMate

---

<div dir="rtl">

### به فارسی

RoundRec از صفحه‌ی نمایش شما ویدیو مسیج گرد تلگرام می‌سازد. یک کادر مربعی دنبال موس حرکت می‌کند و خروجی ۶۴۰×۶۴۰ تا ۶۰ ثانیه ذخیره می‌شود. با F9 شروع و تمام می‌شود و می‌تواند ویدیو را با بات تلگرام برایتان بفرستد تا فوروارد کنید . ساخته‌ی تیم **CodeMate**.

</div>
