import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from scipy.optimize import linprog

st.set_page_config(page_title="看美劇學英文｜影片數據分析", page_icon="📺", layout="wide")

DATA_PATH = Path(__file__).parent / "data.csv"
KNOWN_FRANCHISES = [
    "破產姐妹", "破產姊妹", "Friends", "老友記", "六人行", "獅子王", "Lion King",
    "少年謝爾頓", "Young Sheldon", "Sheldon", "摩登家庭", "Modern Family",
    "穿Prada的惡魔", "Prada", "花木蘭", "麻雀變公主", "Tangled", "加菲貓",
    "功夫熊貓", "Kung Fu Panda", "Emily in Paris", "史密斯夫婦", "壞蛋聯盟",
    "高年級實習生", "Intern", "阿拉丁", "Mamma Mia", "Prison Break", "越狱",
    "The Big Bang Theory", "宅男行不行", "17 Again", "Fresh off the boat",
]

def franchise(title: str) -> str:
    m = re.search(r"《([^》]{1,30})》", str(title))
    if m:
        name = re.sub(r"\s*(Part\.?\s*\d+|No\.?\s*\d+).*$", "", m.group(1), flags=re.I).strip()
        return name or "未分類"
    low = str(title).lower()
    for k in KNOWN_FRANCHISES:
        if k.lower() in low:
            return {"破產姊妹": "破產姐妹", "老友記": "Friends", "六人行": "Friends",
                    "Lion King": "獅子王", "Young Sheldon": "少年謝爾頓", "Sheldon": "少年謝爾頓",
                    "Modern Family": "摩登家庭", "Prada": "穿Prada的惡魔",
                    "Kung Fu Panda": "功夫熊貓", "Intern": "高年級實習生",
                    "越狱": "Prison Break", "宅男行不行": "The Big Bang Theory"}.get(k, k)
    return "其他／單集"

@st.cache_data
def load_default() -> pd.DataFrame:
    return pd.read_csv(DATA_PATH)

def prepare(df: pd.DataFrame, ref_date: date) -> pd.DataFrame:
    df = df.copy()
    df["publish_date"] = pd.to_datetime(df["publish_date"], errors="coerce")
    for c in ["duration_sec", "views", "likes", "comments"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["publish_date", "views"]).copy()
    df["duration_min"] = df["duration_sec"] / 60
    df["age_days"] = (pd.Timestamp(ref_date) - df["publish_date"]).dt.days.clip(lower=1)
    df["views_per_day"] = df["views"] / df["age_days"]
    df["like_rate_pct"] = df["likes"] / df["views"] * 100
    df["comments_per_1k"] = df["comments"] / df["views"] * 1000
    df["views_per_min"] = df["views"] / df["duration_min"]
    df["year"] = df["publish_date"].dt.year
    df["month"] = df["publish_date"].dt.to_period("M").dt.to_timestamp()
    df["franchise"] = df["title"].apply(franchise)
    return df.sort_values("publish_date", ascending=False)

@st.cache_data(show_spinner=False)
def dea_efficiency(df: pd.DataFrame, inputs: list[str], outputs: list[str]) -> pd.Series:
    """CCR input-oriented DEA. Returns efficiency theta in (0, 1]."""
    X = df[inputs].to_numpy(dtype=float).T   # inputs x DMUs
    Y = df[outputs].to_numpy(dtype=float).T  # outputs x DMUs
    # avoid zeros in outputs (e.g. comments=0)
    Y = np.where(Y <= 0, 0.5, Y)
    n = X.shape[1]
    eff = np.full(n, np.nan)
    for j in range(n):
        # variables: [theta, lambda_1..lambda_n]; minimize theta
        c = np.r_[1.0, np.zeros(n)]
        # X lambda - theta * x_j <= 0
        A1 = np.hstack([-X[:, [j]], X])
        # -Y lambda <= -y_j
        A2 = np.hstack([np.zeros((Y.shape[0], 1)), -Y])
        A = np.vstack([A1, A2])
        b = np.r_[np.zeros(X.shape[0]), -Y[:, j]]
        bounds = [(0, None)] * (n + 1)
        res = linprog(c, A_ub=A, b_ub=b, bounds=bounds, method="highs")
        if res.success:
            eff[j] = min(res.x[0], 1.0)
    return pd.Series(eff, index=df.index, name="dea_efficiency")

