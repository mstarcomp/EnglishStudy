#!/usr/bin/env python3
"""
SpeakFlow Studio 題庫自動更新腳本（純 Python 3 標準函式庫，免安裝套件）
用途：
- 由 GitHub Actions 每週定時執行（或本機手動執行）
- 呼叫 Gemini API 生成不重複的「商務英文」與「旅遊會話」單字卡與跟讀句
- 更新 data.json 並同步重新產生供前端直接載入的 data.js
"""

import argparse
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_JSON_PATH = ROOT_DIR / "data.json"
DATA_JS_PATH = ROOT_DIR / "data.js"

FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]

WEEKLY_THEMES = [
    ("商務簡報與數據表達", "機場登機與轉機應變"),
    ("英文視訊會議與遠距協作", "飯店入住與客房服務溝通"),
    ("商務 Email 與書信往來", "海外餐廳點餐與飲食過敏"),
    ("專案時程協調與委婉拒絕", "自由行交通購票與問路"),
    ("英文面試與職場自我介紹", "海外購物退稅與尺寸詢問"),
    ("客戶溝通與商務寒暄 (Small Talk)", "旅遊突發狀況與緊急求助"),
    ("跨部門合作與問題排查", "景點導覽與當地文化體驗"),
    ("績效回饋與職場向上管理", "咖啡廳點餐與夜市街頭交流"),
]


def load_dotenv(env_path: Path) -> None:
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


def write_data_js(data: dict) -> None:
    header = (
        "// 此檔案由 scripts/update_content.py 依據 data.json 自動產生，請勿手動修改格式\n"
        "// 內建題庫：上班族商務英文 + 旅遊會話\n\n"
    )
    js_content = header + "window.ENGLISH_STUDY_DATA = " + json.dumps(
        data, ensure_ascii=False, indent=2
    ) + ";\n"
    DATA_JS_PATH.write_text(js_content, encoding="utf-8")


def parse_json_loose(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned.strip())


def call_gemini(api_key: str, prompt: str, preferred_model: str = "gemini-2.5-flash") -> dict:
    models_to_try = [preferred_model] + [m for m in FALLBACK_MODELS if m != preferred_model]
    last_err = None

    for model in models_to_try:
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
        )
        body = json.dumps(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.7,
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
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read().decode("utf-8")
                payload = json.loads(raw)
            candidates = payload.get("candidates") or []
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            text = parts[0].get("text", "") if parts else ""
            if not text:
                raise RuntimeError(f"模型 {model} 未回傳有效內容")
            print(f"[INFO] 成功透過 {model} 生成本週新題庫")
            return parse_json_loose(text)
        except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError, json.JSONDecodeError) as exc:
            last_err = exc
            print(f"[WARN] 模型 {model} 失敗：{exc}", file=sys.stderr)

    raise RuntimeError(f"所有 Gemini 模型皆呼叫失敗：{last_err}")


