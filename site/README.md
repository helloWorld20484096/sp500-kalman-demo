# 每週選股示範網站（靜態）

`index.html` 由 `python -m analysis.generate_union_picks` 生成，內容包括：
- 自適應 Kalman Filter 的每週鎖定持倉（頭 5 名）
- 模型運作簡介
- 探索性回測參考
- 風險聲明（非投資建議）

`picks.json` 同時提供：
- `picks`：每週鎖定的交易組合（供 `execution/` 的 Futu 模擬交易橋接讀取；網站不顯示）
- `latest_ranking`：每日更新的最新排名（只在 JSON 提供；網站表格顯示每週鎖定持倉）
- `cash`：本週是否全倉現金。若該週所有股票預測回報 μ ≤ 0，模型不持貨，`picks` 為空，該週回報為 0%
- `latest_cash`：最新一日排名是否全部股票預測回報 ≤ 0（JSON 研究欄位；不影響每週交易訊號）

**現金規則**：模型每週按 μ/σ² 排序後，先檢查橫截面是否存在 μ > 0 的股票。
若一隻都沒有，該週全倉現金（0% 回報）；下週再按新訊號決定是否重新入場。
回測已把現金週的 0% 回報及進出場交易成本計入。
`kalman_union_perf.json` 的數字來自 `analysis/ndx_union_kalman_study.py`
的 `k=1_cash` full-period 結果（第 1 名全倉 + 現金規則）。

## 本機預覽
直接開啟 `site/index.html`，或：
```bash
cd site && python3 -m http.server 8000
# http://localhost:8000
```

## 更新數據

正式網站由 GitHub Actions 每日更新，無需手動部署：
`.github/workflows/weekly-refresh.yml` 會在美股每日收市後（23:00 UTC）
重建數據、特徵與排名，部署到 GitHub Pages，並在有新收市數據時把
`site/index.html` / `site/picks.json` 快照 commit 回 `master`。

頁面表格與「本週模型持倉」使用同一個每週鎖定組合（`picks.json` 的 `picks`），
於最後一個完整交易週收市後鎖定。每日更新只刷新資料、價格及狀態；
`latest_ranking` 的每日排名只在 JSON 提供，供研究參考。

如要在本機手動重新生成（使用本機 `data/` 的最新快照）：
```bash
cd /home/jintaoxie02/Project_Nov/stock_us
.venv/bin/python -m analysis.generate_union_picks
```
然後重新部署 `site/` 資料夾（或 commit 後等待下一次 CI）。

## 免費部署選項（靜態網站，無需後端）

### 1. Netlify Drop（最簡單，無需 CLI）
1. 到 https://app.netlify.com/drop
2. 將整個 `site/` 資料夾拖入網頁
3. 即時獲得 `https://<random>.netlify.app` 網址；可自行改 subdomain
4. 更新：重新拖放資料夾，或連接 Git repo 自動部署

### 2. Cloudflare Pages（香港訪問快）
1. 登入 https://dash.cloudflare.com → Workers & Pages → Create → Pages
2. 選「Upload assets」，上傳 `site/` 內的檔案（`index.html` 等）
3. 獲得 `https://<project>.pages.dev`
4. 更新：再上傳一次，或用 Git 整合自動 build

### 3. Vercel
```bash
npm i -g vercel
cd site
vercel --prod
```
首次需要登入；之後每次 `vercel --prod` 更新。免費 Hobby plan 已足夠。

### 4. GitHub Pages
```bash
# 在 GitHub 建立 repo，將 site/ 內容推到 gh-pages 分支
git subtree push --prefix site origin gh-pages
```
然後在 repo Settings → Pages 選擇 `gh-pages` 分支。

## 自動更新
- 現時正式網站：GitHub Actions（見上），每日自動重建並部署；資料每日更新，交易組合每週鎖定。
- 如要改排程或加部署目標，編輯 `.github/workflows/weekly-refresh.yml`。
- 其他平台（Netlify / Cloudflare Pages / Vercel）仍可手動上傳 `site/`，
  但它們不會自動跟隨本 repo 的每日更新。

## 重要提醒
- 呢個網站係**研究示範**，唔係投資建議，也不是持牌投資顧問服務。請保持私人/不公開，或先諮詢法律及合規意見；在香港公開發布選股內容可能涉及《證券及期貨條例》第 4 類受規管活動。
- 模型只用免費數據，未包含已退市股票，存在存活偏差；回測屬探索性，未經預先註冊驗證。
- 網站係靜態生成，顯示的係生成時嘅每週持倉，唔係即時報價，亦不會自動交易。