st.title("📺 看美劇學英文 with Bella｜影片數據分析系統")
st.caption("公開長影片（不含 Shorts、直播與會員限定）・EDA 探索分析＋DEA 效率分析・資料擷取於 2026-12-10")

with st.sidebar:
    st.header("⚙️ 資料與篩選")
    uploaded = st.file_uploader("上傳新的影片清單 CSV（欄位需相同）", type="csv")
    ref_date = st.date_input("觀看數計算基準日", value=date(2026, 12, 10))
    raw = pd.read_csv(uploaded) if uploaded else load_default()
    data = prepare(raw, ref_date)

    years = sorted(data["year"].unique(), reverse=True)
    sel_years = st.multiselect("發布年份", years, default=years)
    keyword = st.text_input("標題關鍵字搜尋", "")
    min_views = st.slider("最低觀看次數", 0, int(data["views"].max()), 0, step=1000)
    dur_range = st.slider("時長（分鐘）", 0.0, float(np.ceil(data["duration_min"].max())),
                          (0.0, float(np.ceil(data["duration_min"].max()))), step=1.0)
    top_n = st.slider("排行榜顯示筆數", 5, 30, 10)
    dedup = st.toggle("排行榜依作品／系列去重", value=True)

f = data[data["year"].isin(sel_years) & (data["views"] >= min_views)
         & data["duration_min"].between(dur_range[0], dur_range[1])].copy()
if keyword:
    f = f[f["title"].str.contains(keyword, case=False, na=False)]

if f.empty:
    st.warning("目前篩選條件下沒有資料，請放寬條件。")
    st.stop()

# KPI
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("影片數", f"{len(f):,}")
k2.metric("總觀看", f"{int(f['views'].sum()):,}")
k3.metric("觀看中位數", f"{int(f['views'].median()):,}")
k4.metric("平均按讚率", f"{f['like_rate_pct'].mean():.2f}%")
k5.metric("平均時長", f"{f['duration_min'].mean():.1f} 分")
k6.metric("總留言", f"{int(f['comments'].sum()):,}")

tab_eda, tab_trend, tab_rank, tab_scatter, tab_dea, tab_table = st.tabs(
    ["🔍 EDA 總覽", "📈 時間趨勢", "🏆 排行榜（去重）", "🎯 互動散佈", "⚖️ DEA 效率", "🗂️ 資料表"])

with tab_eda:
    st.subheader("資料品質與分佈")
    c1, c2 = st.columns(2)
    with c1:
        miss = f[["video_id", "title", "publish_date", "duration_sec", "views", "likes", "comments", "url"]].isna().sum()
        st.write("**遺漏值檢查**（每欄遺漏筆數）")
        st.dataframe(miss.rename("missing").to_frame().T, use_container_width=True)
        desc = f[["duration_min", "views", "likes", "comments", "views_per_day", "like_rate_pct"]].describe().T
        st.write("**敘述統計**")
        st.dataframe(desc.round(2), use_container_width=True)
    with c2:
        fig = px.histogram(f, x="views", nbins=30, log_x=True, title="觀看次數分佈（log 尺度，右偏長尾）",
                           labels={"views": "views"})
        st.plotly_chart(fig, use_container_width=True)
        fig = px.box(f, x="year", y="views", log_y=True, points="all",
                     title="各年份觀看次數（log 尺度）", hover_data=["title"])
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("變數相關性（log1p 轉換後 Pearson）")
    num_cols = ["duration_sec", "views", "likes", "comments", "age_days", "views_per_day", "like_rate_pct"]
    corr = np.log1p(f[num_cols].clip(lower=0)).corr()
    fig = px.imshow(corr, text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1,
                    title="相關係數熱力圖")
    st.plotly_chart(fig, use_container_width=True)
    st.info("判讀：觀看與按讚、留言高度相關；發布越久累積觀看通常越高（age 效應），"
            "因此跨期比較應同時看 views_per_day。時長與觀看僅弱相關，長不必然紅，內容與作品本身更關鍵。")

    # outliers by IQR on log views
    lv = np.log1p(f["views"]); q1, q3 = lv.quantile([.25, .75]); iqr = q3 - q1
    out = f[lv > q3 + 1.5 * iqr].sort_values("views", ascending=False)
    st.subheader(f"觀看數離群值（log 尺度 IQR 法）：{len(out)} 支爆款")
    st.dataframe(out[["publish_date", "title", "views", "likes", "comments", "views_per_day"]]
                 .assign(publish_date=lambda d: d["publish_date"].dt.date),
                 use_container_width=True, hide_index=True)

