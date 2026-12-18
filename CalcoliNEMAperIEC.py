"""
Report NEMA NU 2 §7 (Image Quality) sul fantoccio IEC, calcolato direttamente
dalle immagini DICOM PET. Struttura del report secondo §7.5, senza riferimenti
del costruttore. In fondo una tabella separata di confronto con Philips.

Avvio: RunIECAnalysis.bat -> si apre il browser. Da li' si sceglie la cartella
DICOM, si inseriscono i dati di riempimento e si premono "Calcola" e
"Copia come immagine". Il cursore sposta le ROI di fondo rispetto al bordo.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import nema_dicom

# ============================================================
# IMPOSTAZIONI
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DICOM_FOLDER = r"D:\IEC_PET_CT_PHILIPS"
OUTPUT_DIR = BASE_DIR / "Report"

TRUE_ACTIVITY_RATIO = 4

# NU 2 §7.4.1: ROI di fondo a 15 mm dal bordo del fantoccio
NEMA_BG_EDGE_MM = 15
EDGE_MIN_MM, EDGE_MAX_MM = -10, 20

# NU 2 §7.3.3: le sfere da 28 e 37 mm sono riempite d'acqua (cold).
NEMA_COLD_DIAMETERS = {28, 37}

# ---- Solo per la tabella di confronto Philips (non usati nel report NEMA) ----
PHILIPS_CR_STATE = {10: 34, 13: 57, 17: 64, 22: 73, 28: 71, 37: 74}     # prova di stato
PHILIPS_CR_TOL = {10: 26, 13: 40, 17: 50, 22: 60, 28: 68, 37: 70}       # tolleranza
PHILIPS_VAR_STATE = {10: 7.9, 13: 6.4, 17: 5.1, 22: 4.0, 28: 3.3, 37: 2.9}
# Valori mostrati dal software Philips "Image Quality: Contrast and Variability
# NEMA-NU2(2012)" (foto PXL_20261217_143043638.MP.jpg). 28 e 37 trattate come cold.
PHILIPS_SW_CONTRAST = {10: 32.83, 13: 44.28, 17: 71.46, 22: 72.86, 28: -255.67, 37: -254.46}
PHILIPS_SW_VARIABILITY = {10: 26.30, 13: 24.48, 17: 23.34, 22: 22.52, 28: 22.61, 37: 23.19}
PHILIPS_SW_COLD = {28, 37}

# ============================================================
# CALCOLI (NU 2 §7.4)
# ============================================================

def compute_background(res):
    """C_B,j, SD_j (K-1) e N_j per ogni diametro, sulle 60 ROI di background."""
    rows = []
    for d in sorted(res["bg_roi_means"]):
        m = res["bg_roi_means"][d]
        B, sd = m.mean(), m.std(ddof=1)
        rows.append({"d": d, "K": len(m), "B": B, "SD": sd, "N": sd / B * 100})
    return pd.DataFrame(rows).set_index("d")


def compute_q(res, bg, ratio, cold):
    """Q_H,j o Q_C,j per ogni sfera."""
    q = {}
    for d in sorted(res["hot_means"]):
        ch_cb = res["hot_means"][d] / bg.loc[d, "B"]
        q[d] = (1 - ch_cb) * 100 if d in cold else (ch_cb - 1) / (ratio - 1) * 100
    return q


def compute_nema_table(res, bg, q, cold):
    """Tabella risultati §7.5 (d): contrasto e variabilita' per ogni sfera."""
    rows = []
    for d in sorted(q):
        rows.append({
            "Diametro sfera (mm)": d,
            "Tipo": "cold" if d in cold else "hot",
            "C (media ROI sfera)": round(res["hot_means"][d], 1),
            "C_B (media 60 ROI)": round(bg.loc[d, "B"], 1),
            "Contrasto Q (%)": round(q[d], 1),
            "SD (60 ROI)": round(bg.loc[d, "SD"], 1),
            "Variabilità N (%)": round(bg.loc[d, "N"], 2),
        })
    return pd.DataFrame(rows)