def build_generation_prompt(
    existing_words: list,
    existing_sentences: list,
    biz_theme: str,
    travel_theme: str,
    vocab_per_cat: int,
    shadow_per_cat: int,
    custom_topic: str = "",
) -> str:
    topic_instruction = (
        f"本次特別指定主題：「{custom_topic}」。請將商務與旅遊題目盡量貼合此主題，同時保持實用自然。"
        if custom_topic
        else f"本週商務英文主題：「{biz_theme}」；本週旅遊會話主題：「{travel_theme}」。"
    )

    recent_words_str = ", ".join(existing_words[:120])
    recent_sentences_str = " | ".join(existing_sentences[:40])

    return f"""你是一位專業的台灣成人英文課程設計師，正在為網頁版英文學習軟體「SpeakFlow Studio」編寫每週更新的實戰題庫。
目標對象：台灣上班族（商用英文）與自助旅行者（旅遊會話）。
{topic_instruction}

請生成：
1. {vocab_per_cat} 個「商務英文」(category: "business") 實用單字或高頻片語，以及 {vocab_per_cat} 個「旅遊會話」(category: "travel") 實用單字或片語。
2. {shadow_per_cat} 句「商務英文」(category: "business") 聽力跟讀實戰句，以及 {shadow_per_cat} 句「旅遊會話」(category: "travel") 聽力跟讀實戰句（每句約 10～18 個英文單字，語氣自然道地）。

【絕對不可與以下現有單字重複】：
{recent_words_str}

【不可與以下現有跟讀句雷同】：
{recent_sentences_str}

請嚴格輸出 JSON 格式（所有中文說明皆使用台灣繁體中文，不要有多餘前言）：
{{
  "themeTitle": "簡短精煉的本週主題標題（15字內）",
  "vocab": [
    {{
      "category": "business 或 travel",
      "subtopic": "簡短情境分類（4～6字，如：商務簡報、機場轉機）",
      "word": "英文單字或片語",
      "phonetic": "IPA 音標（如 /ˈʃedʒ.uːl/）",
      "partOfSpeech": "詞性縮寫（如 n. / v. / phr. v. / adj. / idiom）",
      "meaning": "清楚精準的繁體中文釋義",
      "example": "自然道地的英文實戰例句",
      "exampleZh": "例句的繁體中文翻譯",
      "usageTip": "一句給台灣上班族或旅客的超實用補充提醒"
    }}
  ],
  "shadowing": [
    {{
      "category": "business 或 travel",
      "subtopic": "簡短情境分類（4～6字）",
      "difficulty": "基礎 或 進階",
      "en": "道地英文跟讀句子",
      "zh": "繁體中文翻譯",
      "keyFocus": "一句具體的連音、重音或語氣跟讀重點提示",
      "keywords": ["句中2到3個值得標記的關鍵單字或片語"]
    }}
  ]
}}"""


