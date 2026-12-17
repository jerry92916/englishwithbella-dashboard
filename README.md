# 看美劇學英文影片數據儀表板

分析 YouTube 頻道「看美劇學英文 with Bella」(@englishwithbella) 公開長影片的 Streamlit 互動儀表板。

- PWA 固定連結（GitHub Pages，可安裝、離線開啟）：https://jerry92916.github.io/englishwithbella-dashboard/
- 線上儀表板（Muse 網頁版）：https://is.gd/1xlA1T
- 資料：103 支公開長影片（不含 Shorts、直播與會員限定），欄位為
  `video_id, title, publish_date, duration_sec, views, likes, comments, url`。
  `data.csv` 為 2026-12-16 擷取的快照；抓不到的欄位留空、不推測。

## 功能

- KPI 卡：影片數、總觀看、觀看中位數、平均按讚率、平均時長、總留言
- 篩選：年份、標題關鍵字、最低觀看、時長範圍、排行榜筆數、依作品系列去重
- EDA 總覽：遺漏值、敘述統計、觀看分佈（log）、各年份分佈、相關係數熱力圖、IQR 爆款離群
- 時間趨勢：每月發布量與觀看中位數、年度總觀看與每日觀看中位數
- 排行榜（去重）：觀看／每日觀看／按讚／留言／按讚率／每千觀看留言，可切換
- 互動散佈：自選 X／Y 軸、點大小與 log 尺度
- DEA 效率：CCR 投入導向（投入＝時長＋上架天數，產出＝觀看＋按讚＋留言）
- 資料表：可下載篩選後 CSV；側邊欄也可上傳同格式 CSV 即時重算

## PWA 版本

`index.html` + `manifest.webmanifest` + `sw.js` + `icons/icon.svg` +
`assets/chart.umd.min.js` 組成可安裝的 PWA，透過 GitHub Pages 發布，
固定連結如上。版本由 `sw.js` 的 `VERSION` 管理（目前 v1.0.0）：
每次發布新版遞增版本號，舊快取自動清除，使用者重新開啟即更新。
PWA 內嵌數據為 2026-12-10 快照（DEA 以全 103 支預先求解）；
`data.csv` 為較新的 2026-12-16 快照，供 Streamlit 版使用。

## 本機執行

```bash
pip install -r requirements.txt
streamlit run app.py
```

## 方法與限制

- 衍生欄位：`age_days`（以基準日計算）、`views_per_day`、`like_rate_pct`、
  `comments_per_1k`、`duration_min`。
- 作品系列以標題《》與已知系列關鍵字判定，去重時保留同系列觀看最高的一支。
- DEA 的時長與上架天數只是成本／曝光的粗略代理，結果適合相對比較與找標竿，
  不宜當絕對績效。
