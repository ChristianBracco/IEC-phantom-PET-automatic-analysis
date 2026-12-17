import pandas as pd
import numpy as np
from pathlib import Path

# ============================================================
# PATH
# ============================================================

HOT_FILE = Path(r"D:\IECAnalysisPyhton\FolderPrefix\outputMetaTargets.xlsx")
BG_FILE  = Path(r"D:\IECAnalysisPyhton\PET_OF_A10_T5\outputMetaTargets.xlsx")
# Pixel delle 12 ROI di background (37 mm), una per foglio T1..T12
BG_ROI_FILE = Path(r"D:\IECAnalysisPyhton\PET_OF_A10_T5\outputTargetROIs.xlsx")

OUTPUT_FILE = Path(r"D:\IECAnalysisPyhton\IEC_NEMA_Report.xlsx")

PIXEL_SPACING = 4  # mm
TRUE_ACTIVITY_RATIO = 3.73

PHILIPS_VARIABILITY_REF = {
    10: 7.9,
    13: 6.4,
    17: 5.1,
    22: 4.0,
    28: 3.3,
    37: 2.9,
}
SPHERE_DIAMETER_MAP = {
    "B1": 37,
    "B2": 28,
    "B3": 22,
    "B4": 17,
    "B5": 13,
    "B6": 10,
}

# Accettazione Philips Contrast Recovery (%) per diametro
PHILIPS_CR_REF = {10: 26, 13: 40, 17: 50, 22: 60, 28: 68, 37: 70}
# Contrast Recovery (%) misurato da Philips in Prova di Stato
PHILIPS_CR_STATE = {10: 34, 13: 57, 17: 64, 22: 73, 28: 71, 37: 74}

# Diametri delle sfere riempite "cold" in questa acquisizione (qui: nessuna,
# tutte le sfere hanno attivita' maggiore del fondo).
COLD_DIAMETERS = set()

# ============================================================
# LOAD
# ============================================================

def load_hot():
    """
    NEMA: media nella ROI 2D della slice centrale di ogni sfera
    (non la media sull'intero volume 3D, che include le slice periferiche
    dove la sfera e' piccola e c'e' piu' partial volume).
    Slice centrale = quella con raggio massimo; a parita' di raggio, la piu'
    vicina alla slice del background.
    """
    slices = pd.read_excel(HOT_FILE, sheet_name="Meta data per slice")
    bg_slice = pd.read_excel(BG_FILE, sheet_name="Meta data per slice")["Slice NR"].median()
    rows = []
    for idx, g in slices.groupby("Sphere"):
        g = g.assign(_d=(g["Slice NR"] - bg_slice).abs())
        top = g.sort_values(["Radius [mm]", "_d"], ascending=[False, True]).iloc[0]
        rows.append({
            "Sphere": f"B{int(idx) + 1}",
            "Mean": top["Mean"],
            "Slice NR": top["Slice NR"],
            "Radius [mm]": top["Radius [mm]"],
            "Nr Pixels": top["Nr Pixels"],
        })
    return pd.DataFrame(rows)

# ============================================================
# BACKGROUND (NEMA), PER DIAMETRO
# ============================================================

def compute_background_by_diameter():
    """
    Le 12 ROI di background da 37 mm sono salvate pixel per pixel
    (griglia 9x9 centrata sul centro della ROI). Le ROI per gli altri
    diametri sono concentriche a quelle da 37 mm, come richiede NEMA.

    Per ogni diametro j:
      C_B,j   = media delle medie delle ROI
      SD_B,j  = deviazione standard (K-1) delle medie delle ROI
      N_j     = SD_B,j / C_B,j * 100
    """
    sheets = pd.read_excel(BG_ROI_FILE, sheet_name=None, index_col=0)
    diameters = sorted(PHILIPS_VARIABILITY_REF)

    means = {d: [] for d in diameters}
    for grid in sheets.values():
        values = grid.to_numpy(dtype=float)
        cy, cx = values.shape[0] // 2, values.shape[1] // 2
        yy, xx = np.indices(values.shape)
        dist_px = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        for d in diameters:
            radius_px = d / 2 / PIXEL_SPACING
            roi = values[(dist_px <= radius_px) & ~np.isnan(values)]
            means[d].append(roi.mean())

    rows = []
    for d in diameters:
        m = np.array(means[d])
        B = m.mean()
        sd = m.std(ddof=1)
        rows.append({
            "Diametro sfera (mm)": d,
            "Nr ROI": len(m),
            "Background Mean": B,
            "Background Std": sd,
            "Variabilita (%)": sd / B * 100,
        })
    return pd.DataFrame(rows).set_index("Diametro sfera (mm)", drop=False)

# ============================================================
# CONTRAST NEMA
# ============================================================

