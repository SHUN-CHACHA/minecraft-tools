# Prism Ore — glowing-ore resource pack maker for Minecraft

**[English](#english) | [日本語](#japanese)**

![Diamond ore with the Rainbow + border effect](https://shun-chacha.github.io/homekura-live/tools/prism-ore/img/demo_rainbow.gif)

<a id="english"></a>

## English

**Prism Ore** (formerly *OreHighlighter*) is a free Windows app that makes a **Minecraft: Java Edition resource pack where diamond, gold, iron and other ores glow**, so they are easy to spot while mining. Just choose and click — no commands, no coding.

- **Download:** [PrismOre_v2.3.1.exe](https://github.com/SHUN-CHACHA/minecraft-tools/releases/download/prismore-v2.3.1/PrismOre_v2.3.1.exe) (Windows, about 46 MB, no install needed)
- **Website:** https://shun-chacha.github.io/homekura-live/tools/prism-ore/en/
- **Not an X-ray tool.** It only changes how ore blocks look — you still can't see through walls. Some servers don't allow texture packs like this, so please check the server rules first.

### Easy mode: 4 steps

1. **Choose your Minecraft** — installations from the official launcher and Prism Launcher are found automatically.
2. **Make a new pack, or edit one you have.**
3. **Choose the ores to light up** — 10 ores; deepslate ores glow too.
4. **Choose how they glow** (Rainbow + border / Border only / Blink) and press the green button. The pack is put straight into your Minecraft.

Then open **Options → Resource Packs** in Minecraft and turn the pack on.

![Prism Ore easy mode in English](https://shun-chacha.github.io/homekura-live/tools/prism-ore/img/screenshot_english.png)

### Advanced mode

- Make any block glow: combine a fill effect and a border (15 looks), with thickness, color, brightness and speed.
- Redraw HUD icons (hearts, hunger, armor, air, crosshair) in a pixel-art editor.
- Make items rainbow or blink, or replace them with your own picture.
- Use textures from other resource packs and mods.
- Packs made with Prism Ore can be reopened and edited on another PC.

### Language

Choose **English** with 🌐 at the top right of the app. To add your own language, press **Export translation template...** in the **Other** tab, translate the file (e.g. `ko_kr.json`) and put it in `%APPDATA%\PrismOre\lang`. The detailed user manual is in Japanese only.

### Windows warning

The exe isn't code-signed, so Windows may show “Windows protected your PC” the first time. Press **More info → Run anyway**. The exe is built on GitHub Actions; each release has a SHA256 checksum.

<a id="japanese"></a>

## 日本語

**Prism Ore**（旧名 OreHighlighter）は、ダイヤ鉱石などが光って見えるマイクラ（Java版）のリソースパックを、選んで押すだけで作れる無料の Windows アプリです。コマンドもプログラミングも使いません。

- **紹介ページ・ダウンロード:** https://shun-chacha.github.io/homekura-live/tools/prism-ore/
- **使用マニュアル:** [使用マニュアル.html](./使用マニュアル.html)（アプリの「その他」タブからも開けます）
- **X-ray（透視）ではありません。** 鉱石の見た目が目立つだけで、壁の向こうは見えません。鉱石を目立たせるパックを禁止しているサーバーもあるので、先にルールを確かめてください。

## Run from source / ソースから動かす

```
pip install PyQt6 Pillow
python main.py
```

- Tests / テスト: `python tests/run_tests.py`
- Build the exe / exe を作る: `python build_and_package.py`（リリースは `prismore-v*` のタグを push すると GitHub Actions が作ります）

## License

MIT License — Copyright (c) 2026 旬茶 (Shun-cha). Prism Ore is an unofficial fan-made tool, not affiliated with Mojang or Microsoft.
