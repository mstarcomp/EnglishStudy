#!/usr/bin/env python3
"""
SpeakFlow Studio 輕量本機伺服器（純 Python 3 標準函式庫，免安裝套件）
功能：
1. 提供靜態 HTML / CSS / JS 網頁服務（讓瀏覽器麥克風權限在 localhost 穩定運作）
2. 安全讀取本機 .env 中的 GEMINI_API_KEY，代理呼叫 Gemini API（不外洩金鑰給前端）
3. 同時支援前端「設定」頁面填入的自訂 Gemini API Key
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ALLOWED_MODELS = {
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
}


def load_dotenv(env_path: Path) -> None:
    """從 .env 讀取環境變數（若系統環境變數已存在則不覆蓋）。"""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv(BASE_DIR / ".env")


def build_prompt(payload: dict) -> str:
    category = payload.get("category", "business")
    context_label = "上班族商務英文" if category == "business" else "海外旅遊會話"
    subtopic = payload.get("subtopic", "情境對話")
    target_en = payload.get("targetEn", "")
    target_zh = payload.get("targetZh", "") or "無"
    spoken_text = payload.get("spokenText", "")
    local_score = payload.get("localScore", 0)

    return f"""你是一位親切且專業的台灣英文口說教練，專精於「{context_label}」。
學生剛完成一句英文聽力跟讀練習，以下是目標範本與語音辨識結果：
- 學習情境：{context_label}（{subtopic}）
- 目標英文原句：{target_en}
- 中文原意：{target_zh}
- 學生跟讀語音辨識文字：{spoken_text}
- 字詞初步比對準確度：{local_score}%

請以繁體中文（台灣習慣用語）輸出嚴格 JSON 格式（不要有多餘前言或 Markdown 標記），包含以下欄位：
{{
  "score": 0到100的整數綜合評分,
  "summary": "2句話以內的鼓勵與核心總評",
  "pronunciationNotes": ["最多3條具體診斷，指出漏讀、被誤辨識的字，以及台灣學習者常見的發音/連音/字尾子音原因"],
  "grammarAndTone": "針對句子文法重點、職場禮貌度或旅遊語氣的簡短說明（60字內）",
  "alternatives": [
    {{ "label": "情境標籤（如：更正式商務說法 / 更自然口語說法）", "en": "道地英文替代句", "zh": "繁體中文翻譯" }},
    {{ "label": "情境標籤", "en": "道地英文替代句", "zh": "繁體中文翻譯" }}
  ],
  "nextTryTip": "一句具體可執行的下次跟讀練習建議"
}}"""


def parse_json_loose(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned.strip())


def call_gemini(api_key: str, model: str, prompt: str) -> dict:
    safe_model = model if model in ALLOWED_MODELS else "gemini-2.5-flash"
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{urllib.parse.quote(safe_model)}:generateContent?key={urllib.parse.quote(api_key)}"
    )
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.4,
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        try:
            err_msg = json.loads(err_body).get("error", {}).get("message", err_body)
        except Exception:
            err_msg = err_body or str(e)
        raise RuntimeError(f"Gemini API 回傳錯誤 ({e.code}): {err_msg}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"無法連線至 Gemini API: {e.reason}")

    candidates = data.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    text = parts[0].get("text", "") if parts else ""
    if not text:
        raise RuntimeError("Gemini API 未回傳有效內容")

    return parse_json_loose(text)


class SpeakFlowHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _is_hidden_path(self, raw_path: str) -> bool:
        clean_path = urllib.parse.urlparse(raw_path).path
        parts = [p for p in clean_path.split("/") if p]
        return any(p.startswith(".") for p in parts)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/config":
            has_key = bool(os.environ.get("GEMINI_API_KEY", "").strip())
            self._send_json(
                200,
                {
                    "hasServerKey": has_key,
                    "defaultModel": "gemini-2.5-flash",
                },
            )
            return

        if self._is_hidden_path(self.path):
            self.send_error(403, "Forbidden")
            return

        super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/feedback":
            self._send_json(404, {"error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(min(length, 65536)).decode("utf-8")
            payload = json.loads(raw_body)
        except Exception:
            self._send_json(400, {"error": "無效的 JSON 請求格式"})
            return

        custom_key = (self.headers.get("X-Gemini-Api-Key") or "").strip()
        server_key = os.environ.get("GEMINI_API_KEY", "").strip()
        api_key = custom_key or server_key

        if not api_key:
            self._send_json(
                400,
                {"error": "尚未設定 GEMINI_API_KEY，請在 .env 或網頁右上角「設定」填入 API Key。"},
            )
            return

        spoken_text = (payload.get("spokenText") or "").strip()
        target_en = (payload.get("targetEn") or "").strip()
        if not spoken_text or not target_en:
            self._send_json(400, {"error": "缺少目標句子或跟讀辨識內容"})
            return

        try:
            prompt = build_prompt(payload)
            feedback = call_gemini(api_key, payload.get("model", "gemini-2.5-flash"), prompt)
            self._send_json(200, {"feedback": feedback})
        except Exception as exc:
            self._send_json(502, {"error": str(exc)})


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), SpeakFlowHandler)
    has_key = "已載入 .env 金鑰" if os.environ.get("GEMINI_API_KEY") else "未偵測到 .env（可在網頁設定中輸入 Key）"
    print(f"SpeakFlow Studio 已啟動：http://localhost:{port}")
    print(f"Gemini API 狀態：{has_key}")
    print("按 Ctrl+C 即可停止伺服器。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
