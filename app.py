"""SPK Bidikmisi UNTAN - AHP + Weighted Product (WP).
Jalankan: streamlit run app.py
Login bawaan: admin / spk2026 (ubah lewat env SPK_USER dan SPK_PASS atau .streamlit/secrets.toml)
"""
import hmac
import io
import json
import os
from fractions import Fraction
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SPK Bidikmisi UNTAN", page_icon="🎓", layout="wide")

BASE = Path(__file__).parent
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(exist_ok=True)
F_DATA = DATA_DIR / "pendaftar.csv"
F_CFG = DATA_DIR / "config.json"

NAVY, AMBER, GREY = "#12355B", "#E8A317", "#B9C2CC"
RI = {1: 0, 2: 0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}
SAATY = ["9", "8", "7", "6", "5", "4", "3", "2", "1", "1/2", "1/3", "1/4", "1/5", "1/6", "1/7", "1/8", "1/9"]

# ---------------------------------------------------------------- default data
DEFAULT_CRITERIA = pd.DataFrame(
    {
        "kode": ["K1", "K2", "K3", "K4", "K5"],
        "nama": ["Nilai rata-rata rapor", "Usia", "Pendapatan orang tua", "Status kepemilikan rumah", "Jumlah tanggungan"],
        "tipe": ["benefit", "cost", "cost", "benefit", "benefit"],
    }
)
DEFAULT_SUB = pd.DataFrame(
    {
        "Skor": [1, 2, 3, 4, 5],
        "K1": ["<50", "50-60", "60-70", "70-80", ">80"],
        "K2": ["<19", "19", "20", "21", ">21"],
        "K3": ["<300.000", "300.000-800.000", "800.000-1.500.000", "1.500.000-3.000.000", ">3.000.000"],
        "K4": ["Pribadi", "Warisan", "Sewa tahunan", "Sewa bulanan", "Menumpang"],
        "K5": ["1 orang", "2 orang", "3 orang", "4-5 orang", ">5 orang"],
    }
)
# pasangan (baris lebih penting dari kolom = nilai >1)
DEFAULT_PAIRS = {
    "K1-K2": "1/2", "K1-K3": "1/2", "K1-K4": "1", "K1-K5": "1/2",
    "K2-K3": "2", "K2-K4": "2", "K2-K5": "2",
    "K3-K4": "2", "K3-K5": "1", "K4-K5": "1/2",
}
_SCORES = """4 3 1 3 3;3 5 2 3 2;2 1 1 5 2;4 1 1 1 4;2 4 3 4 4;2 5 2 4 3;5 3 1 1 2;2 1 4 1 5;1 3 1 3 5;4 2 3 1 4;
2 4 2 3 1;2 3 1 3 3;4 2 2 1 1;4 5 4 5 2;3 4 1 3 2;2 3 1 5 2;4 2 4 2 2;1 4 4 4 2;3 4 3 5 1;3 1 2 3 2;
5 5 3 1 4;2 4 1 5 4;4 5 3 4 5;5 4 5 4 5;5 1 3 1 5;1 5 3 4 2;5 3 3 3 2;4 3 5 2 2;3 4 3 2 2;2 4 2 3 5"""
_NAMES = [
    "Andi Prasetyo", "Budi Santoso", "Citra Lestari", "Dewi Anggraini", "Eko Wijaya", "Fajar Ramadhan",
    "Gita Permata", "Hendra Kusuma", "Indah Safitri", "Joko Susilo", "Kiki Amelia", "Lutfi Hakim",
    "Maya Putri", "Nanda Pratama", "Oki Firmansyah", "Putri Maharani", "Qori Rahman", "Rina Wulandari",
    "Satria Nugraha", "Tika Handayani", "Umar Fauzi", "Vina Oktaviani", "Wahyu Hidayat", "Yoga Saputra",
    "Zahra Aulia", "Bagas Setiawan", "Dian Purnama", "Farah Nabila", "Galih Mahendra", "Intan Kurnia",
]


def default_data() -> pd.DataFrame:
    rows = [[int(v) for v in r.split()] for r in _SCORES.replace("\n", "").split(";")]
    df = pd.DataFrame(rows, columns=["K1", "K2", "K3", "K4", "K5"])
    df.insert(0, "nama", _NAMES)
    df.insert(0, "kode", [f"A{i}" for i in range(1, 31)])
    return df