def compute_philips_tables(res, bg, ratio):
    """Confronto con Philips: stessa convenzione del software Philips (28 e 37 cold)."""
    contrast, variab = [], []
    for d in sorted(PHILIPS_SW_CONTRAST):
        contrast.append({
            "Diametro (mm)": d,
            "Tipo (convenzione Philips)": "cold" if d in PHILIPS_SW_COLD else "hot",
            "Philips prova di stato": PHILIPS_CR_STATE[d],
            "Philips tolleranza": PHILIPS_CR_TOL[d],
            "Misurato": PHILIPS_SW_CONTRAST[d],
        })
        variab.append({
            "Diametro (mm)": d,
            "Philips prova di stato": PHILIPS_VAR_STATE[d],
            "Misurato": PHILIPS_SW_VARIABILITY[d],
        })
    return pd.DataFrame(contrast), pd.DataFrame(variab)


def compute_lung_table(res):
    df = pd.DataFrame(res["lung"])
    return pd.DataFrame({
        "Slice": df["slice"],
        "C_lung (ROI 30 mm)": df["C_lung"].round(1),
        "C_B (12 ROI 30 mm)": df["C_B"].round(1),
        "ΔC_lung (%)": df["dC_lung"].round(2),
    })


def compute_positions_table(res):
    rows = []
    for d in sorted(res["hot_means"]):
        cy, cx = res["spheres"][d]
        rows.append({"ROI": f"Sfera {d} mm", "Centro (riga, colonna) px": f"{cy:.2f}, {cx:.2f}",
                     "Slice": res["central_slice"]})
    ly, lx = res["lung_center"]
    rows.append({"ROI": "Polmone (30 mm)", "Centro (riga, colonna) px": f"{ly:.2f}, {lx:.2f}",
                 "Slice": "tutte"})
    for i, (cy, cx) in enumerate(res["bg_centers"]):
        rows.append({"ROI": f"Fondo {i + 1} (37 mm)", "Centro (riga, colonna) px": f"{cy:.2f}, {cx:.2f}",
                     "Slice": ", ".join(map(str, res["bg_slices"]))})
    return pd.DataFrame(rows)

# ============================================================
# REPORT HTML
# ============================================================

CSS = """
body{max-width:900px;margin:0 auto 20px auto}
#toolbar{font:13px Arial,sans-serif;background:#f4f4f4;border:1px solid #bbb;border-top:0;
 padding:8px 10px;margin-bottom:10px}
#toolbar .row{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin-bottom:6px}
#toolbar input[type=number]{width:70px}
#toolbar input[type=range]{width:220px;vertical-align:middle}
#toolbar button{font-size:13px;padding:4px 10px;cursor:pointer}
#toolbar button.main{font-weight:bold}
#status{font-size:12px;color:#555;min-height:14px}
#report{font-family:Arial,sans-serif;color:#222;background:#fff;padding:10px}
h1{color:#1a4a7a} h2{margin-top:28px;border-bottom:1px solid #ccc;padding-bottom:3px}
.imgs{display:flex;gap:12px} .imgs figure{margin:0;flex:1} .imgs img{width:100%;border:1px solid #bbb}
.imgs figcaption{font-size:12px;color:#444}
table{border-collapse:collapse;width:100%;margin:10px 0}
th,td{border:1px solid #999;padding:4px 7px;text-align:center;font-size:13px}
th{background:#eee}
table.kv td:first-child{text-align:left;background:#f6f6f6;width:45%}
table.kv td:last-child{text-align:left}
.formula{font-family:'Times New Roman',serif;font-size:17px;margin:6px 0}
.info{font-size:13px;color:#444} .warn{background:#fff4d6;border:1px solid #e0c060;padding:6px 10px;font-size:13px}
.philips{margin-top:40px;border-top:3px double #999;padding-top:6px}
"""

