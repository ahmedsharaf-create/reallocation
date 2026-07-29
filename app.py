"""
app.py
------
Streamlit web app: يعيد توزيع الفروع على المديرين بأقل مسافة سفر ممكنة،
مع الحفاظ الصارم على عدد الفروع الحالي (Max Branches) لكل مدير.
"""

import io
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium

from distance_utils import build_haversine_matrix, build_google_matrix
from optimizer import optimize_assignment
from export_utils import build_excel_bytes

st.set_page_config(page_title="توزيع الفروع الذكي", layout="wide", page_icon="🗺️")

# ---------------------------------------------------------------------------
# Column-name normalization: accepts several common header spellings
# ---------------------------------------------------------------------------
BRANCH_ALIASES = {
    "branch": ["shop name", "branch", "branch name", "اسم الفرع", "فرع"],
    "lat": ["lat", "latitude", "خط العرض"],
    "lng": ["lng", "long", "lon", "longitude", "log", "خط الطول"],
}
MANAGER_ALIASES = {
    "manager": ["manager", "area manager", "اسم المدير", "المدير"],
    "lat": ["lat", "latitude", "خط العرض"],
    "lng": ["lng", "long", "lon", "longitude", "log", "خط الطول"],
    "maxbranches": ["max branches", "maxbranches", "max_branches", "العدد المسموح", "عدد الفروع"],
}


def normalize_columns(df: pd.DataFrame, aliases: dict) -> pd.DataFrame:
    df = df.copy()
    lower_map = {c: str(c).strip().lower() for c in df.columns}
    rename = {}
    for target, options in aliases.items():
        for col, low in lower_map.items():
            if low in options:
                rename[col] = target
                break
    df = df.rename(columns=rename)
    return df


COLOR_PALETTE = [
    "red", "blue", "green", "purple", "orange", "darkred", "cadetblue",
    "darkgreen", "darkblue", "darkpurple", "pink", "lightblue", "gray",
]


def color_for(index):
    return COLOR_PALETTE[index % len(COLOR_PALETTE)]


# ---------------------------------------------------------------------------
# Sidebar: API key + data upload
# ---------------------------------------------------------------------------
st.sidebar.header("⚙️ الإعدادات")

api_key = st.sidebar.text_input(
    "Google Maps API Key",
    type="password",
    help="لازم يكون مفعّل عليه Distance Matrix API. لو تركته فاضي، هيتم استخدام المسافة المستقيمة (Haversine) كبديل تقريبي.",
)
use_google = st.sidebar.checkbox("استخدام Google Distance Matrix API (مسافة القيادة الفعلية)", value=bool(api_key))

st.sidebar.markdown("---")
st.sidebar.subheader("📂 رفع البيانات")

branches_file = st.sidebar.file_uploader("ملف الفروع (Branch, Lat, Lng)", type=["xlsx", "csv"], key="branches")
managers_file = st.sidebar.file_uploader("ملف المديرين (Manager, Lat, Lng, Max Branches)", type=["xlsx", "csv"], key="managers")

st.sidebar.markdown("---")
st.sidebar.caption(
    "💡 لو مفيش عندك ملفات جاهزة، نزّل القوالب من الصفحة الرئيسية تحت وابدأ منها."
)

# ---------------------------------------------------------------------------
# Main page
# ---------------------------------------------------------------------------
st.title("🗺️ إعادة توزيع الفروع على المديرين")
st.caption("توزيع عادل وذكي بناءً على أقرب مسافة سفر فعلية، مع الحفاظ التام على عدد الفروع المخصص لكل مدير.")

with st.expander("📥 تحميل قوالب Excel فاضية"):
    col1, col2 = st.columns(2)
    branch_template = pd.DataFrame({"Branch": ["Example Branch"], "Lat": [30.05], "Lng": [31.23]})
    manager_template = pd.DataFrame(
        {"Manager": ["Example Manager"], "Lat": [30.0], "Lng": [31.2], "MaxBranches": [10]}
    )
    with col1:
        buf1 = io.BytesIO()
        branch_template.to_excel(buf1, index=False)
        st.download_button("⬇️ قالب الفروع", buf1.getvalue(), "branches_template.xlsx")
    with col2:
        buf2 = io.BytesIO()
        manager_template.to_excel(buf2, index=False)
        st.download_button("⬇️ قالب المديرين", buf2.getvalue(), "managers_template.xlsx")