with tab_trend:
    monthly = f.groupby("month").agg(videos=("video_id", "count"),
                                     median_views=("views", "median"),
                                     total_views=("views", "sum")).reset_index()
    fig = go.Figure()
    fig.add_bar(x=monthly["month"], y=monthly["videos"], name="發布支數", yaxis="y2", opacity=.45)
    fig.add_scatter(x=monthly["month"], y=monthly["median_views"], name="觀看中位數", mode="lines+markers")
    fig.update_layout(title="每月發布量與觀看中位數", yaxis=dict(title="觀看中位數"),
                      yaxis2=dict(title="發布支數", overlaying="y", side="right"))
    st.plotly_chart(fig, use_container_width=True)

    yearly = f.groupby("year").agg(videos=("video_id", "count"), total_views=("views", "sum"),
                                   median_views=("views", "median"),
                                   median_vpd=("views_per_day", "median")).reset_index()
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(px.bar(yearly, x="year", y="total_views", title="各年份影片累積總觀看"),
                        use_container_width=True)
    with c2:
        st.plotly_chart(px.bar(yearly, x="year", y="median_vpd",
                               title="各年份每日觀看中位數（校正累積時間）"),
                        use_container_width=True)
    st.dataframe(yearly.round(1), use_container_width=True, hide_index=True)

with tab_rank:
    metric = st.selectbox("排名指標", ["views", "views_per_day", "likes", "comments",
                                        "like_rate_pct", "comments_per_1k"],
                          format_func=lambda x: {"views": "觀看次數", "views_per_day": "每日觀看",
                                                 "likes": "按讚數", "comments": "留言數",
                                                 "like_rate_pct": "按讚率 %",
                                                 "comments_per_1k": "每千觀看留言數"}[x])
    rank_df = f.sort_values(metric, ascending=False)
    if dedup:
        # keep best per franchise; "其他／單集" stays ungrouped
        named = rank_df[rank_df["franchise"] != "其他／單集"].drop_duplicates("franchise", keep="first")
        others = rank_df[rank_df["franchise"] == "其他／單集"]
        rank_df = pd.concat([named, others]).sort_values(metric, ascending=False)
    top = rank_df.head(top_n).iloc[::-1]
    fig = px.bar(top, x=metric, y="title", orientation="h", color="franchise",
                 title=f"Top {top_n}（{'已依作品去重' if dedup else '未去重'}）",
                 hover_data=["publish_date", "views", "likes", "comments"])
    fig.update_layout(height=max(420, top_n * 42), yaxis_title="")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(rank_df.head(top_n)[["publish_date", "franchise", "title", "views", "views_per_day",
                                      "likes", "like_rate_pct", "comments", "url"]]
                 .assign(publish_date=lambda d: d["publish_date"].dt.date).round(2),
                 use_container_width=True, hide_index=True)

    st.subheader("作品／系列彙總")
    fr = (f[f["franchise"] != "其他／單集"].groupby("franchise")
          .agg(videos=("video_id", "count"), total_views=("views", "sum"),
               median_views=("views", "median"), max_views=("views", "max"))
          .sort_values("total_views", ascending=False).reset_index())
    st.plotly_chart(px.bar(fr.head(15), x="total_views", y="franchise", orientation="h",
                           title="系列總觀看 Top 15", hover_data=["videos", "median_views", "max_views"]),
                    use_container_width=True)
    st.dataframe(fr.round(0), use_container_width=True, hide_index=True)

with tab_scatter:
    opts = ["duration_min", "views", "likes", "comments", "age_days", "views_per_day",
            "like_rate_pct", "comments_per_1k", "views_per_min"]
    c1, c2, c3 = st.columns(3)
    x = c1.selectbox("X 軸", opts, index=0)
    y = c2.selectbox("Y 軸", opts, index=1)
    size = c3.selectbox("點大小", ["likes", "comments", "views", "duration_min"], index=0)
    logx = st.toggle("X 軸 log", value=False)
    logy = st.toggle("Y 軸 log", value=True)
    fig = px.scatter(f, x=x, y=y, size=size, color="year", hover_name="title",
                     hover_data=["publish_date", "views", "likes", "comments", "franchise"],
                     log_x=logx, log_y=logy, title=f"{y} vs {x}（顏色＝年份）", size_max=28)
    st.plotly_chart(fig, use_container_width=True)
    st.caption("提示：把 X 換成 age_days、Y 換成 views，可看出累積時間效應；換成 views_per_day 則是校正後的熱度。")