TOOLBAR = """
<div id="toolbar">
 <div class="row">
  <label>Cartella DICOM
   <input id="folderinput" type="text" value="__FOLDER__" style="width:420px"></label>
  <button onclick="browseFolder()">Sfoglia…</button>
  <button id="runbtn" onclick="runCalc()" class="main">Calcola</button>
  <button id="copybtn" onclick="copyReportImage()">Copia come immagine</button>
 </div>
 <div class="row">
  <label>Rapporto a<sub>H</sub>/a<sub>B</sub>
   <input id="ratioinput" type="number" step="0.01" min="1.01" value="__RATIO__"></label>
  <label>Conc. fondo (kBq/mL) <input id="bgconc" type="number" step="0.01"></label>
  <label>Dose raccomandata (MBq) <input id="recdose" type="number" step="1"></label>
  <label>Tempo trasmissione (s) <input id="txtime" type="number" step="1"></label>
  <label>Passo lettino (cm) <input id="axstep" type="number" step="0.1"></label>
  <label>Distanza simulata (cm) <input id="axdist" type="number" step="1" value="100"></label>
  <label><input id="coldinput" type="checkbox"> Sfere 28 e 37 mm cold (NEMA)</label>
 </div>
 <div class="row">
  <label>ROI fondo dal bordo:
   <input id="edgemm" type="range" min="__EMIN__" max="__EMAX__" step="1" value="__EDGE__" list="edgeticks"
    oninput="showEdge()" onchange="runCalc()">
   <datalist id="edgeticks"><option value="__NEMA__"></option></datalist>
   <b id="edgeval"></b></label>
  <button onclick="setEdge(__NEMA__)">Riporta a NEMA (15 mm)</button>
 </div>
 <div id="status"></div>
</div>
"""

PAGE_JS = """
<script>
function showEdge() {
  const e = parseInt(document.getElementById('edgemm').value);
  const lab = document.getElementById('edgeval');
  lab.textContent = e + ' mm' + (e === __NEMA__ ? ' (NEMA)' : ' – non conforme NEMA');
  lab.style.color = e === __NEMA__ ? '#1a7a1a' : '#b05000';
}
function setEdge(v) { document.getElementById('edgemm').value = v; showEdge(); runCalc(); }
showEdge();

async function browseFolder() {
  const status = document.getElementById('status');
  status.textContent = 'Seleziona la cartella nella finestra che si è aperta…';
  try {
    const res = await fetch('/browse');
    const data = await res.json();
    if (data.folder) document.getElementById('folderinput').value = data.folder;
    status.textContent = '';
  } catch (e) { status.textContent = 'Server non raggiungibile. Avvia RunIECAnalysis.bat.'; }
}

let busy = false;
async function runCalc() {
  if (busy) return;
  const status = document.getElementById('status');
  const v = id => document.getElementById(id).value.trim();
  const r = parseFloat(v('ratioinput'));
  if (!(r > 1)) { status.textContent = 'Il rapporto deve essere maggiore di 1.'; return; }
  if (!v('folderinput')) { status.textContent = 'Indica la cartella DICOM.'; return; }
  busy = true;
  status.textContent = 'Calcolo in corso…';
  try {
    const q = new URLSearchParams({
      ratio: r, folder: v('folderinput'),
      cold: document.getElementById('coldinput').checked ? 1 : 0,
      bgconc: v('bgconc'), recdose: v('recdose'), txtime: v('txtime'),
      axstep: v('axstep'), axdist: v('axdist'), edge: v('edgemm')});
    const res = await fetch('/run?' + q.toString());
    const data = await res.json();
    if (data.error) { status.textContent = 'Errore: ' + data.error; return; }
    document.getElementById('report').innerHTML = data.html;
    status.textContent = 'Fatto. Report ed Excel salvati in: ' + data.outdir;
  } catch (e) {
    status.textContent = 'Server non raggiungibile. Avvia RunIECAnalysis.bat.';
  } finally { busy = false; }
}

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

EMPTY_REPORT = ("<p style='color:#555;margin-top:60px'>Scegli la cartella DICOM, inserisci i dati "
                "di riempimento e premi <b>Calcola</b>.</p>")


def _esc(s):
    import html
    return html.escape(str(s))


def _img_tag(path, alt):
    import base64
    if not Path(path).exists():
        return f"<p><i>Immagine non trovata: {_esc(path)}</i></p>"
    data = base64.b64encode(Path(path).read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}" alt="{_esc(alt)}">'


def _table_html(df):
    head = "".join(f"<th>{_esc(c)}</th>" for c in df.columns)
    body = "".join("<tr>" + "".join(f"<td>{'' if pd.isna(v) else _esc(v)}</td>" for v in r) + "</tr>"
                   for _, r in df.iterrows())
    return f"<table><tr>{head}</tr>{body}</table>"


def _kv_html(d):
    rows = "".join(f"<tr><td>{_esc(k)}</td><td>{_esc(v)}</td></tr>" for k, v in d.items())
    return f'<table class="kv">{rows}</table>'


def _lung_html(df, ncol=3):
    """Tabella ΔC_lung compatta su piu' colonne affiancate."""
    rows = df.to_dict("records")
    per = int(np.ceil(len(rows) / ncol))
    head = "".join("<th>Slice</th><th>C_lung</th><th>C_B</th><th>ΔC_lung (%)</th>" for _ in range(ncol))
    body = ""
    for i in range(per):
        tds = ""
        for c in range(ncol):
            k = c * per + i
            if k < len(rows):
                r = rows[k]
                tds += (f"<td>{r['Slice']}</td><td>{r['C_lung (ROI 30 mm)']}</td>"
                        f"<td>{r['C_B (12 ROI 30 mm)']}</td><td>{r['ΔC_lung (%)']}</td>")
            else:
                tds += "<td></td>" * 4
        body += f"<tr>{tds}</tr>"
    return f"<table><tr>{head}</tr>{body}</table>"


