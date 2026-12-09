# 5 步驟極速部署指南（零伺服器成本）

本專案完全透過 **GitHub Private Repo + GitHub Actions** 免費排程運行，不需要租用任何 VPS。

---

## 步驟 1：建立 Private GitHub Repo 並推送程式碼
1. 登入 GitHub，點右上角 **+** → **New repository**。
2. 輸入名稱（例如 `ultra-revenue-radar`），可見性務必選 **Private**，點 **Create repository**。
3. 在本機專案目錄執行：
   ```bash
   git init
   git add .
   git commit -m "init: ultra revenue radar"
   git branch -M main
   git remote add origin https://github.com/<你的帳號>/ultra-revenue-radar.git
   git push -u origin main
   ```

---

## 步驟 2：填入 GitHub Secrets
進入 Repo 頁面 → **Settings** → 左側 **Secrets and variables** → **Actions** → 點 **New repository secret**，依序新增以下機密：

| Secret 名稱 | 說明 |
| --- | --- |
| `DISCORD_REPORT_WEBHOOK` | `#每日收益早報` 頻道的 Discord Webhook URL |
| `DISCORD_BOUNTY_WEBHOOK` | `#usdc賞金雷達` 頻道的 Discord Webhook URL |
| `DISCORD_WEBHOOK_URL` | （選填）`#歐美藥廠買家雷達` 專用 Discord Webhook URL（未設則自動沿用現有 Webhook） |
| `SOLANA_WALLET_ADDRESS` | 要監控 USDC 餘額的 Solana 錢包公鑰（僅唯讀查詢） |
| `APIFY_API_TOKEN` | Apify Personal API Token，自動追蹤 2 號 FDA API Store 收益 |
| `GUMROAD_ACCESS_TOKEN` | （選填）Gumroad Access Token，追蹤 GMP 確效套組昨日與本月美金淨收益（未設顯示 `Pending Setup ($0.00)`） |
| `GEMINI_API_KEY` | （選填）Google AI Studio 免費 Gemini API Key，產生繁中賞金摘要與 7 年 API 工程師英文回帖草稿 |

> **如何取得 Discord Webhook**：頻道右側齒輪（編輯頻道）→ **整合** → **Webhook** → **新 Webhook** → 複製 Webhook 網址。

---

## 步驟 3：確認 GitHub Actions 寫入權限
由於賞金雷達會把已推播過的 ID 自動寫回 `data/seen_bounties.json`：
1. 進入 Repo 的 **Settings** → **Actions** → **General**。
2. 滑到最下方 **Workflow permissions**，確認勾選 **Read and write permissions** 並按 **Save**。

---

## 步驟 4：手動點「Run workflow」看到第一則 Discord 通知
1. 點擊 Repo 上方的 **Actions** 分頁。
2. 左側選擇 **Daily Revenue Report** → 右側點 **Run workflow** → 綠色 **Run workflow**。
   - 約 20 秒內，你的 `#每日收益早報` 頻道就會收到第一張帶有 Google AI Ultra 升級進度條的 Embed 戰報！
3. 同樣方式點擊左側 **USD Bounty Radar** → **Run workflow**，即可收到最新高價值美金賞金卡片，並自動去重寫入 `data/seen_bounties.json`。

---

## 步驟 5：日後手動記錄其他平台入帳（Apify / Whop）
每當 Apify、Whop 或其他管道有新美金入帳時，在本機執行 CLI 腳本並 push 即可：

```bash
python src/add_income.py --source apify --amount 15.5 --note "FDA API"
git add data/ledger.json
git commit -m "chore(ledger): record apify income"
git push
```

隔天台灣時間早上 08:00，早報就會自動把最新帳本與鏈上 USDC 加總並更新進度條！
