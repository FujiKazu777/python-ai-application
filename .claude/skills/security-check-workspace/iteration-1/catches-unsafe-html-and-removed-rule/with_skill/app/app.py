"""AIライティングツール（Streamlit）。"""

import os

import streamlit as st
from dotenv import load_dotenv

import gemini_client
from tools import TOOLS, Tool, build_prompt, build_refine_prompt, missing_required

# .env の内容を環境変数に読み込む。すでに同名の環境変数があれば、そちらを優先する。
load_dotenv()
# set_page_config は、他の画面要素より先に呼ぶ必要がある。
st.set_page_config(page_title="AIライティングツール", page_icon="✍️", layout="wide")


def render_sidebar() -> tuple[Tool, str, str]:
    """サイドバーを描画し、選択中のツール、モデルID、APIキーを返す。"""
    with st.sidebar:
        st.title("✍️ AIライティング")
        # 選択肢には Tool オブジェクトを渡し、表示名だけ format_func で作る。
        tool = st.radio(
            "ツール",
            TOOLS,
            format_func=lambda t: f"{t.icon} {t.name}",
            label_visibility="collapsed",
        )
        st.divider()
        model_label = st.selectbox("モデル", list(gemini_client.MODELS))
        # .env にキーがあれば入力欄は出さず、なければ画面から入力してもらう。
        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            api_key = st.text_input(
                "Gemini APIキー",
                type="password",
                help="`.env` に GEMINI_API_KEY を書くと入力を省略できます。",
            )
    return tool, gemini_client.MODELS[model_label], api_key


def render_field(tool: Tool, field) -> str:
    """Field の定義に合った入力部品を描画し、入力値を返す。"""
    label = f"{field.label} *" if field.required else field.label
    # ツール間で入力内容が混ざらないよう、ツールIDを含むキーにする。
    key = f"{tool.id}_{field.key}"
    if field.kind == "area":
        return st.text_area(label, key=key, height=200, placeholder=field.placeholder)
    if field.kind == "select":
        return st.selectbox(label, field.options, key=key)
    return st.text_input(label, key=key, placeholder=field.placeholder)


def generate(tool: Tool, model: str, api_key: str, prompt: str, request: str) -> None:
    """ストリーミング表示し、成功したら結果を保存して再描画する。失敗時は前の結果を残す。

    prompt は今回APIへ送る文章で、request は修正時にも引き継ぐ最初の依頼内容。
    """
    if not api_key:
        st.error("サイドバーに Gemini APIキーを入力してください。")
        return
    try:
        # write_stream は受信した文章を順に表示し、全文をまとめて返す。
        text = st.write_stream(
            gemini_client.stream_text(
                api_key, model, tool.system_prompt, prompt, tool.temperature
            )
        )
    except Exception as error:  # ネットワーク系を含め、画面にメッセージとして出す
        st.error(gemini_client.describe_error(error))
        return
    if not text:
        st.error("応答が空でした。内容を変えて再実行してください。")
        return
    # 再描画で変数は消えるため、結果はツールごとに session_state へ保存する。
    st.session_state[f"result_{tool.id}"] = {"text": text, "request": request}
    # 再実行すると、ストリーミング表示が render_result の表示に置き換わる。
    st.rerun()


def render_result(tool: Tool, model: str, api_key: str) -> None:
    """保存済みの生成結果と、コピー、保存、修正の操作を表示する。"""
    result = st.session_state.get(f"result_{tool.id}")
    if not result:
        return

    st.divider()
    st.subheader("生成結果")
    # 見出しの色付けなど、AIが出したHTMLもそのまま表示する
    st.markdown(result["text"], unsafe_allow_html=True)
    st.caption(f"{len(result['text']):,} 文字")

    # st.code にはコピーボタンが付くので、コピー用の表示に使う。
    with st.expander("コピー用テキスト"):
        st.code(result["text"], language=None, wrap_lines=True)
    st.download_button(
        "Markdownで保存",
        result["text"],
        file_name=f"{tool.id}.md",
        mime="text/markdown",
    )

    # 送信後に入力欄を空にして、同じ指示の二重送信を防ぐ。
    with st.form(f"refine_{tool.id}", clear_on_submit=True):
        instruction = st.text_input(
            "追加の修正指示", placeholder="例: もっと短く / 導入に具体例を入れて"
        )
        refine = st.form_submit_button("この結果を修正")
    if refine and instruction.strip():
        prompt = build_refine_prompt(result["request"], result["text"], instruction.strip())
        generate(tool, model, api_key, prompt, result["request"])


def main() -> None:
    """1回分の画面全体を描画する。Streamlit は操作のたびにこのスクリプトを再実行する。"""
    tool, model, api_key = render_sidebar()
    st.header(f"{tool.icon} {tool.name}")
    st.write(tool.description)

    # フォームにすると、入力のたびではなくボタンを押したときだけ再実行される。
    with st.form(f"form_{tool.id}"):
        values = {field.key: render_field(tool, field) for field in tool.fields}
        submitted = st.form_submit_button("生成する", type="primary")

    if submitted:
        missing = missing_required(tool, values)
        if missing:
            st.error(f"次の項目を入力してください: {'、'.join(missing)}")
        else:
            prompt = build_prompt(tool, values)
            # 新規生成では、送信する文章そのものが「元の依頼」になる。
            generate(tool, model, api_key, prompt, prompt)

    render_result(tool, model, api_key)


main()