if not branches_file or not managers_file:
    st.info("⬆️ ارفع ملف الفروع وملف المديرين من الشريط الجانبي عشان تبدأ.")
    st.stop()

# ---------------------------------------------------------------------------
# Load & normalize data
# ---------------------------------------------------------------------------
def read_any(f):
    if f.name.lower().endswith(".csv"):
        return pd.read_csv(f)
    return pd.read_excel(f)


try:
    branches_raw = read_any(branches_file)
    managers_raw = read_any(managers_file)
except Exception as e:
    st.error(f"في مشكلة في قراءة الملف: {e}")
    st.stop()

branches_df = normalize_columns(branches_raw, BRANCH_ALIASES)
managers_df = normalize_columns(managers_raw, MANAGER_ALIASES)

required_branch_cols = {"branch", "lat", "lng"}
required_manager_cols = {"manager", "lat", "lng", "maxbranches"}

if not required_branch_cols.issubset(branches_df.columns):
    st.error(f"ملف الفروع لازم يحتوي على الأعمدة: {required_branch_cols}. الأعمدة الموجودة: {list(branches_raw.columns)}")
    st.stop()

if not required_manager_cols.issubset(managers_df.columns):
    st.error(f"ملف المديرين لازم يحتوي على الأعمدة: {required_manager_cols}. الأعمدة الموجودة: {list(managers_raw.columns)}")
    st.stop()

branches_df = branches_df[["branch", "lat", "lng"]].rename(
    columns={"branch": "Branch", "lat": "Lat", "lng": "Lng"}
)
managers_df = managers_df[["manager", "lat", "lng", "maxbranches"]].rename(
    columns={"manager": "Manager", "lat": "Lat", "lng": "Lng", "maxbranches": "MaxBranches"}
)
managers_df["Manager"] = managers_df["Manager"].astype(str).str.strip()
branches_df["Branch"] = branches_df["Branch"].astype(str).str.strip()
managers_df["MaxBranches"] = managers_df["MaxBranches"].astype(int)

st.subheader("📋 البيانات المرفوعة")
c1, c2 = st.columns(2)
with c1:
    st.markdown(f"**الفروع ({len(branches_df)})**")
    st.dataframe(branches_df, use_container_width=True, height=250)
with c2:
    st.markdown(f"**المديرين ({len(managers_df)})** — العدد المسموح لكل مدير محفوظ كما هو ولن يتغير")
    st.dataframe(managers_df, use_container_width=True, height=250)

total_capacity = int(managers_df["MaxBranches"].sum())
total_branches = len(branches_df)

if total_capacity != total_branches:
    st.error(
        f"⚠️ مجموع Max Branches لكل المديرين = {total_capacity}، لكن عدد الفروع الكلي = {total_branches}. "
        "لازم الرقمين يتساووا بالظبط عشان التوزيع يشتغل صح. راجع ملف المديرين أو الفروع."
    )
    st.stop()

st.success(f"✅ البيانات جاهزة: {total_branches} فرع على {len(managers_df)} مدير (المجموع متطابق).")

show_lines = st.checkbox("عرض خطوط الربط بين كل مدير والفروع بتاعته على الخريطة", value=(total_branches <= 40))

run = st.button("🚀 تحسين وتوزيع الفروع", type="primary", use_container_width=True)

if not run:
    st.stop()

# ---------------------------------------------------------------------------
# Distance matrix
# ---------------------------------------------------------------------------
duration_min = None
if use_google and api_key:
    progress = st.progress(0.0, text="بيتم حساب مسافات القيادة الفعلية عبر Google Maps...")

    def cb(p):
        progress.progress(min(p, 1.0), text=f"بيتم حساب مسافات القيادة الفعلية عبر Google Maps... {int(p*100)}%")

    distance_km, duration_min, api_errors = build_google_matrix(managers_df, branches_df, api_key, cb)
    progress.empty()
    if api_errors:
        with st.expander(f"⚠️ {len(api_errors)} تحذير من Google API (تم استخدام مسافة تقريبية لهذه الحالات)"):
            for e in api_errors[:50]:
                st.write("- " + e)
