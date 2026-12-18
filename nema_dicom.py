"""
Analisi NEMA NU 2 (image quality) direttamente dalle immagini DICOM PET.

- Legge solo le immagini PET (Modality = PT) della cartella.
- Trova automaticamente le 6 sfere sulla slice centrale (anello attorno all'inserto polmonare).
- ROI circolari con peso sub-pixel (frazione di area del pixel dentro il cerchio).
- Background: 12 ROI da 37 mm a >= 15 mm dal bordo del fantoccio e dalle sfere,
  su 5 slice (centrale, +-10 mm, +-20 mm) -> 60 ROI per diametro.
  ROI dei diametri minori concentriche a quelle da 37 mm.
"""
import os
import numpy as np
import pydicom
from scipy import ndimage as ndi

DIAMETERS = [37, 28, 22, 17, 13, 10]   # ordine attorno all'anello, dalla piu' grande
SUPERSAMPLE = 10


def load_pet(folder):
    slices = []
    for f in os.listdir(folder):
        path = os.path.join(folder, f)
        try:
            ds = pydicom.dcmread(path)
        except Exception:
            continue
        if ds.get("Modality") != "PT" or "PixelData" not in ds:
            continue
        img = ds.pixel_array.astype(np.float64) * float(ds.RescaleSlope) + float(ds.RescaleIntercept)
        slices.append((float(ds.ImagePositionPatient[2]), img, ds))
    if not slices:
        raise RuntimeError(f"Nessuna immagine PET trovata in {folder}")
    slices.sort(key=lambda t: t[0])
    vol = np.stack([s[1] for s in slices])
    ds0 = slices[0][2]
    ps = float(ds0.PixelSpacing[0])
    dz = abs(slices[1][0] - slices[0][0]) if len(slices) > 1 else float(ds0.SliceThickness)
    return vol, ps, dz, ds0


def roi_weights(shape, cy, cx, radius_px):
    """Peso di ciascun pixel = frazione della sua area dentro il cerchio."""
    h, w = shape
    y0, y1 = max(int(cy - radius_px) - 1, 0), min(int(cy + radius_px) + 2, h)
    x0, x1 = max(int(cx - radius_px) - 1, 0), min(int(cx + radius_px) + 2, w)
    n = SUPERSAMPLE
    off = (np.arange(n) + 0.5) / n - 0.5
    yy = np.arange(y0, y1)[:, None, None, None] + off[None, None, :, None]
    xx = np.arange(x0, x1)[None, :, None, None] + off[None, None, None, :]
    inside = ((yy - cy) ** 2 + (xx - cx) ** 2) <= radius_px ** 2
    wts = np.zeros(shape)
    wts[y0:y1, x0:x1] = inside.mean(axis=(2, 3))
    return wts


def roi_mean(img, cy, cx, diam_mm, ps):
    w = roi_weights(img.shape, cy, cx, diam_mm / 2 / ps)
    return float((w * img).sum() / w.sum())


def slice_at(vol, z):
    """Slice interpolata linearmente a una posizione z (in indici, anche frazionaria)."""
    z0 = int(np.floor(z))
    f = z - z0
    z0 = min(max(z0, 0), vol.shape[0] - 1)
    z1 = min(z0 + 1, vol.shape[0] - 1)
    return vol[z0] * (1 - f) + vol[z1] * f