# ---------------------------------------------------------------- storage
def load_config() -> dict:
    cfg = {
        "kuota": 5,
        "pairs": DEFAULT_PAIRS.copy(),
        "criteria": DEFAULT_CRITERIA.to_dict("list"),
        "sub": DEFAULT_SUB.to_dict("list"),
    }
    if F_CFG.exists():
        try:
            cfg.update(json.loads(F_CFG.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    F_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def load_data() -> pd.DataFrame:
    if F_DATA.exists():
        try:
            return pd.read_csv(F_DATA)
        except Exception:
            pass
    return default_data()


def save_data(df: pd.DataFrame) -> None:
    df.to_csv(F_DATA, index=False)


# ---------------------------------------------------------------- calculation
def pairs_to_matrix(pairs: dict, codes: list) -> np.ndarray:
    n = len(codes)
    A = np.ones((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            v = float(Fraction(pairs[f"{codes[i]}-{codes[j]}"]))
            A[i, j], A[j, i] = v, 1 / v
    return A


def ahp(pairs: dict, codes: list) -> dict:
    A = pairs_to_matrix(pairs, codes)
    n = len(codes)
    colsum = A.sum(axis=0)
    N = A / colsum
    w = N.mean(axis=1)
    Aw = A @ w
    lam = float((Aw / w).mean())
    CI = (lam - n) / (n - 1)
    CR = CI / RI[n] if RI[n] else 0.0
    return dict(A=A, colsum=colsum, N=N, w=w, Aw=Aw, lam=lam, CI=CI, CR=CR)


def wp(df: pd.DataFrame, w: np.ndarray, tipe: list, codes: list) -> pd.DataFrame:
    X = df[codes].astype(float).values
    exps = np.array([wi if t == "benefit" else -wi for wi, t in zip(w, tipe)])
    P = X ** exps  # pangkat per kriteria
    S = P.prod(axis=1)
    V = S / S.sum()
    out = df[["kode", "nama"]].copy()
    out["S"], out["V"] = S, V
    out = out.sort_values("V", ascending=False).reset_index(drop=True)
    out.insert(0, "Peringkat", np.arange(1, len(out) + 1))
    return out


def powers_table(df, w, tipe, codes):
    X = df[codes].astype(float).values
    exps = np.array([wi if t == "benefit" else -wi for wi, t in zip(w, tipe)])
    t = pd.DataFrame(X ** exps, columns=codes)
    t.insert(0, "kode", df["kode"].values)
    return t


def status(rank_df: pd.DataFrame, kuota: int) -> pd.DataFrame:
    r = rank_df.copy()
    r["Status"] = np.where(r["Peringkat"] <= kuota, "Diterima", "Ditolak")
    return r


def reweight(w: np.ndarray, k: int, new: float) -> np.ndarray:
    """Ubah bobot kriteria ke-k, sisanya diskalakan proporsional agar total = 1."""
    out = w * (1 - new) / (1 - w[k])
    out[k] = new
    return out


# ---------------------------------------------------------------- export
def make_excel(df, crit, res, rank, kuota) -> bytes:
    codes = list(crit["kode"])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Data Pendaftar", index=False)
        crit.assign(bobot_AHP=res["w"]).to_excel(xw, sheet_name="Kriteria & Bobot", index=False)
        pd.DataFrame(res["A"], index=codes, columns=codes).to_excel(xw, sheet_name="AHP Matriks")
        pd.DataFrame(res["N"], index=codes, columns=codes).to_excel(xw, sheet_name="AHP Normalisasi")
        pd.DataFrame(
            {"lambda_max": [res["lam"]], "CI": [res["CI"]], "CR": [res["CR"]], "Konsisten": [res["CR"] <= 0.10]}
        ).to_excel(xw, sheet_name="AHP Konsistensi", index=False)
        powers_table(df, res["w"], list(crit["tipe"]), codes).to_excel(xw, sheet_name="WP Pangkat", index=False)
        status(rank, kuota).to_excel(xw, sheet_name="WP Ranking", index=False)
    return buf.getvalue()


def make_pdf(df, crit, res, rank, kuota) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)

    def tbl(data, widths=None, hl=0):
        t = Table(data, colWidths=widths, repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor(GREY)),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ]
        if hl:
            style.append(("BACKGROUND", (0, 1), (-1, hl), colors.HexColor("#FBEFD0")))
        t.setStyle(TableStyle(style))
        return t

    r = status(rank, kuota)
    el = [
        Paragraph("Laporan Hasil Penerimaan Bidikmisi UNTAN", ss["Title"]),
        Paragraph("Sistem Pendukung Keputusan - AHP + Weighted Product (WP). Data berupa data simulasi.", ss["Normal"]),
        Spacer(1, 10),
        Paragraph("1. Kriteria dan bobot AHP", ss["Heading3"]),
        tbl([["Kode", "Kriteria", "Jenis", "Bobot"]] + [[c.kode, c.nama, c.tipe, f"{b:.4f}"] for c, b in zip(crit.itertuples(), res["w"])]),
        Spacer(1, 6),
        Paragraph(
            f"lambda max = {res['lam']:.4f}; CI = {res['CI']:.4f}; CR = {res['CR']:.4f} "
            f"({'konsisten, CR <= 0,10' if res['CR'] <= 0.10 else 'TIDAK konsisten'})",
            ss["Normal"],
        ),
        Spacer(1, 10),
        Paragraph(f"2. Peringkat WP (kuota {kuota})", ss["Heading3"]),
        tbl(
            [["Rank", "Kode", "Nama", "S", "V", "Status"]]
            + [[x.Peringkat, x.kode, x.nama, f"{x.S:.4f}", f"{x.V:.4f}", x.Status] for x in r.itertuples()],
            hl=kuota,
        ),
    ]
    doc.build(el)
    return buf.getvalue()


# ---------------------------------------------------------------- style
CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap');
html, body, [class*="css"] {{ font-family: 'Public Sans', sans-serif; }}
h1, h2, h3 {{ color: {NAVY}; letter-spacing: -0.01em; }}
[data-testid="stSidebar"] {{ background: {NAVY}; }}
[data-testid="stSidebar"] * {{ color: #EAF0F6 !important; }}
[data-testid="stMetric"] {{ background: #F3F5F7; border-left: 4px solid {NAVY}; padding: 10px 14px; border-radius: 4px; }}
.stButton > button {{ border-radius: 4px; }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------- auth
def creds():
    try:
        return st.secrets["admin_user"], st.secrets["admin_pass"]
    except Exception:
        return os.environ.get("SPK_USER", "admin"), os.environ.get("SPK_PASS", "spk2026")


def login_page():
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("## SPK Bidikmisi UNTAN")
        st.caption("Penentuan penerima beasiswa dengan AHP + Weighted Product")
        with st.form("login"):
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            ok = st.form_submit_button("Masuk", type="primary")
        if ok:
            cu, cp = creds()
            if hmac.compare_digest(u, cu) and hmac.compare_digest(p, cp):
                st.session_state.auth = True
                st.rerun()
            else:
                st.error("Username atau password salah. Periksa lagi lalu coba masuk.")


if not st.session_state.get("auth"):
    login_page()
    st.stop()

# ---------------------------------------------------------------- shared state
cfg = load_config()
crit = pd.DataFrame(cfg["criteria"])
codes = list(crit["kode"])
tipe = list(crit["tipe"])
df = load_data()
kuota = int(cfg["kuota"])

PAGES = ["Dashboard", "Data Pendaftar", "Pengaturan", "Pengolahan", "Hasil & Laporan", "Uji Sensitivitas"]
if "page" not in st.session_state:
    st.session_state.page = "Dashboard"


def goto(p):
    st.session_state.page = p


with st.sidebar:
    st.markdown("### SPK Bidikmisi")
    st.radio("Menu", PAGES, key="page", label_visibility="collapsed")
    st.divider()
    if st.button("Keluar"):
        st.session_state.auth = False
        st.rerun()

page = st.session_state.page

try:
    res = ahp(cfg["pairs"], codes)
    rank = wp(df, res["w"], tipe, codes)
    calc_ok = True
except Exception as e:  # data kosong / skor tidak valid
    calc_ok, calc_err = False, str(e)

# ================================================================ DASHBOARD
if page == "Dashboard":
    st.title("Dashboard")
    if not calc_ok:
        st.error(f"Perhitungan belum bisa dijalankan: {calc_err}")
        st.stop()
    consistent = res["CR"] <= 0.10
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pendaftar", len(df))
    c2.metric("Kuota penerima", kuota)
    c3.metric("Konsistensi AHP", "Konsisten" if consistent else "Belum konsisten", f"CR {res['CR']:.4f}", delta_color="off")
    top = rank.iloc[0]
    c4.metric("Peringkat 1", f"{top.kode} - {top.nama}")

    b1, b2, b3 = st.columns(3)
    b1.button("Data Pendaftar", on_click=goto, args=("Data Pendaftar",), width="stretch")
    b2.button("Pengolahan", on_click=goto, args=("Pengolahan",), width="stretch")
    b3.button("Cetak Laporan", on_click=goto, args=("Hasil & Laporan",), width="stretch")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("10 nilai V tertinggi")
        t10 = status(rank.head(10), kuota)
        bars = (
            alt.Chart(t10)
            .mark_bar()
            .encode(
                x=alt.X("V:Q", title="Nilai V"),
                y=alt.Y("kode:N", sort=None, title=None),
                color=alt.condition(alt.datum.Status == "Diterima", alt.value(NAVY), alt.value(GREY)),
                tooltip=["Peringkat", "kode", "nama", alt.Tooltip("V:Q", format=".4f"), "Status"],
            )
        )
        cut = t10[t10["Peringkat"] == min(kuota, 10)]["V"].min() if kuota <= 10 else None
        chart = bars
        if cut is not None and not np.isnan(cut):
            rule = alt.Chart(pd.DataFrame({"V": [cut]})).mark_rule(color=AMBER, strokeDash=[5, 4], size=2).encode(x="V:Q")
            chart = bars + rule
        st.altair_chart(chart.properties(height=320), width="stretch")
        st.caption(f"Biru: diterima (peringkat 1-{kuota}). Garis kuning: batas kuota.")
    with right:
        st.subheader("Bobot kriteria (AHP)")
        wdf = pd.DataFrame({"Kriteria": [f"{c} {n}" for c, n in zip(codes, crit["nama"])], "Bobot": res["w"]})
        wc = alt.Chart(wdf).mark_bar(color=NAVY).encode(
            x=alt.X("Bobot:Q"), y=alt.Y("Kriteria:N", sort="-x", title=None, axis=alt.Axis(labelLimit=200)),
            tooltip=["Kriteria", alt.Tooltip("Bobot:Q", format=".4f")],
        )
        st.altair_chart(wc.properties(height=320), width="stretch")

    st.subheader("Sebaran skor V seluruh pendaftar")
    hist = alt.Chart(rank).mark_bar(color=NAVY).encode(alt.X("V:Q", bin=alt.Bin(maxbins=15), title="Nilai V"), y=alt.Y("count()", title="Jumlah pendaftar"))
    st.altair_chart(hist.properties(height=200), width="stretch")

# ================================================================ DATA
elif page == "Data Pendaftar":
    st.title("Data Pendaftar")
    st.caption("Data simulasi (nama rekaan). Skor 1-5 mengikuti sub-kriteria di menu Pengaturan.")
    cc = {c: st.column_config.NumberColumn(f"{c}", min_value=1, max_value=5, step=1, required=True) for c in codes}
    cc["kode"] = st.column_config.TextColumn("Kode", required=True)
    cc["nama"] = st.column_config.TextColumn("Nama", required=True)
    q = st.text_input("Cari nama atau kode")
    edited = st.data_editor(df, column_config=cc, num_rows="dynamic", hide_index=True, key="ed", width="stretch")
    s1, s2, _ = st.columns([1, 1, 4])
    if s1.button("Simpan perubahan", type="primary"):
        e = edited.dropna(subset=["kode", "nama"]).copy()
        if e["kode"].duplicated().any():
            st.error("Kode ada yang kembar. Ubah kode lalu simpan lagi.")
        elif e[codes].isna().any().any() or not e[codes].isin([1, 2, 3, 4, 5]).all().all():
            st.error("Skor harus angka 1 sampai 5.")
        else:
            e[codes] = e[codes].astype(int)
            save_data(e)
            st.success(f"{len(e)} data tersimpan.")
            st.rerun()
    if s2.button("Kembalikan data awal"):
        save_data(default_data())
        st.rerun()
    if q:
        m = df[df["nama"].str.contains(q, case=False, na=False) | df["kode"].str.contains(q, case=False, na=False)]
        st.write(f"Hasil pencarian ({len(m)}):")
        st.dataframe(m, hide_index=True)
    if len(df) < 30:
        st.warning("Ketentuan UAS: minimal 30 alternatif.")

# ================================================================ PENGATURAN
elif page == "Pengaturan":
    st.title("Pengaturan")
    t1, t2 = st.tabs(["Kriteria", "Pembobotan (AHP)"])
    with t1:
        st.caption("Jenis atribut: benefit (makin besar makin baik) atau cost (makin kecil makin baik).")
        ce = st.data_editor(
            crit, hide_index=True, disabled=["kode"], key="ced",
            column_config={"tipe": st.column_config.SelectboxColumn("Jenis", options=["benefit", "cost"], required=True)},
        )
        st.markdown("**Sub-kriteria dan skor (skala 1-5)**")
        se = st.data_editor(pd.DataFrame(cfg["sub"]), hide_index=True, disabled=["Skor"], key="sed")
        k_new = st.number_input("Kuota penerima", 1, max(1, len(df)), kuota)
        if st.button("Simpan kriteria", type="primary"):
            cfg["criteria"] = ce.to_dict("list")
            cfg["sub"] = se.to_dict("list")
            cfg["kuota"] = int(k_new)
            save_config(cfg)
            st.success("Kriteria tersimpan.")
            st.rerun()
    with t2:
        st.caption("Isi seberapa lebih penting kriteria kiri dibanding kanan (skala Saaty). 1 = sama penting, 3 = sedikit lebih, 5 = lebih, 7 = sangat, 9 = mutlak. Pecahan berarti kriteria kanan yang lebih penting.")
        cur = {}
        names = dict(zip(crit["kode"], crit["nama"]))
        for i in range(len(codes)):
            for j in range(i + 1, len(codes)):
                k = f"{codes[i]}-{codes[j]}"
                a, b = st.columns([2, 3])
                a.markdown(f"**{codes[i]} {names[codes[i]]}** vs **{codes[j]} {names[codes[j]]}**")
                cur[k] = b.select_slider(k, options=SAATY, value=cfg["pairs"].get(k, "1"), key=f"p_{k}", label_visibility="collapsed")
        live = ahp(cur, codes)
        m1, m2, m3 = st.columns(3)
        m1.metric("λ max", f"{live['lam']:.4f}")
        m2.metric("CI", f"{live['CI']:.4f}")
        m3.metric("CR", f"{live['CR']:.4f}", "Konsisten" if live["CR"] <= 0.10 else "Perbaiki perbandingan", delta_color="off")
        st.dataframe(pd.DataFrame({"Kriteria": codes, "Bobot": live["w"]}), hide_index=True)
        if live["CR"] > 0.10:
            st.error("CR di atas 0,10. Ubah beberapa perbandingan sampai CR ≤ 0,10, baru simpan.")
        if st.button("Simpan bobot", type="primary", disabled=live["CR"] > 0.10):
            cfg["pairs"] = cur
            save_config(cfg)
            st.success("Bobot tersimpan.")
            st.rerun()

# ================================================================ PENGOLAHAN
elif page == "Pengolahan":
    st.title("Pengolahan")
    if not calc_ok:
        st.error(f"Data belum valid: {calc_err}")
        st.stop()
    ta, tw = st.tabs(["AHP", "Weighted Product"])
    with ta:
        st.markdown("**1. Matriks perbandingan berpasangan**")
        mat = pd.DataFrame(res["A"], index=codes, columns=codes)
        mat.loc["Jumlah"] = res["colsum"]
        st.dataframe(mat.style.format("{:.4f}"))
        st.markdown("**2. Normalisasi (tiap sel dibagi jumlah kolom) dan bobot (rata-rata baris)**")
        nm = pd.DataFrame(res["N"], index=codes, columns=codes)
        nm["Bobot"] = res["w"]
        st.dataframe(nm.style.format("{:.4f}"))
        st.markdown("**3. Uji konsistensi**")
        chk = pd.DataFrame({"A × w": res["Aw"], "(A × w) / w": res["Aw"] / res["w"]}, index=codes)
        st.dataframe(chk.style.format("{:.4f}"))
        st.latex(rf"\lambda_{{max}}={res['lam']:.4f},\quad CI=\frac{{\lambda_{{max}}-n}}{{n-1}}={res['CI']:.4f},\quad CR=\frac{{CI}}{{RI}}=\frac{{{res['CI']:.4f}}}{{{RI[len(codes)]}}}={res['CR']:.4f}")
        if res["CR"] <= 0.10:
            st.success("CR ≤ 0,10: penilaian konsisten, bobot dipakai untuk WP.")
        else:
            st.error("CR > 0,10: perbaiki perbandingan di menu Pengaturan.")
    with tw:
        if res["CR"] > 0.10:
            st.error("WP belum dijalankan karena AHP belum konsisten. Perbaiki bobot di menu Pengaturan.")
            st.stop()
        st.markdown("**1. Bobot dan pangkat** (benefit = +w, cost = −w)")
        ex = pd.DataFrame({"Bobot": res["w"], "Pangkat": [w if t == "benefit" else -w for w, t in zip(res["w"], tipe)]}, index=[f"{c} ({t})" for c, t in zip(codes, tipe)]).T
        st.dataframe(ex.style.format("{:.4f}"))
        st.markdown("**2. Nilai tiap kriteria setelah dipangkatkan**")
        st.dataframe(powers_table(df, res["w"], tipe, codes).style.format("{:.4f}", subset=codes), hide_index=True)
        st.markdown("**3. Vektor S (hasil kali) dan V = S / ΣS**")
        st.latex(rf"\sum S = {rank['S'].sum():.4f}")
        st.dataframe(status(rank, kuota).style.format({"S": "{:.4f}", "V": "{:.4f}"}), hide_index=True)

# ================================================================ HASIL
elif page == "Hasil & Laporan":
    st.title("Hasil & Laporan")
    if not calc_ok or res["CR"] > 0.10:
        st.error("Hasil belum tersedia. Pastikan data valid dan CR ≤ 0,10.")
        st.stop()
    r = status(rank, kuota)
    st.success("Diterima: " + ", ".join(f"{x.kode} ({x.nama})" for x in r[r["Status"] == "Diterima"].itertuples()))
    st.dataframe(
        r.style.format({"S": "{:.4f}", "V": "{:.4f}"}).apply(lambda s: ["background-color:#FBEFD0" if v == "Diterima" else "" for v in s], subset=["Status"]),
        hide_index=True,
    )
    d1, d2, _ = st.columns([1, 1, 3])
    d1.download_button("Unduh PDF", make_pdf(df, crit, res, rank, kuota), "Laporan_Bidikmisi_UNTAN.pdf", "application/pdf", type="primary")
    d2.download_button("Unduh Excel", make_excel(df, crit, res, rank, kuota), "Perhitungan_AHP_WP.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ================================================================ SENSITIVITAS
elif page == "Uji Sensitivitas":
    st.title("Uji Sensitivitas")
    if not calc_ok or res["CR"] > 0.10:
        st.error("Jalankan AHP sampai konsisten dulu.")
        st.stop()
    w0 = res["w"]
    base = status(rank, kuota)
    top0 = set(base[base["Status"] == "Diterima"]["kode"])
    opt = [f"{c} {n}" for c, n in zip(codes, crit["nama"])]
    pick = st.selectbox("Kriteria yang diubah", opt)
    k = opt.index(pick)
    new = st.slider("Bobot baru", 0.01, 0.90, float(round(w0[k], 2)), 0.01)
    w1 = reweight(w0, k, new)
    st.caption("Bobot lain diskalakan proporsional, total tetap 1.")
    wt = pd.DataFrame({"Kriteria": codes, "Bobot awal": w0, "Bobot baru": w1})
    st.dataframe(wt.style.format({"Bobot awal": "{:.4f}", "Bobot baru": "{:.4f}"}), hide_index=True)
    st.write(f"Total bobot baru: **{w1.sum():.4f}**")

    rk1 = status(wp(df, w1, tipe, codes), kuota)
    cmp = base[["kode", "nama", "Peringkat", "Status"]].merge(rk1[["kode", "Peringkat", "V", "Status"]], on="kode", suffixes=(" awal", " baru"))
    cmp["Perubahan"] = cmp["Peringkat awal"] - cmp["Peringkat baru"]
    cmp = cmp.sort_values("Peringkat baru")
    top1 = set(rk1[rk1["Status"] == "Diterima"]["kode"])
    if top1 == top0:
        st.success("Lima penerima tidak berubah.")
    else:
        st.warning(f"Penerima berubah. Keluar: {', '.join(sorted(top0 - top1)) or '-'}. Masuk: {', '.join(sorted(top1 - top0)) or '-'}.")
    st.dataframe(cmp.style.format({"V": "{:.4f}"}), hide_index=True)

    st.subheader("Ringkasan semua kriteria (bobot ±0,10)")
    rows = []
    for i, c in enumerate(codes):
        for d in (-0.10, 0.10):
            nw = w0[i] + d
            if nw <= 0 or nw >= 1:
                continue
            rr = status(wp(df, reweight(w0, i, nw), tipe, codes), kuota)
            s = set(rr[rr["Status"] == "Diterima"]["kode"])
            rows.append({"Kriteria": c, "Perubahan": f"{d:+.2f}", "Bobot baru": round(nw, 4), "Top penerima": ", ".join(rr["kode"].head(kuota)), "Penerima berubah": len(top0 - s)})
    st.dataframe(pd.DataFrame(rows), hide_index=True)