def compute_contrast_nema(hot_df, bg_by_d, true_ratio):
    out = hot_df.copy()
    diam = out["Sphere"].map(SPHERE_DIAMETER_MAP)
    B = diam.map(bg_by_d["Background Mean"])
    out["Diameter"] = diam
    out["Contrast_Raw"] = (out["Mean"] - B) / B
    out["Contrast_Recovery_%"] = (out["Contrast_Raw"] / (true_ratio - 1)) * 100
    out["Q_cold_%"] = (1 - out["Mean"] / B) * 100
    return out[["Sphere", "Diameter", "Mean", "Contrast_Recovery_%", "Q_cold_%"]]


def _sphere_label(diameter):
    return f"Sfera Ø {diameter} mm {'cold' if diameter in COLD_DIAMETERS else 'hot'}"


def compute_contrast_table(contrast_df):
    rows = []
    for _, r in contrast_df.iterrows():
        d = int(r["Diameter"])
        misura = r["Q_cold_%"] if d in COLD_DIAMETERS else r["Contrast_Recovery_%"]
        tol = PHILIPS_CR_REF[d]
        rows.append({
            "_d": d,
            "Sfera": _sphere_label(d),
            "Misura Philips Prova di Stato": PHILIPS_CR_STATE[d],
            "Misura": round(misura, 1),
            "Tolleranza Philips": tol,
            "Giudizio": "ok" if misura >= tol else "fail",
        })
    df = pd.DataFrame(rows).sort_values("_d").drop(columns="_d")
    return df.reset_index(drop=True)

# ============================================================
# VARIABILITY NEMA
# ============================================================

def compute_variability_table(bg_by_d):
    rows = []
    for d, r in bg_by_d.iterrows():
        ref = PHILIPS_VARIABILITY_REF[d]
        meas = r["Variabilita (%)"]
        var_pct = (meas - ref) / ref * 100
        rows.append({
            "Sfera": _sphere_label(d),
            "Misura Philips Prova di Stato": ref,
            "Misura": round(meas, 2),
            "Var %": f"{round(var_pct)}%",
            "Giudizio [10 % PVS]": "ok" if abs(var_pct) <= 10 else "fail",
        })
    return pd.DataFrame(rows)


def compute_background_table(bg_by_d):
    out = bg_by_d.sort_index(ascending=False).copy()
    out["Giudizio"] = np.where(out["Variabilita (%)"] <= 10, "PASS", "FAIL")
    return pd.DataFrame({
        "Diametro sfera (mm)": out["Diametro sfera (mm)"],
        "Background Mean": out["Background Mean"].round(1),
        "Background Std": out["Background Std"].round(1),
        "Variabilità (%)": out["Variabilita (%)"].round(1),
        "Giudizio": out["Giudizio"],
    }).reset_index(drop=True)

# ============================================================
# REPORT HTML
# ============================================================

REPORT_HTML = Path(r"D:\IECAnalysisPyhton\IEC_NEMA_Report.html")
IMG_TARGET = Path(r"D:\IECAnalysisPyhton\FolderPrefix\output_images\slice_40.png")
IMG_BG = Path(r"D:\IECAnalysisPyhton\PET_OF_A10_T5\TARGET_output_images\slice_40_TARGET.png")

CSS = """
body{max-width:900px;margin:20px auto}
#report{font-family:Arial,sans-serif;color:#222;background:#fff;padding:10px}
h1{color:#1a4a7a} h2{margin-top:28px}
.imgs{display:flex;gap:20px} .imgs figure{margin:0;flex:1} .imgs img{width:100%;border:1px solid #bbb}
table{border-collapse:collapse;width:100%;margin:10px 0}
th,td{border:1px solid #999;padding:5px 8px;text-align:center;font-size:14px}
th{background:#eee} tr.ok td{background:#c8f0c8} tr.fail td{background:#f5c6c6}
.formula{font-family:'Times New Roman',serif;font-size:17px;margin:6px 0}
"""


COPY_BUTTON = """
<button id="copybtn" onclick="copyReportImage()"
 style="position:fixed;top:10px;right:10px;padding:8px 14px;font-size:14px;cursor:pointer">
 Copia come immagine</button>
"""