def find_spheres(vol, ps):
    """Restituisce slice centrale e centri (y, x) delle 6 sfere, ordinate per diametro."""
    sm = ndi.gaussian_filter(vol, 1)
    # slice centrale: quella col massimo della sfera piu' calda (la piu' grande)
    zc = int(np.unravel_index(np.argmax(sm), sm.shape)[0])
    s = sm[zc]
    level = np.median(s[s > 0.2 * s.max()])
    body = ndi.binary_fill_holes(s > 0.3 * level)
    bg_level = np.median(vol[zc][body])
    peaks = np.argwhere((s == ndi.maximum_filter(s, size=5)) & body & (s > 1.15 * bg_level))
    vals = s[tuple(peaks.T)]

    # le 6 sfere stanno su un anello di raggio ~57 mm
    top = peaks[np.argsort(-vals)[:4]].astype(float)
    # centro dell'anello: punto equidistante (57 mm) dai picchi piu' caldi
    r_px = 57.2 / ps
    yy, xx = np.indices(s.shape)
    cost = np.zeros(s.shape)
    for p in top:
        cost += (np.hypot(yy - p[0], xx - p[1]) - r_px) ** 2
    cost[~body] = np.inf
    ring_c = np.array(np.unravel_index(np.argmin(cost), s.shape), dtype=float)

    dist = np.hypot(peaks[:, 0] - ring_c[0], peaks[:, 1] - ring_c[1])
    on_ring = peaks[np.abs(dist - r_px) < 3]
    on_vals = s[tuple(on_ring.T)]
    # un picco per posizione angolare (60 gradi l'una)
    ang = np.degrees(np.arctan2(on_ring[:, 0] - ring_c[0], on_ring[:, 1] - ring_c[1]))
    centers = []
    used = []
    for k in np.argsort(-on_vals):
        if all(abs((ang[k] - a + 180) % 360 - 180) > 30 for a in used):
            used.append(ang[k])
            centers.append(on_ring[k])
        if len(centers) == 6:
            break
    if len(centers) < 6:
        # sfere piccole non visibili: completa l'anello a passi di 60 gradi
        a0 = used[0]
        for step in range(1, 6):
            a = a0 + 60 * step
            if all(abs((a - u + 180) % 360 - 180) > 30 for u in used):
                used.append(a)
                centers.append(ring_c + r_px * np.array([np.sin(np.radians(a)), np.cos(np.radians(a))]))
    centers = np.array(centers, dtype=float)
    ang = np.array(used)

    # la sfera piu' grande e' quella col picco massimo; le altre seguono in ordine
    # angolare decrescente di diametro (verso scelto: quello con valori decrescenti)
    order0 = int(np.argmax([s[int(round(c[0])), int(round(c[1]))] for c in centers]))
    rel = (ang - ang[order0]) % 360
    cw = np.argsort(rel)
    ccw = np.r_[cw[0], cw[1:][::-1]]
    def score(seq):
        v = [s[int(round(centers[i][0])), int(round(centers[i][1]))] for i in seq]
        return sum(np.diff(v) < 0)
    seq = cw if score(cw) >= score(ccw) else ccw

    # affinamento sub-pixel: centro che massimizza la media nella ROI
    refined = {}
    for i, d in zip(seq, DIAMETERS):
        cy, cx = centers[i]
        best = (-np.inf, cy, cx)
        for dy in np.arange(-1.5, 1.51, 0.25):
            for dx in np.arange(-1.5, 1.51, 0.25):
                m = roi_mean(vol[zc], cy + dy, cx + dx, d, ps)
                if m > best[0]:
                    best = (m, cy + dy, cx + dx)
        refined[d] = (best[1], best[2])
    return zc, refined, ring_c, body


def place_background_rois(body, spheres, ring_c, ps, n=12, edge_mm=15.0):
    """12 centri ROI da 37 mm: >= 15 mm dal bordo e >= 15 mm dalle sfere."""
    r = 37 / 2 / ps
    edge_dist = ndi.distance_transform_edt(body)            # in pixel
    # edge_mm: distanza tra il bordo della ROI e il bordo del fantoccio (NEMA: 15 mm)
    ok = edge_dist >= (edge_mm / ps + r)
    yy, xx = np.indices(body.shape)
    for d, (cy, cx) in spheres.items():
        ok &= np.hypot(yy - cy, xx - cx) >= (d / 2 / ps + 15 / ps + r)
    # inserto polmonare (diametro 51 mm) al centro dell'anello
    ok &= np.hypot(yy - ring_c[0], xx - ring_c[1]) >= (25.5 / ps + 15 / ps + r)
    cand = np.argwhere(ok).astype(float)
    if len(cand) == 0:
        raise RuntimeError("Nessuna posizione valida per le ROI di background")
    # privilegio i punti vicini al bordo consentito (periferia), poi distribuzione uniforme
    lim = edge_dist[ok]
    cand = cand[lim <= lim.min() + 1.0]
    c0 = cand.mean(0)
    ang = np.arctan2(cand[:, 0] - c0[0], cand[:, 1] - c0[1])
    # 12 punti il piu' possibile distanziati tra loro (farthest point sampling)
    # partendo dal punto piu' vicino a ciascuna direzione angolare
    centers = [cand[np.argmin(np.abs(ang - np.pi / n))]]
    dmin = np.hypot(*(cand - centers[0]).T)
    while len(centers) < n:
        k = int(np.argmax(dmin))
        centers.append(cand[k])
        dmin = np.minimum(dmin, np.hypot(*(cand - cand[k]).T))
    return [tuple(c) for c in centers]


_CACHE = {}