def _fmt_opt(v, unit=""):
    return f"{v:g}{unit}" if v is not None else "non inserito"


def build_report_body(tables, params, folder, res, imgs, cold):
    meta = res["meta"]
    edge = res["edge_mm"]
    lung_mean = tables["lung"]["ΔC_lung (%)"].mean()

    filling = {
        "Concentrazione di attività nel fondo": _fmt_opt(params["bgconc"], " kBq/mL"),
        "Rapporto a_H / a_B (sfere hot)": f"{params['ratio']:g} : 1",
        "Sfere cold (acqua)": "28 e 37 mm" if cold else "nessuna (tutte le sfere hot)",
        "Dose raccomandata dal costruttore per total body": _fmt_opt(params["recdose"], " MBq"),
        "Radiofarmaco (DICOM)": meta["Radiofarmaco"],
        "Attività registrata (DICOM)": f"{meta['Attività registrata (MBq)']} MBq alle {meta['Ora attività']}",
    }
    tte = 60 * 60 / params["axdist"] * params["axstep"] if params["axstep"] and params["axdist"] else None
    acq = {
        "Data / ora acquisizione": f"{meta['Data acquisizione']} {meta['Ora acquisizione']}",
        "Tempo di emissione per lettino": f"{meta['Durata emissione per lettino (s)']} s",
        "Tempo di trasmissione": _fmt_opt(params["txtime"], " s"),
        "Passo assiale del lettino": _fmt_opt(params["axstep"], " cm"),
        "Distanza assiale totale simulata": _fmt_opt(params["axdist"], " cm"),
        "T_T,E previsto da NEMA (60 min / dist × passo)": f"{tte:.0f} s" if tte else "n.d.",
    }
    recon = {k: meta[k] for k in (
        "Sistema", "Software", "Serie", "Algoritmo di ricostruzione", "Filtro / kernel",
        "Correzioni applicate", "Correzione attenuazione", "Correzione scatter",
        "Correzione random", "Correzione decadimento", "Matrice", "Dimensione pixel (mm)",
        "Spessore / passo slice (mm)", "Diametro ricostruzione (mm)", "Unità immagine")}

    warn = ""
    if not cold:
        warn += ('<p class="warn">Protocollo NEMA §7.3.3: le sfere da 28 e 37 mm devono essere '
                 'riempite d\'acqua (cold) e il rapporto hot deve essere 4 e 8. In questa analisi tutte '
                 'le sfere sono trattate come hot.</p>')
    if edge != NEMA_BG_EDGE_MM:
        warn += (f'<p class="warn">ROI di fondo a {edge:g} mm dal bordo del fantoccio: NON conforme a '
                 f'NEMA §7.4.1 (15 mm). Risultati solo per verifica.</p>')

    return f"""
<h1>Qualità dell'immagine – NEMA NU 2 §7 (fantoccio IEC)</h1>
<p class="info">Cartella: {_esc(folder)}<br>
Slice centrale sfere: {res['central_slice']} · slice del fondo: {', '.join(map(str, res['bg_slices']))}
({res['slice_spacing']:g} mm tra slice) · ROI di fondo a {edge:g} mm dal bordo</p>
{warn}

<h2>a) Riempimento del fantoccio</h2>
{_kv_html(filling)}

<h2>b) Parametri di acquisizione</h2>
{_kv_html(acq)}

<h2>c) Ricostruzione</h2>
{_kv_html(recon)}

<h2>d) Contrasto e variabilità del fondo</h2>
{_table_html(tables['nema'])}
<p class="info">Q<sub>H,j</sub> = ((C<sub>H,j</sub>/C<sub>B,j</sub>) − 1)/(a<sub>H</sub>/a<sub>B</sub> − 1) × 100 % ·
Q<sub>C,j</sub> = (1 − C<sub>C,j</sub>/C<sub>B,j</sub>) × 100 % ·
N<sub>j</sub> = SD<sub>j</sub>/C<sub>B,j</sub> × 100 %, SD<sub>j</sub> con K − 1, K = 60.<br>
ROI circolari di diametro uguale al diametro interno della sfera, con pixel parziali; 12 ROI di fondo
da 37 mm a {edge:g} mm dal bordo e ad almeno 15 mm dalle sfere, ROI minori concentriche, su 5 slice
(centrale, ±1 cm, ±2 cm).</p>

<h2>e) Accuratezza delle correzioni di attenuazione e scatter</h2>
<div class="formula">ΔC<sub>lung,i</sub> = C<sub>lung,i</sub> / C<sub>B,i</sub> × 100 % &nbsp;·&nbsp;
media su tutte le slice = <b>{lung_mean:.2f} %</b></div>
<p class="info">ROI da 30 mm centrata sull'inserto polmonare; C<sub>B,i</sub> = media delle 12 ROI da
30 mm nelle posizioni del fondo, sulla stessa slice.</p>
{_lung_html(tables['lung'])}

<h2>f) Immagini</h2>
<div class="imgs">
<figure>{_img_tag(imgs['target'], 'Trasversale sfere')}<figcaption>Trasversale per il centro delle
sfere: ROI sfere e ROI polmone (tratteggio blu)</figcaption></figure>
<figure>{_img_tag(imgs['background'], 'ROI fondo')}<figcaption>12 ROI di fondo concentriche (10–37 mm)
e ROI polmone</figcaption></figure>
<figure>{_img_tag(imgs['coronal'], 'Coronale')}<figcaption>Coronale per il centro della sfera da
17 mm; linee: slice centrale (rossa) e slice del fondo</figcaption></figure>
</div>

<h2>Posizione delle ROI</h2>
{_table_html(tables['positions'])}

<div class="philips">
<h2>Allegato – Confronto con Philips (non fa parte del report NEMA)</h2>
<p class="info">"Misurato": valori del software Philips "Image Quality: Contrast and Variability
NEMA-NU2(2012)". Il software Philips tratta le sfere 28 e 37 mm come cold.</p>
<h3>Contrasto (%)</h3>
{_table_html(tables['philips_contrast'])}
<h3>Variabilità del fondo (%)</h3>
{_table_html(tables['philips_variability'])}
</div>
"""


