# 每週選股示範網站（靜態）

`index.html` 由 `python -m analysis.generate_picks` 生成，內容包括：
- 自適應 Kalman Filter 的最新每週排名（頭 5 名）
- 模型運作簡介
- 探索性回測參考
- 風險聲明（非投資建議）

## 本機預覽
直接開啟 `site/index.html`，或：
```bash
cd site && python3 -m http.server 8000
# http://localhost:8000
```

## 更新數據
每週最後一個交易日收市後（或你方便的時間）重新生成：
```bash
cd /home/jintaoxie02/Project_Nov/stock_us
.venv/bin/python -m analysis.generate_picks
```
然後重新部署 `site/` 資料夾。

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

## 如果想自動每週更新
- 最簡單：在自己電腦用 cron 每週跑 `generate_picks`，再手動重新部署。
- 全自動：將 repo 放上 GitHub，用 GitHub Actions 每週執行 generator 並部署到 Pages/Cloudflare（需要把數據與模型放入 repo 或 CI 可取得的儲存）。

## 重要提醒
- 呢個網站係**研究示範**，唔係投資建議，也不是持牌投資顧問服務。請保持私人/不公開，或先諮詢法律及合規意見；在香港公開發布選股內容可能涉及《證券及期貨條例》第 4 類受規管活動。
- 模型只用免費數據，未包含已退市股票，存在存活偏差；回測屬探索性，未經預先註冊驗證。
- 網站係靜態生成，顯示的係生成時嘅排名，唔係即時報價，亦不會自動交易。
