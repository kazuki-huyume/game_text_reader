# game_text_reader
OCRを使った、ゲーム画面のテキスト読み上げツールです。

## フォルダの説明
- **voicevox_tesseract**  
  VOICEVOXとTesseractを使ったテキスト読み上げのソースコードが格納されています。
- **ビルド済み**  
  環境構築なしで実行可能なビルド済みのzipファイルが格納されています。  
  ※ただし、VOICEVOXやTesseractなどの外部ツールは別途インストールが必要です。

## 基本的な使い方
1. **環境構築**
   - `voicevox_tesseract/setup.bat` をダブルクリックして実行します。
   - Python 3.10以上がインストールされている必要があります。
   - 仮想環境が作成され、必要なパッケージがインストールされます。

2. **設定確認**
   - `voicevox_tesseract/config.json` を編集して、以下の設定を確認・変更してください。
     - Tesseract-OCR のパス (`tesseract.tesseract_cmd`)
     - VOICEVOX の URL (`voicevox.base_url`)
     - ホットキー設定 (`hotkeys`)

3. **アプリケーションの起動**
   - `voicevox_tesseract/run.bat` をダブルクリックしてアプリケーションを起動します。
   - 起動時のウィンドウイメージ:  
     ![起動時のウィンドウ](./_sample/001.png)

4. **OCR範囲の設定**
   - アプリケーション内で「画面ドラッグで指定」ボタンを押して、OCRを行う範囲を指定します。
   - 範囲設定時の画面操作イメージ:  
     ![範囲設定時の画面操作](./_sample/003.png)

5. **範囲設定の保存**
   - 設定した範囲をプリセットとして保存する場合、名前を入力して保存します。
   - プリセット保存時のウィンドウイメージ:  
     ![プリセット保存時のウィンドウ](./_sample/005.png)

6. **テキストの読み上げ**
   - ホットキーまたはアプリケーション内のボタンを使用して、指定した範囲のテキストを読み上げます。
   - 1行目+2行目読み上げボタン実行時のイメージ:  
     ![1行目+2行目読み上げ](./_sample/004.png)

7. **縮小モードの利用**
   - ウィンドウを縮小モードに切り替えることで、コンパクトなUIで操作できます。
   - 縮小モードのウィンドウイメージ:  
     ![縮小モードのウィンドウ](./_sample/002.png)

## VOICEVOX版の注意事項
- VOICEVOXまたはVOICEVOX ENGINEを起動した状態で使用してください。
- `config.json` 内の `voicevox.base_url` を、起動しているVOICEVOX ENGINEのURLに合わせて設定してください。
  - 例: `http://127.0.0.1:50021`
- 話者ID (`voicevox.speaker_id`) を変更することで、異なる話者の音声を使用できます。
- 読み上げ速度 (`voicevox.speed_scale`) を調整することで、音声のスピードを変更できます。

## トラブルシューティング
- **Pythonが見つからない場合**  
  Python 3.10以上をインストールし、環境変数 `PATH` に追加してください。
- **Tesseract-OCRが動作しない場合**  
  `config.json` 内の `tesseract.tesseract_cmd` を正しいパスに設定してください。
- **VOICEVOXが接続できない場合**  
  VOICEVOX ENGINEが起動していることを確認し、`voicevox.base_url` を正しいURLに設定してください。

## ライセンス
このツールはMITライセンスの下で公開されています。