def _load_cached(folder):
    """Volume e sfere restano in memoria: cambiando solo le ROI di fondo il calcolo e' rapido."""
    files = sorted(os.listdir(folder))
    key = (os.path.abspath(folder), tuple(files),
           max((os.path.getmtime(os.path.join(folder, f)) for f in files), default=0))
    if _CACHE.get("key") != key:
        vol, ps, dz, ds0 = load_pet(folder)
        _CACHE.clear()
        _CACHE.update(key=key, data=(vol, ps, dz, ds0, find_spheres(vol, ps)))
    return _CACHE["data"]


def analyse(folder, edge_mm=15.0):
    vol, ps, dz, ds0, (zc, spheres, ring_c, body) = _load_cached(folder)
    bg_centers = place_background_rois(body, spheres, ring_c, ps, edge_mm=edge_mm)

    hot = {d: roi_mean(vol[zc], cy, cx, d, ps) for d, (cy, cx) in spheres.items()}

    # NU 2-2007 §7.4.1: slice centrale e slice "il piu' vicino possibile" a +-1 cm e +-2 cm
    # (slice reali, nessuna interpolazione; a parita' di distanza si sceglie quella piu' esterna)
    bg_slices = [zc]
    for off_mm in (10, 20):
        k = int(np.floor(off_mm / dz + 0.5))
        bg_slices += [zc - k, zc + k]
    if min(bg_slices) < 0 or max(bg_slices) >= vol.shape[0]:
        raise RuntimeError("Le slice a +-2 cm dal centro sfere escono dal volume")

    bg = {d: [] for d in DIAMETERS}
    for z in bg_slices:
        for (cy, cx) in bg_centers:
            for d in DIAMETERS:
                bg[d].append(roi_mean(vol[z], cy, cx, d, ps))

    # NU 2-2007 §7.4.2: ROI da 30 mm sull'inserto polmonare e 12 ROI da 30 mm nel fondo,
    # su ogni slice in cui il fantoccio e' presente
    lung = []
    cb37 = np.mean(bg[37])
    for z in range(vol.shape[0]):
        bgz = np.array([roi_mean(vol[z], cy, cx, 30, ps) for (cy, cx) in bg_centers])
        if bgz.min() < 0.5 * cb37:          # slice fuori dal fantoccio o al bordo
            continue
        c_lung = roi_mean(vol[z], ring_c[0], ring_c[1], 30, ps)
        lung.append({"slice": z, "C_lung": c_lung, "C_B": bgz.mean(),
                     "dC_lung": c_lung / bgz.mean() * 100})

    return {
        "volume": vol, "pixel_spacing": ps, "slice_spacing": dz, "central_slice": zc,
        "bg_slices": bg_slices, "spheres": spheres, "bg_centers": bg_centers,
        "lung_center": tuple(ring_c), "hot_means": hot,
        "bg_roi_means": {d: np.array(v) for d, v in bg.items()},
        "lung": lung, "units": ds0.get("Units", ""),
        "meta": dicom_meta(ds0, vol, dz), "edge_mm": edge_mm,
    }



COLORS = {37: "red", 28: "orange", 22: "yellow", 17: "lime", 13: "cyan", 10: "magenta"}
LUNG_COLOR = "deepskyblue"