COPY_JS = """
<script>
async function copyReportImage() {
  const btn = document.getElementById('copybtn');
  const el = document.getElementById('report');
  const w = el.offsetWidth, h = el.offsetHeight, scale = 2;
  const css = document.querySelector('style').textContent;
  const xml = new XMLSerializer().serializeToString(el);
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h + '">' +
    '<foreignObject width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml">' +
    '<style>' + css + '</style>' + xml + '</div></foreignObject></svg>';
  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  try {
    await new Promise((ok, ko) => { img.onload = ok; img.onerror = ko; });
    const canvas = document.createElement('canvas');
    canvas.width = w * scale; canvas.height = h * scale;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.scale(scale, scale); ctx.drawImage(img, 0, 0);
    const blob = await new Promise(r => canvas.toBlob(r, 'image/png'));
    try {
      await navigator.clipboard.write([new ClipboardItem({'image/png': blob})]);
      btn.textContent = 'Copiato negli appunti!';
    } catch (e) {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = 'IEC_NEMA_Report.png'; a.click();
      btn.textContent = 'Appunti non disponibili: salvato come PNG';
    }
  } catch (e) {
    btn.textContent = 'Errore: ' + e;
  }
  setTimeout(() => btn.textContent = 'Copia come immagine', 3000);
}
</script>
"""


def _img_tag(path, alt):
    import base64
    if not path.exists():
        return f"<p><i>Immagine non trovata: {path}</i></p>"
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}" alt="{alt}">'


def _table_html(df):
    head = "".join(f"<th>{c}</th>" for c in df.columns)
    body = ""
    for _, r in df.iterrows():
        g = str(r.iloc[-1]).lower()
        cls = ' class="ok"' if g in ("ok", "pass") else ' class="fail"' if g in ("fail",) else ""
        cells = "".join(f"<td>{'' if pd.isna(v) else v}</td>" for v in r)
        body += f"<tr{cls}>{cells}</tr>"
    return f"<table><tr>{head}</tr>{body}</table>"


def write_html_report(contrast_table_df, variability_table_df, background_table_df):
    html = f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">
<title>Report IEC NEMA</title><style>{CSS}</style></head><body>
{COPY_BUTTON}
<div id="report">
<h1>Qualità dell'immagine – NEMA NU 2-2018</h1>

<h2>Immagini di riferimento – ROI NEMA 2018</h2>
<div class="imgs">
<figure><b>Target (sfere IEC)</b>{_img_tag(IMG_TARGET, "Target")}</figure>
<figure><b>Background</b>{_img_tag(IMG_BG, "Background")}</figure>
</div>

<h2>Formule utilizzate (NEMA NU 2-2018)</h2>
<h3>Contrast Recovery – sfere HOT</h3>
<div class="formula">Q<sub>H,j</sub> = ((C<sub>H,j</sub> / C<sub>B,j</sub>) − 1) / (a<sub>H</sub> / a<sub>B</sub> − 1) × 100 %</div>
<ul><li>C<sub>H,j</sub>: conteggi medi nella ROI della sfera j</li>
<li>C<sub>B,j</sub>: conteggi medi delle ROI di background per il diametro j</li>
<li>a<sub>H</sub> / a<sub>B</sub>: rapporto reale di attività (IEC phantom = 4)</li></ul>
<h3>Background Variability</h3>
<div class="formula">N<sub>j</sub> = SD<sub>B,j</sub> / C<sub>B,j</sub> × 100 %</div>
<ul><li>SD<sub>B,j</sub>: deviazione standard (K−1) dei valori medi delle ROI di background di diametro j</li>
<li>C<sub>B,j</sub>: valore medio delle ROI di background di diametro j</li>
<li>Le ROI dei diametri minori sono concentriche alle 12 ROI da 37 mm</li>
<li>Accettazione: ≤ 10 %</li></ul>

<h2>Contrasto</h2>
{_table_html(contrast_table_df)}

<h2>Variabilità per sfera</h2>
{_table_html(variability_table_df)}

<h2>Variabilità del Background – NEMA NU 2-2018</h2>
{_table_html(background_table_df)}
</div>
{COPY_JS}
</body></html>"""
    REPORT_HTML.write_text(html, encoding="utf-8")


# ============================================================
# MAIN
# ============================================================

def run_iec_analysis():

    hot_df = load_hot()
    bg_by_d = compute_background_by_diameter()

    contrast_df = compute_contrast_nema(hot_df, bg_by_d, TRUE_ACTIVITY_RATIO)
    contrast_table_df = compute_contrast_table(contrast_df)
    variability_table_df = compute_variability_table(bg_by_d)
    background_table_df = compute_background_table(bg_by_d)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUTPUT_FILE) as writer:
        contrast_table_df.to_excel(writer, sheet_name="CONTRASTO", index=False)
        variability_table_df.to_excel(writer, sheet_name="VARIABILITY", index=False)
        background_table_df.to_excel(writer, sheet_name="BACKGROUND", index=False)

    write_html_report(contrast_table_df, variability_table_df, background_table_df)

    print("\nAnalisi IEC / NEMA completata")
    print(f"Report HTML: {REPORT_HTML}")
    print(f"Output: {OUTPUT_FILE}")

# ============================================================
# EXEC
# ============================================================

if __name__ == "__main__":
    run_iec_analysis()
