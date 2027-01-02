"""Package the Qt Windows build as a ZIP and optionally an Inno Setup installer."""
import argparse
import hashlib
from importlib.metadata import distributions
from pathlib import Path
import shutil
import subprocess
import sys

from analisi._version import VERSION
from analisi.windows_release import INSTALLER_APP_ID, windows_asset_name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", type=Path, help="Path to ISCC.exe for building the installer")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    bundle = root / "dist" / "Trama"
    if not (bundle / "Trama.exe").is_file():
        raise SystemExit("Build Trama.exe first.")
    for launcher in ("Trama - Tk.cmd", "Trama - Qt.cmd"):
        (bundle / launcher).unlink(missing_ok=True)
    shutil.copy2(root / "README.md", bundle / "README.md")
    shutil.copy2(root / "LICENSE", bundle / "LICENSE.txt")
    shutil.copy2(root / "LICENSE", bundle / "LICENSE")
    for name in ("README.en.md", "THIRD_PARTY_NOTICES.md", "AGENTS.md"):
        shutil.copy2(root / name, bundle / name)
    current_release_notes = f"release-{int(VERSION.split('.')[1]):03d}.md"
    for name in (current_release_notes, "features.md", "getting-started.md", "compatibility.md", "development.md", "legal.md",
                 "competing-risks.md", "fine-gray.md", "fine-gray.it.md", "cox-intervals.md", "cox-intervals.it.md", "time-dependent-roc.md", "time-dependent-roc.it.md", "cox-validation.md", "cox-validation.it.md", "time-dependent-auc-comparison.md",
                 "time-dependent-auc-comparison.it.md", "kmeans-algorithms.md", "kmeans-new-observations.md", "kmeans-new-observations.en.md",
                 "grouped-row-labels.md", "grouped-row-labels.en.md", "text-info.md",
                 "independent-roc-curves.md", "ancova-090.md",
                 "ancova-estesa.md", "ancova-estesa.en.md",
                 "grouped-distributions.md", "grouped-series-styles.md", "qt-migration.md", "qt-canvas-095.md", "qt-gallery.md",
                 "project-tabs-qt.md", "qt-batch-export.md", "qt-graph-style-presets.md", "qt-report.md", "worksheet-join.md", "qt-recovery.md", "qt-analysis-templates.md",
                 "qt-excel-workbook.md", "worksheet-number-format.md", "worksheet-conditional-formatting.md",
                 "worksheet-conditional-formatting.en.md", "repeat-analysis.md",
                 "xy-region-selection.md", "friedman-paired-permutations.md", "friedman-paired-permutations.it.md",
                 "cramer-von-mises.md", "cramer-von-mises.it.md", "pitman-morgan.md", "pitman-morgan.it.md",
                 "process-capability.md", "process-capability.it.md", "enet-logit.md", "enet-logit.en.md",
                 "ternary-plot.md", "ternary-plot.en.md", "marginal-scatter.md", "marginal-scatter.en.md",
                 "dumbbell-plot.md", "dumbbell-plot.en.md", "elastic-net.md", "elastic-net.en.md",
                 "stratified-tables.md", "stratified-tables.it.md", "huber-regression.md", "huber-regression.en.md",
                 "worksheet-rows-and-series.md", "summary-twoway-anova.md", "text-format.md", "linked-tables.md",
                 "release-127.md", "release-126.md", "release-125.md", "release-124.md", "release-123.md", "release-122.md", "release-121.md", "release-120.md", "release-119.md", "release-118.md", "cell-search.md", "worksheet-row-filters.md",
                 "worksheet-filter-values.md", "worksheet-filter-values.en.md",
                 "scatter-matrix.md", "missing-data-patterns.md", "missing-data-patterns.en.md", "covariate-anova.md", "partial-correlation.md",
                 "release-117.md", "coefficient-links.md", "weighted-logrank.md",
                 "release-116.md", "replicate-lack-of-fit.md",
                 "release-115.md", "release-114.md", "release-113.md", "release-112.md", "source-link.md", "source-link-xlsx.md", "source-link-batch.md",
                 "source-link-batch.it.md", "passing-bablok.md", "validation-passing-bablok.md",
                 "rank-graphs.md", "release-111.md", "release-110.md", "release-109-1.md", "release-109.md", "release-108.md",
                 "release-107.md", "worksheet-sort-rows.md", "worksheet-sort-rows.it.md", "deming-paired.md",
                 "validation-deming-paired.md",
                 "cluster-silhouette-092.md", "paired-proportions.md", "paired-nominal.md", "paired-nominal.it.md", "cochran-q.md", "cochran-q.it.md", "power-from-summary.md", "mcnemar-power.md",
                 "qt-batch-figure-styles.md", "ecdf-graph.md", "ecdf-graph.en.md", "interaction-plot.md", "raincloud-plot.md",
                 "yuen-trimmed-means.md", "brunner-munzel.md", "mood-median.md",
                 "jonckheere-terpstra.md", "jonckheere-terpstra.it.md",
                 "rosner-esd.md", "rosner-esd.it.md",
                 "page-ordered-repeated.md", "page-ordered-repeated.it.md",
                 "skillings-mack.md", "skillings-mack.it.md",
                 "quade.md", "quade.it.md", "cochran-armitage-exact.md", "cochran-armitage-exact.it.md", "van-elteren.md", "van-elteren.it.md", "lepage.md", "lepage.it.md", "ansari-bradley.md", "ansari-bradley.it.md", "anderson-darling-campioni.md", "anderson-darling-campioni.it.md", "alluvial-plot.md", "alluvial-plot.en.md",
                 "pareto-plot.md", "parallel-coordinates.md", "parallel-coordinates.en.md",
                 "waterfall-plot.md", "waterfall-plot.en.md", "ridgeline-plot.md", "ridgeline-plot.en.md",
                 "set-intersections.md", "set-intersections.en.md", "calendar-heatmap.md", "calendar-heatmap.en.md",
                 "tolerance-intervals-093.md", "weibull-aft.md", "ordinal-logit.md", "ordinal-brant.md", "ordinal-brant.en.md", "multinomial-logit.md", "multinomial-validation.md", "multinomial-validation.it.md", "firth-logit.md",
                 "quantile-regression.md", "quantile-regression.en.md", "pls-regression.md", "pls-regression.en.md", "ridge-regression.md", "ridge-regression.en.md", "ridge-logit.md", "ridge-logit.en.md",
                 "canonical-correlation.md", "canonical-correlation.en.md",
                 "ols-model-comparison.md",
                 "restricted-mean-survival.md", "cohen-kappa.md", "fleiss-kappa.md", "fleiss-kappa.it.md", "krippendorff-alpha.md", "krippendorff-alpha.it.md", "lin-ccc.md", "lin-ccc.it.md", "sign-test.md", "sign-test.it.md", "control-charts.md", "control-charts.it.md", "gage-rr.md", "gage-rr.it.md", "pivot-table.md", "pivot-table.it.md", "manova.md", "manova.it.md", "factor-analysis.md", "factor-analysis.it.md", "mean-permutation-test.md", "xy-mixed-series.md",
                 "survival-simultaneous-bands.md", "linked-axes.md",
                 "mann-kendall.md", "mann-kendall.it.md", "xy-error-bands.md", "xy-error-bands.en.md", "project-search.md", "project-search.en.md", "replicate-traces.md", "replicate-traces.en.md",
                 "point-style.md", "xy-point-explorer.md", "observation-labels.md", "anova-marginal-means.md", "release-106.md", "release-105.md", "release-104.md", "release-103.md", "release-102.md", "release-101.md", "release-100.md", "release-099.md", "release-098.md", "release-097.md", "release-094.md",
                 "release-093.md", "validation-093.md",
                 "release-092.md", "validation-092.md", "release-091.md", "validation-091.md",
                 "pca-regression-087.md", "release-090.md", "validation-090.md",
                 "release-089.md", "validation-089.md", "release-088.md", "validation-088.md",
                 "release-087.md", "validation-087.md",
                 "pca-reports.md", "pca-supplementary.md", "pca-supplementary.en.md", "release-086.md", "validation-086.md",
                 "release-085.md", "validation-085.md",
                 "formula-windows.md", "distribution-formulas.md", "formula-dependencies.md", "formula-dependencies.en.md",
                 "plot-insets.md", "plot-insets.en.md", "confidence-ellipses.md",
                 "cluster-contour-styles.md", "cluster-contour-styles.en.md",
                 "dendrogram-branch-explorer.md", "dendrogram-branch-explorer.en.md",
                 "anova-terms-083.md", "anova-ss-types.md", "anova-planned-contrasts.md", "rm-anova-sphericity.md", "kmeans-stability.md",
                 "curve-pipeline.md", "area-under-curve-uncertainty.md", "deming-multiseries-093.md",
                 "exact-binomial.md", "repeated-measures-correlation.md",
                 "reml-covarianze.md", "reml-covarianze.en.md", "meta-analysis.md", "meta-subgroups.md", "meta-subgroups.en.md", "meta-cumulative.md", "meta-cumulative.en.md", "meta-regression.md", "cox-exact-ties.md", "cox-fit-diagnostics.md",
                 "cox-ph-test.md", "cox-strata.md", "nb2-regression.md", "hurdle-count.md", "hurdle-count.en.md", "distance-correlation.md", "distance-correlation.it.md", "permanova.md", "permanova.it.md", "pcoa-permdisp.md", "pcoa-permdisp.it.md",
                 "kmedoids-pam.md", "kmedoids-pam.it.md", "permanova-factorial.md", "permanova-factorial.it.md", "anova-hc3.md", "anova-hc3.it.md",
                 "logistic-validation.md", "bland-altman-repeated.md", "icc.md", "precision-recall.md", "reshape-long-wide.md",
                 "release-084.md", "validation-084.md", "hierarchical-style-081.md", "release-083.md", "validation-083.md",
                 "conditional-equations-081.md", "graph-legends.md", "graph-legends.en.md",
                 "axis-guides-preview.md", "axis-guides-preview.en.md",
                 "wilcoxon-walsh.md", "wilcoxon-walsh.it.md", "special-cells.md", "special-cells.en.md",
                 "series-drawing-order.md", "series-drawing-order.en.md", "hodges-lehmann.md", "hodges-lehmann.it.md", "lda.md", "lda.en.md", "qda.md", "qda.en.md",
                 "rda.md", "rda.en.md", "theil-sen.md", "theil-sen.en.md", "batch-preview.md", "batch-preview.en.md",
                 "duplicate-rows.md", "duplicate-rows.en.md",
                 "release-082.md", "validation-082.md",
                 "release-081.md", "validation-081.md", "experiment-families.md", "variance-ratio-079.md",
                 "release-080.md", "validation-080.md", "hierarchical-import.md", "leaf-ordering.md",
                 "release-079.md", "validation-079.md", "analysis-chains.md",
                 "release-078.md", "validation-078.md", "fdr-control.md", "axis-guides.md", "axis-breaks.md",
                 "release-077.md", "validation-077.md", "release-076.md", "validation-076.md", "startup-screen.md", "release-075.md", "validation-075.md", "release-074.md", "validation-074.md", "release-history.md", "release-071.md", "release-072.md", "release-073.md", "validation-073.md", "interface-themes.md", "summary-unequal-anova.md", "validation-tost-086.md", "linear-point-estimates.md",
                 "nonlinear-parameter-intervals.md", "custom-parameter-profiles.md", "global-custom-parameter-profiles.md", "global-custom-070.md", "lognormal-tests-070.md", "equivalence-tost-071.md", "pca-selection-070.md",
                 "weighted-multiple-regression-070.md", "anova-diagnostics-070.md", "variance-assumptions-070.md", "fligner-killeen.md", "fligner-killeen.it.md",
                 "heatmap-colors-072.md", "robust-curve-073.md", "reference-normalization.md",
                 "nonlinear-inverse-intervals-073.md", "pade-calibration.md", "heatmap-layout.md", "correlation-details.md", "spearman-exact-extended.md", "lognormality.md", "summary-anova.md", "qq-panels.md", "lognormal-anova.md", "summary-ttest.md"):
        (bundle / "docs").mkdir(exist_ok=True)
        if (root / "docs" / name).is_file():
            shutil.copy2(root / "docs" / name, bundle / "docs" / name)
    shutil.copytree(root / "assets" / "brand", bundle / "assets" / "brand", dirs_exist_ok=True)
    for name in ("trama.svg", "trama.png", "trama.ico"):
        shutil.copy2(root / "assets" / name, bundle / "assets" / name)
    for name in ("coverage.md", "mixed-global.md", "candidate-062.md", "validation-062.json", "drawing-063.md", "drawing-064.md", "drawing-065.md", "editor-066-status.md", "context-067.md", "drawing-clipboard-068.md", "pattern-color-069.md", "arrangement-070.md", "movement-071.md", "global-custom-070.md"):
        source = root / "docs" / name
        if source.is_file():
            (bundle / "docs").mkdir(exist_ok=True)
            shutil.copy2(source, bundle / "docs" / name)
    shutil.rmtree(bundle / "docs" / "media", ignore_errors=True)
    # Product media only. Raw extracted resources and historical imported
    # drawings are research evidence, not approved redistribution assets.
    for folder in ("axis-guides-preview", "agreement-and-competing-risks", "kmeans-algorithms", "workflows-093", "kmeans-stability-096", "hartigan-wong-092", "pca-import-091", "pca-regression-090", "pca-regression-087", "pca-overlays-089", "categorical-scatter-088", "pca-reports-087", "anova-ellipses-085", "anova-terms-083", "anova-ss-types", "rm-sphericity", "hierarchical-style-084", "conditional-hierarchical", "graph-legends", "experiment-families", "variance-ratio-079", "hierarchical-import", "analysis-chains", "fdr-axis", "startup", "custom-parameter-profiles", "global-custom-parameter-profiles", "nonlinear-parameter-intervals", "homepage", "interface-themes", "summary-unequal-anova", "linear-point-estimates", "pca-selection-070",
                   "anova-diagnostics-070", "variance-assumptions-070", "reference-normalization",
                   "logistic-validation-096", "cox-fit-diagnostics", "cox-intervals", "anova-marginal-means", "text-format", "linked-tables",
                   "source-link", "homepage-112", "worksheet-titles", "cluster-contour-styles", "dendrogram-branch-explorer",
                   "text-info", "series-drawing-order"):
        source = root / "docs" / "media" / folder
        if source.is_dir():
            shutil.copytree(source, bundle / "docs" / "media" / folder, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.txt", "*.log"))
    robust_image = root / "docs" / "media" / "robust-curve-073.png"
    if robust_image.is_file():
        (bundle / "docs" / "media").mkdir(exist_ok=True)
        shutil.copy2(robust_image, bundle / "docs" / "media" / robust_image.name)
    analysis_media = (
        "xy-error-bands/it-light-1024x768-dialog.png", "xy-error-bands/en-light-1600x1000-inspector.png",
        "project-search/it-light-1024x768.png", "project-search/en-light-1600x1000.png",
        "cluster-silhouette-092/dialog-en.png", "cluster-silhouette-092/linked-dialog-en.png",
        "cluster-silhouette-092/linked-graph-en.png", "cluster-silhouette-092/options-it.png",
        "cluster-silhouette-092/graph-en.png", "cluster-silhouette-092/results-en.png",
        "object-appearance-066.png", "object-position-066.png",
        "worksheet-statistics-086/windows-086-moving-statistics.png",
        "worksheet-statistics-086/windows-086-kmeans-consensus.png",
        "grouped-series-title-it.png", "grouped-fill-patterns-it.png", "grouped-scope-it.png", "grouped-scope-en.png",
        "source-link-xlsx/importa-foglio-it.png", "source-link-xlsx/foglio-rinominato-it.png",
        "deming-paired-en-note.png", "deming-paired-it-note.png", "deming-paired-it-error.png",
        "deming-paired-en-result.png", "deming-paired-en-note-150.png",
        "passing-bablok-en-result.png", "passing-bablok-en-notes.png", "passing-bablok-en-graph.png",
        "passing-bablok-it-dialog.png", "passing-bablok-it-result-1024.png", "passing-bablok-en-recalculated.png",
        "passing-bablok-en-result-150.png", "passing-bablok-en-figure.pdf", "passing-bablok-en-figure.svg",
    )
    for name in analysis_media:
        source = root / "docs" / "media" / name
        target = bundle / "docs" / "media" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name in ("Laboratorio.alab", "Covarianze-REML.alab", "rm-two-way-sphericity.alab", "Curve-pipeline.alab", "Assi-interrotti.alab",
                 "Stabilita-KMeans.alab", "Selezione-KMeans.alab", "Validazione-Logistica.alab", "Bland-Altman-ripetute.alab",
                 "Contorni-per-cluster.alab", "Esplora-rami-dendrogramma.alab",
                 "rimodella-visite.alab", "ICC-valutatori.alab", "Precisione-Richiamo.alab",
                 "Coefficienti-collegati-singolo.alab", "Coefficienti-collegati-globale.alab",
                 "Formato-numerico.alab", "Ripeti-analisi.alab", "deming-paired-confronto.alab", "passing-bablok.alab",
                 "Filtri-e-dispersione.alab", "Profilo-dati-mancanti.alab", "PCA-osservazioni-supplementari.alab", "Ancova-estesa-bilanciato.alab", "Ancova-estesa-sbilanciato.alab", "Logistica-multinomiale.alab", "Validazione-multinomiale.alab",
                 "Fine-Gray.alab", "Cox-intervalli.alab", "ROC-dipendente-dal-tempo.alab", "Validazione-esterna-Cox.alab", "Confronto-AUC-temporali.alab", "Fleiss-per-categoria.alab", "Bande-ECDF.alab", "K-means-nuove-osservazioni.alab",
                 "Etichette-righe-grafici-raggruppati.alab", "Coordinate-parallele.alab",
                 "Cascata-risposta-individuale.alab", "alfa-rapporto-circolare.alab",
                 "Spaziatura-separatori-serie.alab", "Jonckheere-Terpstra.alab",
                 "Page-misure-ripetute.alab", "Skillings-Mack.alab", "Selezione-area-matrice-dispersione.alab",
                 "Confronti-nominali-appaiati.alab", "Grafico-a-mosaico.alab", "Grafico-alluviale.alab",
                 "Densita-sovrapposte.alab", "Intersezioni-tra-insiemi.alab", "Mappa-calendario.alab",
                 "Dipendenze-formule.alab", "Riquadri-ingrandimento.alab",
                 "Selezione-area-XY.alab", "Friedman-permutazioni-appaiate.alab",
                 "Punti-collegati-coppie.alab", "Elastic-Net.alab",
                 "Tabelle-stratificate.alab", "Regressione-Huber.alab",
                 "Pivot-table.alab", "Foglio-sorgente-grafico-XY.alab", "Regole-condizionali-risultati.alab",
                 "Logistica-Firth.alab", "Quade.alab", "Rosner-ESD.alab", "Fligner-Killeen.alab", "Cochran-Armitage.alab", "Van-Elteren.alab", "Lepage.alab", "Ansari-Bradley.alab", "Anderson-Darling.alab",
                 "Regressione-quantile.alab", "Regressione-PLS.alab", "Regressione-ridge.alab", "Logistica-ridge.alab", "Regressione-hurdle.alab", "Correlazione-canonica.alab", "Meta-analisi-sottogruppi.alab", "Meta-analisi-cumulativa.alab",
                 "Correlazione-di-distanza.alab", "Test-esatto-dei-segni.alab", "Carte-di-controllo.alab", "Gage-RR.alab", "Gage-RR-annidato.alab", "Punti-XY.alab", "Mann-Kendall.alab", "Fasce-intervalli-XY.alab", "Ricerca-progetto.alab", "MANOVA.alab",
                 "PERMANOVA.alab", "PCoA-PERMDISP.alab", "PCoA-PERMDISP-mediana.alab", "K-medoids-PAM.alab",
                 "Legenda-interattiva.alab", "Ordine-serie.alab", "Zeta-Alfa-hodges-lehmann.alab", "Analisi-Discriminante.alab",
                 "Discriminante-quadratica.alab", "Discriminante-regolarizzata.alab",
                 "Regressione-Theil-Sen.alab", "Anteprima-lotto.alab",
                 "Anteprima-guide-e-fasce.alab",
                 "Prima-Seconda-wilcoxon-walsh.alab", "Vai-a-celle-speciali.alab", "Trova-righe-duplicate.alab",
                 "Filtro-valori-distinti.alab",
                 "Ordina-righe-piu-livelli.alab", "Cramer-von-Mises.alab", "Pitman-Morgan.alab", "Capacita-di-processo.alab",
                 "Logistica-Elastic-Net.alab", "Grafico-ternario.alab", "Dispersione-istogrammi-marginali.alab",
                 "PERMANOVA-fattoriale.alab", "ANOVA-HC3.alab", "Analisi-fattoriale-Promax.alab"):
        example = root / "docs" / "examples" / name
        if example.is_file():
            (bundle / "docs" / "examples").mkdir(exist_ok=True)
            shutil.copy2(example, bundle / "docs" / "examples" / example.name)
    examples = bundle / "docs" / "examples"
    examples.mkdir(parents=True, exist_ok=True)
    for folder, files in (
        ("source-link-xlsx", ("Excel-collegato.alab", "misure.xlsx")),
        ("source-link-batch", ("Collegamenti-sincronizzati.alab", "Origini/misure.csv", "Origini/visite.xlsx")),
    ):
        for name in files:
            target = examples / folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / "docs" / "examples" / folder / name, target)
    for folder, name in (("weighted-logrank", "sopravvivenza-pesata.alab"),
                         ("replicate-lack-of-fit", "repliche.alab"),
                         ("qt_linked_table_move", "tabelle-in-figura.alab")):
        shutil.copy2(root / "tests" / "data" / folder / name, examples / name)
    shutil.copy2(root / "tests" / "data" / "tolerance_093" / "measurements.csv", examples / "tolerance-intervals.csv")
    shutil.copy2(root / "tests" / "data" / "weibull_aft" / "follow-up.csv", examples / "weibull-follow-up.csv")
    shutil.copy2(root / "tests" / "data" / "ordinal_logit" / "stages.csv", examples / "ordinal-stages.csv")
    shutil.copy2(root / "tests" / "data" / "rmst" / "fixtures" / "cohorts.csv", examples / "rmst-cohorts.csv")
    shutil.copy2(root / "tests" / "data" / "cohen_kappa" / "ratings.csv", examples / "cohen-kappa-ratings.csv")
    shutil.copy2(root / "tests" / "data" / "fleiss_kappa" / "esempio-iniziale.alab", examples / "kappa-fleiss.alab")
    shutil.copy2(root / "tests" / "data" / "krippendorff_alpha" / "alfa-krippendorff.alab",
                 examples / "alfa-krippendorff.alab")
    shutil.copy2(root / "tests" / "data" / "lin_ccc" / "concordanza-lin.alab", examples / "concordanza-lin.alab")
    shutil.copy2(root / "tests" / "data" / "factor_analysis" / "analisi-fattoriale.alab", examples / "analisi-fattoriale.alab")
    for design in ("independent", "paired"):
        shutil.copy2(root / "tests" / "data" / "mean_permutation" / f"{design}.csv",
                     examples / f"permutation-{design}.csv")
    notices = bundle / "Third-party licenses"
    for dist in distributions():
        for item in dist.files or ():
            if "licenses" in item.parts[:-1]:
                relative = Path(*item.parts[item.parts.index("licenses") + 1:])
            elif any(part.lower().startswith(("license", "copying", "notice")) for part in item.parts[-2:]):
                relative = Path(item.name)
            else:
                continue
            source = dist.locate_file(item)
            if source.is_file():
                target = notices / dist.metadata["Name"] / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() and target.read_bytes() != source.read_bytes():
                    target = target.with_name(f"{item.parent.name}-{item.name}")
                shutil.copy2(source, target)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        (notices / "Python").mkdir(parents=True, exist_ok=True)
        shutil.copy2(python_license, notices / "Python" / python_license.name)
    portable = bundle.parent / windows_asset_name(VERSION)
    shutil.make_archive(str(portable.with_suffix("")), "zip", root_dir=bundle.parent, base_dir=bundle.name)
    packages = [portable]
    if args.iscc:
        installer = bundle.parent / windows_asset_name(VERSION, installed=True)
        subprocess.run(
            [str(args.iscc.resolve()), f"/DTramaVersion={VERSION}", "/DTramaAppId={" + INSTALLER_APP_ID,
             f"/DPayloadDir={bundle}", f"/DOutputFolder={bundle.parent}", f"/DSetupName={installer.stem}",
             str(root / "installer" / "trama.iss")],
            check=True,
        )
        if not installer.is_file():
            raise SystemExit("The installer compiler did not produce the expected EXE.")
        packages.append(installer)

    checksums = []
    for package in packages:
        with package.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksums.append(f"{digest}  {package.name}\n")
        print(package)
    (bundle.parent / "SHA256SUMS.txt").write_text("".join(checksums), encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
