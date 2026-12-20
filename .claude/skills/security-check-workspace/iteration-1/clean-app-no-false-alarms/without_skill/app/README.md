# AIライティングツール

Python、Streamlit、Gemini API で作った個人用のライティングツールです。データベースと認証はありません。結果はブラウザのセッション中だけ保持されます。

## ツール

ブログ記事 / メール返信 / 要約 / 校正 / リライト / 翻訳 / SNS投稿 / タイトル案 / 議事録整形

生成結果には、追加指示での修正、コピー、Markdown保存ができます。

## 起動

1. [Google AI Studio](https://aistudio.google.com/apikey) で APIキーを取得します。
2. `cp .env.example .env` を実行し、`.env` にキーを書きます（サイドバーでの入力でも動きます）。
3. `uv run streamlit run app.py` を実行します。

## ツールの追加

`tools.py` の `TOOLS` に `Tool(...)` を1つ足すと、入力フォームごと画面に追加されます。

## テスト

`uv run pytest`（Gemini API は呼びません）
