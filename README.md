# SHUN-CHA's Minecraft Tools

このリポジトリには、複数のMinecraft MOD/プラグイン/ツールのソースコードをまとめています。

**jarは「ダウンロード」からどうぞ。**

## Mods / Plugins / Tools

- [HeadFirework](./headfirework/)([ダウンロード](https://github.com/SHUN-CHACHA/minecraft-tools/releases)) — Fabric MOD版。火薬+染料+プレイヤーヘッドから専用の花火の星を作り、打ち上げると爆発の瞬間にそのプレイヤーの顔が浮かび上がる演出を追加します。シングルプレイヤーでもマルチサーバーでも動作し、マルチサーバーの場合はクライアント側の操作が必要なければサーバー側だけでも動作します。
  - バージョン: 正式版 v1.4.0(Minecraft 26.4 / 26.4.1対応) / Minecraft 26.3向けは v1.2.2 / Minecraft 26.2向けは v1.1.6
  - 使用説明書: [日本語](./headfirework/docs/HeadFirework_使用説明書_JP.md) / [English](./headfirework/docs/HeadFirework_User_Guide_EN.md)
  - クラフトレシピ集: [日本語](./headfirework/docs/HeadFirework_クラフトレシピ集.md) / [English](./headfirework/docs/HeadFirework_Crafting_Recipes_EN.md)
- [HeadFirework Paper Plugin](./headfirework-paper/)([ダウンロード](https://github.com/SHUN-CHACHA/minecraft-tools/releases)) — Paperサーバー用プラグイン版。同じ演出をサーバー側だけの導入で実現できます(参加者側の導入は不要)。コマンド応答・GUI・アイテム名はプレイヤーのクライアント言語設定(日本語/英語)に応じて自動的に切り替わります。

  ![HeadFirework Paper デモ](./headfirework-paper/docs/images/demo.gif)

  - バージョン: 正式版 v1.2.3(Minecraft 26.2 / 26.3 / 26.4 / 26.4.1対応、Paper・Purpur。開発用のコマンドtestheadを、普段のサーバーでは使えないようにした。26.4.1はv1.2.1をPaper アルファ版 build 83とPurpur 試験版 build 2668で実機確認)
  - 使用説明書: [日本語](./headfirework-paper/docs/HeadFireworkPaper_使用説明書_JP.md) / [English](./headfirework-paper/docs/HeadFireworkPaper_User_Guide_EN.md)
  - クラフトレシピ集: [日本語](./headfirework-paper/docs/HeadFireworkPaper_クラフトレシピ集.md) / [English](./headfirework-paper/docs/HeadFireworkPaper_Crafting_Recipes_EN.md)
- [Prism Ore](./orehighlighter/)（旧 OreHighlighter / English: glowing-ore resource pack maker for Minecraft）([ダウンロード](https://github.com/SHUN-CHACHA/minecraft-tools/releases)) — 鉱石視認性向上ツール。リソースパックを自動生成するPyQt6製デスクトップアプリ(Windows用exe配布)。ブロックごとにレインボー/枠線/点滅などのエフェクトを個別設定でき、体力・満腹度HUDアイコンの編集も可能です。
  - バージョン: v2.5.2
  - 使用マニュアル: [こちら](./orehighlighter/使用マニュアル.html)
* [Everyone's Favorite Place (EFP)](https://github.com/SHUN-CHACHA/minecraft-tools/blob/main/efp)([ダウンロード](https://github.com/SHUN-CHACHA/minecraft-tools/releases)) — マルチサーバー参加者の拠点・設備座標を記録し、公開設定に応じて全員で共有できるPaperプラグイン。ディメンションごとに座標を管理し、座標マップ形式のGUIで一覧表示できます。
   * バージョン: v1.0.0(Minecraft 26.2対応)
   * 使用説明書: [日本語](https://github.com/SHUN-CHACHA/minecraft-tools/blob/main/efp/%E4%BD%BF%E7%94%A8%E8%AA%AC%E6%98%8E%E6%9B%B8.md)
- [MaLiLib IME](./malilibime/)([ダウンロード](https://github.com/SHUN-CHACHA/minecraft-tools/releases)) — Fabric MOD版。Litematica・MiniHUD・TweakerooなどMaLiLibを使うMODの入力欄で、日本語入力(IME)を使えるようにするアドオンMODです。Minecraft 26.1以降のバニラのIME対応がMaLiLibの独自画面では働かず、「日本語モードに切り替わらない」「変換中の文字が表示されない」状態になる問題を補います。MaLiLibへのビルド依存はなく、バニラの入力欄の動作は変えません(クライアント専用)。
  - バージョン: v1.2.0(Minecraft 26.4 / 26.4.1対応) / Minecraft 26.2・26.3向けは v1.1.1(1つのjarで両方に対応)
  - 前提MOD: Fabric Loader / MaLiLib(Litematica等のMaLiLib系MODと併用)
  - 動作確認: Windows。26.4.1はLitematica 0.30.1 / MaLiLib 0.31.1 / MiniHUD 0.42.1、26.4はLitematica 0.30.0 / MaLiLib 0.31.0 / MiniHUD 0.42.0、26.3はLitematica 0.29.0 / MaLiLib 0.30.1 / MiniHUD 0.41.1、26.2はLitematica 0.28.7 / MaLiLib 0.29.6 / MiniHUD 0.40.7
  - 使用説明書: [日本語](./malilibime/使用説明書.md)