else:
    st.warning("⚠️ مفيش مفتاح Google API متاح، بيتم استخدام المسافة المستقيمة (Haversine) كتقريب.")
    distance_km, duration_min = build_haversine_matrix(managers_df, branches_df)

# ---------------------------------------------------------------------------
# Optimize
# ---------------------------------------------------------------------------
with st.spinner("بيتم حساب أفضل توزيع (Integer Linear Programming)..."):
    try:
        assignment_df, status = optimize_assignment(distance_km, managers_df)
    except ValueError as e:
        st.error(str(e))
        st.stop()

if status != "Optimal":
    st.warning(f"حالة الحل: {status} (ممكن الحل يكون غير مضمون كأفضل حل).")

if duration_min is not None:
    assignment_df["DurationMin"] = assignment_df.apply(
        lambda r: duration_min.loc[r["Manager"], r["Branch"]], axis=1
    )

# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
st.header("📊 نتائج التوزيع الجديد")

summary_df = (
    assignment_df.groupby("Manager")
    .agg(BranchesCount=("Branch", "count"), TotalDistanceKM=("DistanceKM", "sum"))
    .reset_index()
    .sort_values("Manager")
)
summary_df["TotalDistanceKM"] = summary_df["TotalDistanceKM"].round(1)

st.dataframe(summary_df, use_container_width=True)

tabs = st.tabs(["🗂️ تفاصيل التوزيع"] + [f"👤 {m}" for m in sorted(assignment_df["Manager"].unique())])
with tabs[0]:
    st.dataframe(assignment_df.sort_values(["Manager", "DistanceKM"]), use_container_width=True, height=400)
for tab, m in zip(tabs[1:], sorted(assignment_df["Manager"].unique())):
    with tab:
        sub = assignment_df[assignment_df["Manager"] == m].sort_values("DistanceKM")
        st.dataframe(sub, use_container_width=True)

# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------
st.header("🗺️ خريطة تفاعلية")

manager_color = {m: color_for(i) for i, m in enumerate(sorted(managers_df["Manager"].unique()))}
branch_coords = branches_df.set_index("Branch")[["Lat", "Lng"]]
manager_coords = managers_df.set_index("Manager")[["Lat", "Lng"]]

center_lat = pd.concat([branches_df["Lat"], managers_df["Lat"]]).mean()
center_lng = pd.concat([branches_df["Lng"], managers_df["Lng"]]).mean()

m = folium.Map(location=[center_lat, center_lng], zoom_start=11, tiles="cartodbpositron")

for manager, color in manager_color.items():
    lat, lng = manager_coords.loc[manager, "Lat"], manager_coords.loc[manager, "Lng"]
    folium.Marker(
        [lat, lng],
        popup=f"👤 {manager}",
        tooltip=manager,
        icon=folium.Icon(color=color, icon="home", prefix="fa"),
    ).add_to(m)

for _, row in assignment_df.iterrows():
    blat, blng = branch_coords.loc[row["Branch"], "Lat"], branch_coords.loc[row["Branch"], "Lng"]
    color = manager_color[row["Manager"]]
    folium.CircleMarker(
        [blat, blng],
        radius=5,
        color=color,
        fill=True,
        fill_color=color,
        fill_opacity=0.9,
        popup=f"{row['Branch']} → {row['Manager']} ({row['DistanceKM']:.1f} km)",
        tooltip=row["Branch"],
    ).add_to(m)
    if show_lines:
        mlat, mlng = manager_coords.loc[row["Manager"], "Lat"], manager_coords.loc[row["Manager"], "Lng"]
        folium.PolyLine([[mlat, mlng], [blat, blng]], color=color, weight=1, opacity=0.5).add_to(m)

st_folium(m, use_container_width=True, height=600, returned_objects=[])

# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
st.header("⬇️ تصدير النتائج")
excel_bytes = build_excel_bytes(assignment_df, summary_df)
st.download_button(
    "⬇️ تحميل النتائج Excel",
    data=excel_bytes,
    file_name="branch_distribution_result.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    use_container_width=True,
)
