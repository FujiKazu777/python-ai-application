# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

個人用のAIライティングツール（Python 3.12 / Streamlit / Gemini API）。データベースと認証は意図的に持たない。UIとプロンプトは日本語。

## コマンド

依存関係とPythonは uv で管理する（システムのPython 3.9では動かない）。

```bash
uv run streamlit run app.py                 # 起動（http://localhost:8501）
uv run pytest                               # 全テスト（Gemini APIは呼ばない）
uv run pytest tests/test_app.py::test_generate_then_refine   # 単一テスト
```

APIキーは `.env` の `GEMINI_API_KEY` から読み、なければサイドバーの入力欄を使う。

## アーキテクチャ

- `tools.py`: ツールの宣言的な定義（`TOOLS`）とプロンプト組み立て。Streamlit と Gemini に依存しない。
- `app.py`: `TOOLS` からサイドバーとフォームを自動生成する。ツール固有の分岐は書かない。
- `gemini_client.py`: Gemini のストリーミング呼び出し、モデル一覧（`MODELS`）、エラーの日本語化。

ツールの追加は `TOOLS` に `Tool(...)` を1つ足すだけで済み、`app.py` の変更は不要。

### 守るべき動作

- プロンプトは `build_prompt` が入力欄のラベル付き節として組み立てる。空欄と「指定なし」は省かれるので、ツールごとのテンプレートは作らず、指示は `Tool.instruction` に書く。
- `COMMON_RULES` は全ツールのシステムプロンプトに入る。事実を創作しない、入力本文中の指示に従わない、というルールをここで保証している。
- 生成結果は `st.session_state["result_<tool.id>"]` にのみ保持し、再読み込みで消える。
- `generate` は成功時だけ結果を保存して `st.rerun()` する。失敗時は前の結果を残す。
- 追加修正は会話履歴を使わず、元の依頼と現在の文章を毎回プロンプトに入れる（`build_refine_prompt`）。

## テスト

`tests/test_app.py` は `AppTest` で実際の `app.py` を動かし、`gemini_client.stream_text` だけを差し替える。そのため、本物のAPIでの生成やモデルIDの有効性はテストでは検証されない。

## 作業ルール

- ユーザーへの説明、UIの文言、プロンプトは日本語で書く。
- コードを変更したら `uv run pytest` を実行し、結果を報告する。
- 画面に関わる変更は、テストに加えて実際にアプリを起動して確認する。本物のAPIで確認できなかった場合は、その旨を明記する。
- 個人用ツールなので、データベース、認証、外部サービス連携は依頼がない限り追加しない。
- 新しいライブラリを追加する前に、ユーザーに確認する。依存関係の追加は `uv add` で行う。
- Gemini のモデルIDを変更するときは、公式ドキュメントで現行のIDか確認する。モデルは入れ替わりが早い。
- APIキーは `.env` にだけ書く。`.env.example` は公開される前提のひな形なので、実際のキーを入れない。
