"""Gemini API の呼び出しとエラーメッセージの変換。"""

from collections.abc import Iterator

from google import genai
from google.genai import errors, types

# 表示名 -> モデルID（料金ページで無料枠ありと記載のモデルのみ）
MODELS = {
    "Gemini 3.8 Flash（標準）": "gemini-3.8-flash",
    "Gemini 3.5 Flash-Lite（高速）": "gemini-3.5-flash-lite",
}


def stream_text(
    api_key: str, model: str, system_prompt: str, prompt: str, temperature: float
) -> Iterator[str]:
    """Gemini の応答を、届いた断片から順に返すジェネレーター。"""
    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=system_prompt, temperature=temperature
    )
    stream = client.models.generate_content_stream(
        model=model, contents=prompt, config=config
    )
    for chunk in stream:
        # 文章を含まない断片では text が None になるので飛ばす。
        if chunk.text:
            yield chunk.text


def describe_error(error: Exception) -> str:
    """API のエラーを、次に何をすべきか分かる日本語にする。"""
    if isinstance(error, errors.APIError):
        # HTTPステータスコードごとの案内。原因調査のため、元の内容も後ろに付ける。
        hints = {
            400: "リクエストが受け付けられませんでした。APIキーが正しいか確認してください。",
            401: "APIキーが無効です。キーを確認してください。",
            402: "クレジット残高が不足しています。クレジットを追加するか、無料枠のプロジェクトのAPIキーを使ってください。",
            403: "このAPIキーでは利用できません。キーの権限を確認してください。",
            404: "選択したモデルが見つかりません。サイドバーで別のモデルを選んでください。",
            429: "利用上限に達しました。少し待つか、別のモデルを選んでください。",
        }
        hint = hints.get(error.code, "Gemini API でエラーが発生しました。少し待って再実行してください。")
        return f"{hint}（コード {error.code}: {error.message}）"
    return f"Gemini API に接続できませんでした。ネットワークを確認してください。（{error}）"