def normalize_key(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", text.lower())).strip()


def merge_new_content(data: dict, generated: dict, today_str: str) -> tuple:
    existing_vocab_keys = {normalize_key(v.get("word", "")) for v in data.get("vocab", [])}
    existing_shadow_keys = {normalize_key(s.get("en", "")) for s in data.get("shadowing", [])}

    stamp = today_str.replace("-", "")
    added_vocab = []
    added_shadow = []

    for idx, item in enumerate(generated.get("vocab", []), start=1):
        cat = item.get("category")
        word = (item.get("word") or "").strip()
        meaning = (item.get("meaning") or "").strip()
        example = (item.get("example") or "").strip()
        if cat not in ("business", "travel") or not word or not meaning or not example:
            continue
        key = normalize_key(word)
        if not key or key in existing_vocab_keys:
            continue
        existing_vocab_keys.add(key)

        prefix = "biz" if cat == "business" else "trv"
        added_vocab.append(
            {
                "id": f"{prefix}-v-{stamp}-{idx}",
                "category": cat,
                "subtopic": (item.get("subtopic") or "本週精選").strip(),
                "word": word,
                "phonetic": (item.get("phonetic") or "").strip(),
                "partOfSpeech": (item.get("partOfSpeech") or "phr.").strip(),
                "meaning": meaning,
                "example": example,
                "exampleZh": (item.get("exampleZh") or "").strip(),
                "usageTip": (item.get("usageTip") or "").strip(),
                "addedAt": today_str,
            }
        )

    for idx, item in enumerate(generated.get("shadowing", []), start=1):
        cat = item.get("category")
        en = (item.get("en") or "").strip()
        zh = (item.get("zh") or "").strip()
        if cat not in ("business", "travel") or not en:
            continue
        key = normalize_key(en)
        if not key or key in existing_shadow_keys:
            continue
        existing_shadow_keys.add(key)

        prefix = "biz" if cat == "business" else "trv"
        keywords = item.get("keywords")
        if not isinstance(keywords, list):
            keywords = []
        keywords = [str(k).strip() for k in keywords if str(k).strip()][:4]

        added_shadow.append(
            {
                "id": f"{prefix}-s-{stamp}-{idx}",
                "category": cat,
                "subtopic": (item.get("subtopic") or "本週精選").strip(),
                "difficulty": item.get("difficulty") if item.get("difficulty") in ("基礎", "進階") else "基礎",
                "en": en,
                "zh": zh,
                "keyFocus": (item.get("keyFocus") or "注意語調起伏與自然連音。").strip(),
                "keywords": keywords,
                "addedAt": today_str,
            }
        )

    # 將本週新增的題目放在最前面，回訪學習者打開就能立刻看到 NEW 單字
    data["vocab"] = added_vocab + data.get("vocab", [])
    data["shadowing"] = added_shadow + data.get("shadowing", [])

    if added_vocab or added_shadow:
        theme_title = (generated.get("themeTitle") or "每週精選更新").strip()
        data["meta"] = {
            "lastUpdated": today_str,
            "lastTheme": theme_title,
        }

    return added_vocab, added_shadow


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")

    parser = argparse.ArgumentParser(description="SpeakFlow Studio 題庫自動更新工具")
    parser.add_argument("--sync-js", action="store_true", help="僅從 data.json 重新產生 data.js，不呼叫 AI")
    parser.add_argument("--dry-run", action="store_true", help="測試呼叫 AI 並印出結果，不寫入檔案")
    parser.add_argument("--topic", default="", help="自訂本次生成的主題（選填）")
    parser.add_argument("--vocab-per-cat", type=int, default=4, help="每個分類新增幾張單字卡（預設 4）")
    parser.add_argument("--shadow-per-cat", type=int, default=2, help="每個分類新增幾組跟讀句（預設 2）")
    parser.add_argument("--model", default="gemini-2.5-flash", help="優先使用的 Gemini 模型")
    args = parser.parse_args()

    if not DATA_JSON_PATH.is_file():
        print(f"[ERROR] 找不到 {DATA_JSON_PATH}", file=sys.stderr)
        return 1

    data = json.loads(DATA_JSON_PATH.read_text(encoding="utf-8"))

    if args.sync_js:
        write_data_js(data)
        print(f"[OK] 已從 data.json 同步產生 data.js（單字 {len(data['vocab'])} 張、跟讀 {len(data['shadowing'])} 句）")
        return 0

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[ERROR] 缺少環境變數 GEMINI_API_KEY！請在 GitHub Secrets 或本機 .env 設定。", file=sys.stderr)
        return 1

    today = datetime.date.today()
    today_str = today.isoformat()
    week_num = today.isocalendar()[1]
    biz_theme, travel_theme = WEEKLY_THEMES[week_num % len(WEEKLY_THEMES)]

    existing_words = [v.get("word", "") for v in data.get("vocab", [])]
    existing_sentences = [s.get("en", "") for s in data.get("shadowing", [])]

    prompt = build_generation_prompt(
        existing_words=existing_words,
        existing_sentences=existing_sentences,
        biz_theme=biz_theme,
        travel_theme=travel_theme,
        vocab_per_cat=max(1, min(args.vocab_per_cat, 8)),
        shadow_per_cat=max(1, min(args.shadow_per_cat, 5)),
        custom_topic=args.topic.strip(),
    )

    generated = call_gemini(api_key, prompt, preferred_model=args.model)
    added_vocab, added_shadow = merge_new_content(data, generated, today_str)

    print(f"[OK] 本次生成：新增 {len(added_vocab)} 張單字卡、{len(added_shadow)} 組跟讀句")
    for v in added_vocab:
        print(f"  + [{v['category']}] {v['word']} — {v['meaning']}")
    for s in added_shadow:
        print(f"  + [{s['category']}] {s['en']}")

    if not added_vocab and not added_shadow:
        print("[WARN] 本次沒有新增任何不重複題目，略過寫入。")
        return 0

    if args.dry_run:
        print("[DRY-RUN] 測試模式，未寫入檔案。")
        return 0

    DATA_JSON_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_data_js(data)
    print(f"[DONE] 已更新 data.json 與 data.js（總計單字 {len(data['vocab'])} 張、跟讀 {len(data['shadowing'])} 句）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
