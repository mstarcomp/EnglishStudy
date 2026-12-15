# SpeakFlow Studio｜商務 × 旅遊英文實戰教室

以純 **HTML + CSS + JavaScript** 打造的網頁版英文學習工具，專為**上班族商務英文**與**旅遊會話**設計，支援 **SRS 單字記憶卡**、**聽力跟讀（Shadowing）**與 **Gemini AI 口說深度點評**。

## ✨ 核心功能

- **💼 商務英文 × ✈️ 旅遊會話雙主題題庫**
  - 內建 24 張高頻實戰單字卡（含音標、例句、職場/旅遊使用提醒）與 16 組情境跟讀句，並支援自訂新增字卡與跟讀句。
- **🗂️ 單字記憶卡（SRS 間隔重複）**
  - 3D 翻卡動畫、標準 / 慢速 0.75x 語音朗讀、SM-2 記憶排程（再練一次 / 有點模糊 / 記住了 / 超熟練）、鍵盤快捷鍵操作。
- **🎙️ 聽力跟讀（Shadowing）＋ Gemini AI 回饋**
  - 支援 0.7x～1.15x 語速調整、單句循環播放、盲聽遮字模式、瀏覽器語音辨識錄音與即時字詞比對。
  - 串接 **Gemini API** 提供漏字與發音診斷、文法語氣分析，以及更道地的職場/旅遊替代說法（附發音朗讀）。
- **💾 免登入本機保存**
  - 所有學習進度、每日連續天數（Streak）與自訂題庫皆存在瀏覽器 `localStorage`，並支援 JSON 備份與還原。

---

## 🚀 快速開始（本機執行）

不需要安裝 Node.js 或任何套件，直接使用 macOS 內建 Python 3 即可啟動：

```bash
# 1. （選用）設定 .env 放入 Gemini API Key，也可跳過改在網頁右上角「設定」填入
cp .env.example .env

# 2. 啟動本機網頁伺服器
python3 server.py
```

打開瀏覽器前往 `http://localhost:8000` 即可開始使用！

---

## 🌐 部署到 GitHub Pages（免費公開網頁）

本專案前端為純靜態 HTML/CSS/JS，推送到 GitHub 後可直接開啟 GitHub Pages：

1. 前往 GitHub 專案頁面的 **Settings → Pages**。
2. 在 **Build and deployment** 中，將 Branch 選為 `main`、資料夾選為 `/ (root)` 並按 **Save**。
3. 等待約 1 分鐘後，即可透過 `https://<你的帳號>.github.io/EnglishStudy/` 開啟網頁。
4. 在 GitHub Pages 上使用 AI 回饋時，請點選網頁右上角**「設定」**填入自己的 Gemini API Key（僅安全存於使用者自己的瀏覽器，不會暴露在 GitHub 程式碼中）。

---

## 🤖 啟用每週自動更新題庫（GitHub Actions）

本專案已內建 `.github/workflows/update-content.yml` 與 `scripts/update_content.py`，會在**每週一台灣時間早上 8:00** 自動呼叫 Gemini API 新增商務與旅遊單字卡與跟讀句，並自動提交回 `main` 分支（GitHub Pages 會隨之自動更新）。

只需設定 1 個 Secret 即可啟用：
1. 打開你的 GitHub 專案頁面 → **Settings** → 左欄 **Secrets and variables** → **Actions**。
2. 點擊 **New repository secret**：
   - **Name**：`GEMINI_API_KEY`
   - **Secret**：貼上你在 [Google AI Studio](https://aistudio.google.com/apikey) 申請的免費 API Key
3. 點擊 **Add secret** 完成！

**想立刻測試看看？**
前往專案上方的 **Actions** 分頁 → 點左側 **Weekly English Content Update** → 點右側 **Run workflow** 按鈕，就能馬上觸發一次題庫更新（還可以自由填寫想生成的主題，例如「科技業英文面試」或「東京自由行」）。