def dicom_meta(ds, vol, dz):
    """Parametri di acquisizione e ricostruzione richiesti da NU 2-2007 §7.5 (b, c)."""
    def g(k, default="n.d."):
        v = ds.get(k)
        if v is None or v == "":
            return default
        return v

    def fmt_date(d):
        d = str(d)
        return f"{d[6:8]}/{d[4:6]}/{d[0:4]}" if len(d) == 8 else d

    def fmt_time(t):
        t = str(t)
        return f"{t[0:2]}:{t[2:4]}:{t[4:6]}" if len(t) >= 6 else t

    dur = ds.get("ActualFrameDuration")
    rp = ds.get("RadiopharmaceuticalInformationSequence")
    rp = rp[0] if rp else {}
    dose = rp.get("RadionuclideTotalDose") if rp else None
    corr = ds.get("CorrectedImage")
    return {
        "Sistema": f"{g('Manufacturer')} {g('ManufacturerModelName')}",
        "Software": " ".join(map(str, ds.get("SoftwareVersions") or [])) or "n.d.",
        "Serie": g("SeriesDescription"),
        "Data acquisizione": fmt_date(g("AcquisitionDate")),
        "Ora acquisizione": fmt_time(g("AcquisitionTime")),
        "Radiofarmaco": g("Radiopharmaceutical") if not rp else rp.get("Radiopharmaceutical", "n.d."),
        "Attività registrata (MBq)": f"{float(dose) / 1e6:.1f}" if dose else "n.d.",
        "Ora attività": fmt_time(rp.get("RadiopharmaceuticalStartTime", "")) if rp else "n.d.",
        "Durata emissione per lettino (s)": f"{float(dur) / 1000:.0f}" if dur else "n.d.",
        "Algoritmo di ricostruzione": g("ReconstructionMethod"),
        "Filtro / kernel": g("ConvolutionKernel"),
        "Correzioni applicate": ", ".join(corr) if corr else "n.d.",
        "Correzione attenuazione": g("AttenuationCorrectionMethod"),
        "Correzione scatter": g("ScatterCorrectionMethod"),
        "Correzione random": g("RandomsCorrectionMethod"),
        "Correzione decadimento": g("DecayCorrection"),
        "Matrice": f"{vol.shape[2]} × {vol.shape[1]} × {vol.shape[0]}",
        "Dimensione pixel (mm)": " × ".join(f"{float(v):g}" for v in ds.PixelSpacing),
        "Spessore / passo slice (mm)": f"{float(g('SliceThickness', 0)):g} / {dz:g}",
        "Diametro ricostruzione (mm)": g("ReconstructionDiameter"),
        "Unità immagine": g("Units"),
    }


def save_images(res, outdir):
    """Immagini richieste da NU 2-2007 §7.5 (f) e immagini delle ROI."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle
    from pathlib import Path
    outdir = Path(outdir)
    vol, ps, dz, zc = res["volume"], res["pixel_spacing"], res["slice_spacing"], res["central_slice"]
    img = vol[zc]
    ly, lx = res["lung_center"]
    paths = {}

    def lung_patch(ax, label=True):
        ax.add_patch(Circle((lx, ly), 30 / 2 / ps, fill=False, color=LUNG_COLOR, lw=1.5, ls="--",
                            label="Polmone 30 mm" if label else None))

    # 1) slice trasversale centrale con ROI delle sfere + inserto polmonare
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.imshow(img, cmap="gray")
    for d, (cy, cx) in res["spheres"].items():
        ax.add_patch(Circle((cx, cy), d / 2 / ps, fill=False, color=COLORS[d], lw=1.5, label=f"{d} mm"))
    lung_patch(ax)
    ax.set_title(f"Trasversale – ROI sfere (slice {zc})")
    ax.legend(loc="upper right", fontsize=7)
    fig.tight_layout(); p = outdir / "ROI_target.png"; fig.savefig(p, dpi=110); plt.close(fig)
    paths["target"] = p

    # 2) slice trasversale centrale con le 12 ROI di fondo concentriche + polmone
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.imshow(img, cmap="gray")
    for i, (cy, cx) in enumerate(res["bg_centers"]):
        for d in DIAMETERS:
            ax.add_patch(Circle((cx, cy), d / 2 / ps, fill=False, color=COLORS[d], lw=0.8,
                                label=f"{d} mm" if i == 0 else None))
        ax.text(cx, cy, str(i + 1), color="white", fontsize=6, ha="center", va="center")
    lung_patch(ax)
    ax.set_title(f"Trasversale – 12 ROI fondo + polmone (slice {zc})")
    ax.legend(loc="upper right", fontsize=7)
    fig.tight_layout(); p = outdir / "ROI_background.png"; fig.savefig(p, dpi=110); plt.close(fig)
    paths["background"] = p

    # 3) coronale passante per il centro della sfera da 17 mm, con le 5 slice del fondo
    cy17, cx17 = res["spheres"][17]
    cor = vol[:, int(round(cy17)), :]
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.imshow(cor, cmap="gray", aspect=dz / ps, origin="upper")
    for z in res["bg_slices"]:
        ax.axhline(z, color="orange" if z != zc else "red", lw=0.8, ls="-" if z == zc else ":")
    from matplotlib.patches import Ellipse
    ax.add_patch(Ellipse((cx17, zc), 17 / ps, 17 / dz, fill=False, color=COLORS[17], lw=1.5))
    ax.set_title("Coronale – centro sfera 17 mm")
    ax.set_xlabel("colonna (px)"); ax.set_ylabel("slice")
    fig.tight_layout(); p = outdir / "Coronale_17mm.png"; fig.savefig(p, dpi=110); plt.close(fig)
    paths["coronal"] = p
    return paths