with tab_dea:
    st.subheader("DEA 資料包絡分析（CCR、投入導向）")
    st.markdown(
        "把每支影片視為一個決策單位（DMU）：**投入**是製作與曝光成本的代理變數，"
        "**產出**是觀眾回報。效率值 θ∈(0,1]，θ=1 表示位於效率前緣；θ 越低，代表用同等投入本可獲得更多產出。")
    c1, c2 = st.columns(2)
    inputs = c1.multiselect("投入變數", ["duration_min", "age_days"], default=["duration_min", "age_days"])
    outputs = c2.multiselect("產出變數", ["views", "likes", "comments"], default=["views", "likes", "comments"])
    run_dea = st.toggle("計算 DEA 效率（開啟後計算，首次約數秒，之後使用快取）", value=False)
    if run_dea and inputs and outputs and len(f) >= 5:
        with st.spinner("求解線性規劃中…"):
            dea = f.copy()
            dea["dea_efficiency"] = dea_efficiency(dea, inputs, outputs)
        eff = dea.dropna(subset=["dea_efficiency"])
        frontier = eff[eff["dea_efficiency"] >= 0.999].sort_values("views", ascending=False)
        m1, m2, m3 = st.columns(3)
        m1.metric("效率前緣影片（θ=1）", len(frontier))
        m2.metric("平均效率", f"{eff['dea_efficiency'].mean():.3f}")
        m3.metric("效率中位數", f"{eff['dea_efficiency'].median():.3f}")
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(px.histogram(eff, x="dea_efficiency", nbins=25,
                                         title="DEA 效率值分佈"), use_container_width=True)
        with c2:
            st.plotly_chart(px.scatter(eff, x="duration_min", y="views", color="dea_efficiency",
                                       hover_name="title", log_y=True,
                                       title="時長 vs 觀看（顏色＝DEA 效率）"),
                            use_container_width=True)
        st.write("**效率前緣影片**")
        st.dataframe(frontier[["publish_date", "franchise", "title", "duration_min", "age_days",
                               "views", "likes", "comments", "dea_efficiency"]]
                     .assign(publish_date=lambda d: d["publish_date"].dt.date).round(3),
                     use_container_width=True, hide_index=True)
        st.write("**效率最低的影片（改善空間最大）**")
        st.dataframe(eff.nsmallest(10, "dea_efficiency")
                     [["publish_date", "franchise", "title", "duration_min", "age_days",
                       "views", "likes", "comments", "dea_efficiency"]]
                     .assign(publish_date=lambda d: d["publish_date"].dt.date).round(3),
                     use_container_width=True, hide_index=True)
        st.info("限制：時長與上架天數只是成本／曝光的粗略代理，未含製作成本、縮圖、標題、"
                "演算法推薦與會員限定影片；DEA 結果適合做相對比較與找標竿，不宜當絕對績效。")
    elif not run_dea:
        st.info("開啟上方開關即可計算 DEA 效率（為加快首頁載入，預設不自動計算）。")
    else:
        st.warning("請至少選一個投入與一個產出變數，且篩選後影片數需 ≥ 5。")

with tab_table:
    cols = ["publish_date", "franchise", "title", "duration_min", "views", "views_per_day",
            "likes", "like_rate_pct", "comments", "comments_per_1k", "url"]
    table = f[cols].assign(publish_date=lambda d: d["publish_date"].dt.date).round(2)
    st.dataframe(table, use_container_width=True, hide_index=True,
                 column_config={"url": st.column_config.LinkColumn("YouTube 連結")})
    st.download_button("⬇️ 下載篩選後 CSV", table.to_csv(index=False).encode("utf-8-sig"),
                       file_name="filtered_videos.csv", mime="text/csv")

st.divider()
st.caption("方法：EDA（分佈、相關、離群、時間校正）＋ DEA-CCR 投入導向線性規劃（scipy.optimize.linprog）。"
           "作品去重以標題《》與已知系列關鍵字判定。")
