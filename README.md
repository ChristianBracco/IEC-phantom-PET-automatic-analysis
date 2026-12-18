

# IEC Phantom Image Quality Analysis (NEMA NU 2)

Python tools for the PET image quality test with the IEC body phantom, following
NEMA NU 2 §7 (2007; the method for these metrics is unchanged in NU 2-2012 and 2018).

This repository supports the research paper:

> "Effect of data-driven motion correction for respiratory movement on lesion detectability in PET-CT: a phantom study"
>
> Submitted to European Journal of Nuclear Medicine and Molecular Imaging – Physics (EJNMMI Physics)

## What it does

The main tool reads a PET DICOM series of the IEC phantom, places all regions of interest
automatically and produces a report structured as NEMA NU 2 §7.5 requires:

- **Contrast** for each sphere: Q_H,j for hot spheres and Q_C,j for cold spheres.
- **Background variability** N_j for each sphere diameter, from 60 background ROIs.
- **Accuracy of attenuation and scatter corrections** ΔC_lung for each slice, and its mean.
- **Acquisition and reconstruction parameters** read from the DICOM header.
- **Images**: transverse slice with sphere and lung ROIs, background ROIs, and a coronal slice
  through the 17 mm sphere.

Results are saved as an HTML report, an Excel workbook and PNG images.

## Method

| Step | Implementation |
|---|---|
| Input | PET images only (Modality = PT); CT and other files in the folder are ignored |
| Central slice | Slice with the maximum of the hottest sphere |
| Spheres | Found automatically on the 57.2 mm ring; diameters assigned by position; centres refined in 1 mm steps |
| Sphere ROIs | Circular, diameter equal to the sphere inner diameter, with partial-pixel weighting |
| Background ROIs | 12 × 37 mm ROIs, 15 mm from the phantom edge and at least 15 mm from the spheres; smaller ROIs concentric |
| Background slices | Central slice and the real slices nearest to ±1 cm and ±2 cm (K = 60 ROIs per size) |
| Lung ROI | 30 mm ROI on the lung insert, compared with 12 × 30 mm background ROIs on each slice |

Formulas (NEMA NU 2 §7.4):

```
Q_H,j = (C_H,j / C_B,j − 1) / (a_H / a_B − 1) × 100 %
Q_C,j = (1 − C_C,j / C_B,j) × 100 %
N_j   = SD_j / C_B,j × 100 %,   SD_j = sqrt( Σ_k (C_B,j,k − C_B,j)² / (K − 1) ),  K = 60
ΔC_lung,i = C_lung,i / C_B,i × 100 %
```

Contrast and variability are ratios, so the image unit (counts, Bq/mL or SUV) does not affect them.

## Repository content

| File | Purpose |
|---|---|
| `RunIECAnalysis.bat` | Starts the analysis interface (Windows) |
| `CalcoliNEMAperIEC.py` | Calculations, HTML/Excel report and local web interface |
| `nema_dicom.py` | DICOM loading, automatic ROI placement, ROI statistics, images |
| `Target_sphere_midpoint.py` | Original interactive tool: manual selection of sphere midpoints |
| `background_sphere.py` | Original interactive tool: manual selection of a background region |
| `backGround12CircularROI.py` | Original tool for 12 circular background ROIs |
| `README target spheres.md`, `README background sphere.md` | Documentation of the original interactive tools |

## Requirements

- Python 3.9 or later
- Packages: `numpy`, `pandas`, `pydicom`, `scipy`, `matplotlib`, `openpyxl`
- `tkinter` (included with Python on Windows) for the folder dialog
- `Pillow` only for the original interactive tools

```bash
pip install numpy pandas pydicom scipy matplotlib openpyxl pillow
```

## Usage

1. Export the PET series of the IEC phantom as DICOM into one folder.
2. Run `RunIECAnalysis.bat` (or `python CalcoliNEMAperIEC.py`). A browser page opens at
   `http://127.0.0.1:8765/`. The interface is reachable only from the local computer.
   Keep the console window open while working.
3. In the toolbar at the top of the page:
   - choose the DICOM folder (**Sfoglia…**);
   - enter the real activity ratio a_H/a_B measured with the dose calibrator;
   - optionally enter background concentration, recommended dose, transmission time,
     bed step and simulated axial distance (they appear in the report);
   - tick "Sfere 28 e 37 mm cold" if those spheres were filled with water, as NEMA requires.
4. Press **Calcola**. Check the ROI images in section f) of the report.
5. **Copia come immagine** copies the report to the clipboard as a PNG image.

Output files are written to `Report/<DICOM folder name>/`:
`IEC_NEMA_Report.html`, `IEC_NEMA_Report.xlsx` and the ROI images.

The default DICOM folder and activity ratio are set at the top of `CalcoliNEMAperIEC.py`
(`DEFAULT_DICOM_FOLDER`, `TRUE_ACTIVITY_RATIO`).

### Background ROI distance slider

The slider "ROI fondo dal bordo" moves the background ROIs from −10 mm (partly outside the
phantom) to +20 mm from the phantom edge. NEMA requires 15 mm, the default. Any other value is
flagged in the report as not NEMA compliant. The slider is meant only to study how ROI
placement changes the results, for example when comparing with vendor software.

### Vendor comparison

The report ends with a separate appendix with the vendor (Philips) reference values and the
values measured by the vendor software. These values are entered in `CalcoliNEMAperIEC.py`
(`PHILIPS_*` constants) and are not used in the NEMA calculations.

## Phantom preparation and acquisition (summary of NEMA NU 2 §7.3)

- Background: 5.3 kBq/mL at the start of the scan (or lower, in proportion to the
  manufacturer's recommended whole-body dose).
- Spheres 10, 13, 17 and 22 mm: 4 and 8 times the background concentration.
- Spheres 28 and 37 mm: water only (cold).
- Sphere centres in the central slice of the axial field of view, 17 mm sphere on the
  horizontal axis.
- 70 cm scatter phantom with line source at the head end, touching the IEC phantom.
- Scan time per bed position: 60 min / 100 cm × bed step; three replicate scans recommended.
- Clinical whole-body reconstruction with all corrections applied.

## Limitations

- One series is analysed at a time. NEMA asks for both activity ratios (4:1 and 8:1) and,
  with replicate scans, the mean and SD over replicates.
- Automatic ROI placement assumes the standard IEC sphere insert. Always check the ROI images.
- Sphere and background ROIs use the same image slice spacing as the reconstruction; with
  4 mm slices the "±1 cm" slices are at ±12 mm.

## Citation

If you use these tools in your research, please cite our paper (citation details will be added
upon publication).

## License

This project is licensed under the terms in the [LICENSE](LICENSE) file.

## Contact

For questions about the tools or the paper, contact the repository maintainers or the paper's
corresponding author.