def build_page(body, ratio, folder, edge_mm=NEMA_BG_EDGE_MM):
    rep = {"__RATIO__": f"{ratio:g}", "__FOLDER__": _esc(folder), "__EDGE__": f"{edge_mm:g}",
           "__EMIN__": str(EDGE_MIN_MM), "__EMAX__": str(EDGE_MAX_MM), "__NEMA__": str(NEMA_BG_EDGE_MM)}
    toolbar, js = TOOLBAR, PAGE_JS
    for k, v in rep.items():
        toolbar, js = toolbar.replace(k, v), js.replace(k, v)
    return f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">
<title>Report IEC NEMA</title><style>{CSS}</style></head><body>
{toolbar}
<div id="report">{body}</div>
{js}
</body></html>"""

# ============================================================
# MAIN
# ============================================================

def run_iec_analysis(folder=DEFAULT_DICOM_FOLDER, ratio=TRUE_ACTIVITY_RATIO, cold_nema=False,
                     bgconc=None, recdose=None, txtime=None, axstep=None, axdist=100,
                     edge_mm=NEMA_BG_EDGE_MM):
    """Legge i DICOM, individua le ROI, calcola e salva Excel, HTML e immagini."""
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f"cartella non trovata: {folder}")
    cold = NEMA_COLD_DIAMETERS if cold_nema else set()
    params = {"ratio": ratio, "bgconc": bgconc, "recdose": recdose, "txtime": txtime,
              "axstep": axstep, "axdist": axdist}

    res = nema_dicom.analyse(str(folder), edge_mm=edge_mm)
    bg = compute_background(res)
    q = compute_q(res, bg, ratio, cold)
    ph_c, ph_v = compute_philips_tables(res, bg, ratio)
    tables = {
        "nema": compute_nema_table(res, bg, q, cold),
        "lung": compute_lung_table(res),
        "positions": compute_positions_table(res),
        "philips_contrast": ph_c,
        "philips_variability": ph_v,
    }

    outdir = OUTPUT_DIR / folder.name
    outdir.mkdir(parents=True, exist_ok=True)
    imgs = nema_dicom.save_images(res, outdir)

    lung_xls = tables["lung"].astype(object)
    lung_xls.loc[len(lung_xls)] = ["Media", "", "", round(tables["lung"]["ΔC_lung (%)"].mean(), 2)]
    with pd.ExcelWriter(outdir / "IEC_NEMA_Report.xlsx") as writer:
        tables["nema"].to_excel(writer, sheet_name="NEMA_Q_N", index=False)
        lung_xls.to_excel(writer, sheet_name="LUNG", index=False)
        pd.DataFrame(list(res["meta"].items()) + [("ROI fondo dal bordo (mm)", edge_mm)],
                     columns=["Parametro", "Valore"]).to_excel(writer, sheet_name="ACQUISIZIONE", index=False)
        tables["positions"].to_excel(writer, sheet_name="ROI_POSIZIONI", index=False)
        pd.DataFrame({d: v for d, v in res["bg_roi_means"].items()}).to_excel(
            writer, sheet_name="ROI_BACKGROUND_60", index_label="ROI")
        ph_c.to_excel(writer, sheet_name="PHILIPS_CONTRASTO", index=False)
        ph_v.to_excel(writer, sheet_name="PHILIPS_VARIABILITY", index=False)

    body = build_report_body(tables, params, folder, res, imgs, cold)
    (outdir / "IEC_NEMA_Report.html").write_text(build_page(body, ratio, folder, edge_mm),
                                                 encoding="utf-8")
    return body, outdir


def _pick_folder(initial):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    folder = filedialog.askdirectory(initialdir=initial, title="Cartella DICOM PET")
    root.destroy()
    return folder.replace("/", "\\") if folder else ""


def _opt_float(q, key):
    v = q.get(key, [""])[0].strip().replace(",", ".")
    if not v:
        return None
    x = float(v)
    if x <= 0:
        raise ValueError(f"{key}: il valore deve essere positivo")
    return x


def _edge_param(q):
    v = q.get("edge", [""])[0].strip()
    if not v:
        return NEMA_BG_EDGE_MM
    x = float(v)
    if not EDGE_MIN_MM <= x <= EDGE_MAX_MM:
        raise ValueError(f"distanza ROI fondo dal bordo: tra {EDGE_MIN_MM} e {EDGE_MAX_MM} mm")
    return x


def serve(port=8765):
    """Interfaccia nel browser (solo su questo PC)."""
    import threading
    import webbrowser
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse, parse_qs

    lock = threading.Lock()     # un calcolo alla volta (cache e file condivisi)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, ctype, payload):
            data = payload.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlparse(self.path)
            q = parse_qs(url.query)
            if url.path == "/":
                self._send(200, "text/html",
                           build_page(EMPTY_REPORT, TRUE_ACTIVITY_RATIO, DEFAULT_DICOM_FOLDER))
            elif url.path == "/browse":
                self._send(200, "application/json",
                           json.dumps({"folder": _pick_folder(DEFAULT_DICOM_FOLDER)}))
            elif url.path == "/run":
                try:
                    ratio = _opt_float(q, "ratio")
                    if ratio is None or not ratio > 1:
                        raise ValueError("il rapporto deve essere maggiore di 1")
                    with lock:
                        body, outdir = run_iec_analysis(
                            q.get("folder", [DEFAULT_DICOM_FOLDER])[0], ratio,
                            q.get("cold", ["0"])[0] == "1",
                            _opt_float(q, "bgconc"), _opt_float(q, "recdose"), _opt_float(q, "txtime"),
                            _opt_float(q, "axstep"), _opt_float(q, "axdist"), _edge_param(q))
                    out = {"html": body, "outdir": str(outdir)}
                except PermissionError:
                    out = {"error": "impossibile scrivere l'Excel: chiudilo e riprova"}
                except Exception as e:
                    out = {"error": str(e)}
                self._send(200, "application/json", json.dumps(out))
            else:
                self._send(404, "text/plain", "Not found")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Interfaccia attiva su {url}  (chiudi questa finestra per terminare)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nChiuso.")


if __name__ == "__main__":
    serve()
