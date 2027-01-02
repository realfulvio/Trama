"""Start Trama on Qt: the splash first, then language, fonts, theme and the main window."""
import os
from pathlib import Path
import sys

# The worksheet and graphs are drawn with the Qt backend; set before pyplot can be imported anywhere.
os.environ.setdefault("MPLBACKEND", "QtAgg")


def _file_argument(argv):
    for argument in argv[1:]:
        if not argument.startswith("--"):
            return argument
    return None


def _option(argv, name):
    """Return the value after a named option, or ``None``."""
    if name in argv and argv.index(name) + 1 < len(argv):
        return argv[argv.index(name) + 1]
    return None


def splash_logo():
    """The splash image, found without importing ``theme``.

    ``theme`` imports ``analisi`` and with it NumPy, pandas, SciPy and matplotlib: two to three seconds, seven
    on a first launch. The splash is there to cover that wait, so its image is located here with the rule of
    ``theme.asset_root`` (tests/test_qt_splash_first.py keeps the two together).
    """
    bundle = getattr(sys, "_MEIPASS", None)
    roots = [Path(__file__).resolve().parent.parent / "assets"]
    if bundle:
        roots.insert(0, Path(bundle) / "assets")
    return next((root for root in roots if root.is_dir()), roots[-1]) / "brand" / "trama-wordmark-panel.png"


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    scenario = _option(argv, "--scenario")
    only = _option(argv, "--only")
    if "--smoke" in argv:
        selectors = [value for flag, value in (("--scenario", scenario), ("--only", only)) if flag in argv]
        if len(selectors) > 1 or any(not value or value.startswith("--") for value in selectors):
            print("Usage: python -m trama_qt --smoke FOLDER [--scenario NAME | --only NAME]")
            return 2
        if (smoke_theme := _option(argv, "--theme")) in ("light", "dark", "system"):
            os.environ["TRAMA_THEME"] = smoke_theme
    if "--smoke" in argv and (scenario is not None or only is not None):
        # A dedicated smoke never reads the user's preferences.
        folder = _option(argv, "--smoke")
        if folder:
            preferences = os.path.join(os.path.abspath(folder), "preferences")
            os.makedirs(preferences, exist_ok=True)
            os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = preferences
            os.environ.setdefault("TRAMA_THEME", "light")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QIcon, QPixmap
    from PySide6.QtWidgets import QApplication, QSplashScreen

    app = QApplication.instance()
    owns_application = app is None
    if owns_application:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication(argv)
    app.setApplicationName("Trama")
    app.setOrganizationName("TramaStat")

    splash = None
    logo = QPixmap(str(splash_logo()))
    if not logo.isNull():
        ratio = app.primaryScreen().devicePixelRatio() if app.primaryScreen() else 1.0
        logo = logo.scaledToWidth(int(420 * ratio), Qt.TransformationMode.SmoothTransformation)
        logo.setDevicePixelRatio(ratio)
        splash = QSplashScreen(logo)
        splash.show()
        app.processEvents()

    from analisi.i18n import active_language, config_path, load_language, set_language
    path = config_path()
    set_language(load_language(path))
    if owns_application and "--smoke" not in argv:
        # The process-wide hooks belong to the standalone application.
        from analisi._version import VERSION
        from . import crash_log
        crash_log.install(path.parent, VERSION, notify=crash_log.notify_window)
    from . import theme  # the scientific stack loads behind the splash
    from analisi import parallel
    parallel.configure(parallel.load_setting(path))
    theme.install_qt_translations(app, active_language())
    import matplotlib
    matplotlib.use("QtAgg")
    theme.load_fonts()
    theme.STATE["mode"] = theme.saved_mode()  # Light, dark or as the system (View tab).
    theme.apply(app)
    app.setWindowIcon(QIcon(str(theme.ASSETS / "trama.png")))

    if "--smoke" in argv:  # python -m trama_qt --smoke FOLDER: desktop acceptance, see trama_qt/smoke.py.
        if splash is not None:
            splash.close()
        position = argv.index("--smoke") + 1
        if position >= len(argv):
            print("Usage: python -m trama_qt --smoke FOLDER [--scenario NAME | --only NAME]")
            return 2
        folder = argv[position]
        if only == "qt-analysis-templates":
            from .templates_smoke import run_dedicated as run  # Templates only: EN/IT, light and dark.
            status = run(folder)
        elif only == "qt-pade-calibration":
            from .pade_calibration_smoke import PadeSmoke
            status = "PASS" if PadeSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-yuen-trimmed-means":
            from .yuen_smoke import YuenSmoke
            status = "PASS" if YuenSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-brunner-munzel":
            from .brunner_munzel_smoke import BrunnerMunzelSmoke
            status = "PASS" if BrunnerMunzelSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-mood-median":
            from .mood_median_smoke import MoodMedianSmoke
            status = "PASS" if MoodMedianSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-jonckheere-terpstra":
            from .jonckheere_terpstra_smoke import JonckheereTerpstraSmoke
            status = "PASS" if JonckheereTerpstraSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-page-ordered":
            from .page_ordered_smoke import PageOrderedSmoke
            status = "PASS" if PageOrderedSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-nominal-paired":
            from .nominal_paired_smoke import NominalPairedSmoke
            status = "PASS" if NominalPairedSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-skillings-mack":
            from .skillings_mack_smoke import SkillingsMackSmoke
            status = "PASS" if SkillingsMackSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-quade":
            from .quade_smoke import QuadeSmoke
            status = "PASS" if QuadeSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-fligner-killeen":
            from .fligner_killeen_smoke import FlignerSmoke
            status = "PASS" if FlignerSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-cochran-armitage":
            from .cochran_armitage_smoke import CochranSmoke
            status = "PASS" if CochranSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-van-elteren":
            from .van_elteren_smoke import VanElterenSmoke
            status = "PASS" if VanElterenSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-ansari-bradley":
            from .ansari_bradley_smoke import AnsariBradleySmoke
            status = "PASS" if AnsariBradleySmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-anderson-darling":
            from .anderson_darling_smoke import AndersonDarlingSmoke
            status = "PASS" if AndersonDarlingSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-lepage":
            from .lepage_smoke import LepageSmoke
            status = "PASS" if LepageSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-rosner-esd":
            from .rosner_esd_smoke import RosnerEsdSmoke
            status = "PASS" if RosnerEsdSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-rank-graphs":
            from .rank_graphs_smoke import RankGraphsSmoke
            status = "PASS" if RankGraphsSmoke(folder).run() == 0 else "FAIL"
        elif only == "qt-linked-axes":
            from .linked_axes_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-survival-bands":
            from .survival_bands_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-ecdf-graph":
            from .ecdf_graph_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-interaction-plot":
            from .interaction_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-raincloud-plot":
            from .raincloud_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-time-roc":
            from .time_roc_smoke import run as time_roc_smoke  # Time-dependent ROC only: EN/IT, --theme, --size WxH.
            status = time_roc_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                    size=_option(argv, "--size"))
        elif only == "qt-cox-validation":
            from .cox_validation_smoke import run as cox_validation_smoke  # Cox external validation: EN/IT, --theme, --size.
            status = cox_validation_smoke(folder,
                                          dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                          size=_option(argv, "--size"))
        elif only == "qt-multinomial-validation":
            from .multinomial_validation_smoke import run as mnl_validation_smoke  # EN/IT, --theme, --size WxH.
            status = mnl_validation_smoke(folder,
                                          dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                          size=_option(argv, "--size"))
        elif only == "qt-time-roc-compare":
            from .time_roc_compare_smoke import run as compare_smoke  # Two time-dependent AUCs: EN/IT, --theme, --size.
            status = compare_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                   size=_option(argv, "--size"))
        elif only == "qt-fine-gray":
            from .fine_gray_smoke import run as fine_gray_smoke  # Fine–Gray only: EN/IT, --theme, --size WxH.
            status = fine_gray_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                     size=_option(argv, "--size"))
        elif only == "qt-firth-logit":
            from .firth_smoke import run as firth_smoke  # Firth logistic regression only: EN/IT, --theme, --size WxH.
            status = firth_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-quantile-regression":
            from .quantile_smoke import run as quantile_smoke  # Quantile regression only: EN/IT, --theme, --size WxH.
            status = quantile_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                    size=_option(argv, "--size"))
        elif only == "qt-canonical-correlation":
            from .canonical_smoke import run as canonical_smoke  # Canonical correlation only: EN/IT, --theme, --size.
            status = canonical_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                     size=_option(argv, "--size"))
        elif only == "qt-pls-regression":
            from .pls_smoke import run as pls_smoke  # PLS regression only: EN/IT, --theme, --size WxH.
            status = pls_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-ridge-regression":
            from .ridge_smoke import run as ridge_smoke  # Ridge regression only: EN/IT, --theme, --size WxH.
            status = ridge_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-ridge-logit":
            from .ridge_logit_smoke import run as ridge_logit_smoke  # Binary ridge logistic only: EN/IT, --theme, --size.
            status = ridge_logit_smoke(folder,
                                       dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                       size=_option(argv, "--size"))
        elif only == "qt-elastic-net":
            from .elastic_net_smoke import run as elastic_net_smoke  # Elastic net only: EN/IT, --theme, --size WxH.
            status = elastic_net_smoke(folder,
                                       dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                       size=_option(argv, "--size"))
        elif only == "qt-enet-logit":
            from .enet_logit_smoke import run as enet_logit_smoke  # Elastic net logistic only: EN/IT, --theme, --size.
            status = enet_logit_smoke(folder,
                                      dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                      size=_option(argv, "--size"))
        elif only == "qt-huber-regression":
            from .huber_smoke import run as huber_smoke  # Huber robust regression only: EN/IT, --theme, --size WxH.
            status = huber_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-filter-preview":
            from .filter_preview_smoke import run as filter_preview_smoke
            status = filter_preview_smoke(folder, size=_option(argv, "--size"))
        elif only == "qt-theil-sen":
            from .theil_sen_smoke import run as theil_sen_smoke  # Theil–Sen regression only: EN/IT, --theme, --size.
            status = theil_sen_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                     size=_option(argv, "--size"))
        elif only == "qt-sheet-and-series":
            from .sheet_and_series_smoke import run as sheet_and_series_smoke
            status = sheet_and_series_smoke(folder, size=_option(argv, "--size"))
        elif only == "qt-qda":
            from .qda_smoke import run as qda_smoke
            status = qda_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-rda":
            from .rda_smoke import run as rda_smoke
            status = rda_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-lda":
            from .lda_smoke import run as lda_smoke  # Linear discriminant analysis only: EN/IT, --theme, --size WxH.
            status = lda_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-permanova":
            from .permanova_smoke import run as permanova_smoke  # PERMANOVA only: EN/IT, --theme, --size WxH.
            status = permanova_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                     size=_option(argv, "--size"))
        elif only == "qt-distance-correlation":
            from .distance_correlation_smoke import run as dcor_smoke  # Distance correlation only: EN/IT, --theme, --size.
            status = dcor_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                size=_option(argv, "--size"))
        elif only == "qt-pivot-table":
            from .pivot_table_smoke import run as pivot_smoke  # Pivot table only: EN/IT, --theme, --size WxH.
            status = pivot_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-gage-rr":
            from .gage_rr_smoke import run as grr_smoke  # Gage R&R only: EN/IT, --theme, --size WxH.
            status = grr_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-gage-rr-nested":
            from .gage_rr_nested_smoke import run as nested_smoke  # Nested Gage R&R only: EN/IT, --theme, --size WxH.
            status = nested_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                  size=_option(argv, "--size"))
        elif only == "qt-process-capability":
            from .process_capability_smoke import run as pcap_smoke  # Process capability only: EN/IT, --theme, --size.
            status = pcap_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                size=_option(argv, "--size"))
        elif only == "qt-control-chart":
            from .control_chart_smoke import run as spc_smoke  # Control charts only: EN/IT, --theme, --size WxH.
            status = spc_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-pcoa":
            from .pcoa_smoke import run as pcoa_smoke  # PCoA and PERMDISP only: EN/IT, --theme, --size WxH.
            status = pcoa_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                size=_option(argv, "--size"))
        elif only == "qt-kmedoids":
            from .kmedoids_smoke import run as kmedoids_smoke  # K-medoids (PAM) only: EN/IT, --theme, --size WxH.
            status = kmedoids_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                    size=_option(argv, "--size"))
        elif only == "qt-permanova-factorial":
            from .permanova_factorial_smoke import run as pfact_smoke  # Factorial PERMANOVA only: EN/IT, --theme, --size.
            status = pfact_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-anova-hc3":
            from .anova_hc3_smoke import run as hc3_smoke  # ANOVA HC3 robust inference only: EN/IT, --theme, --size WxH.
            status = hc3_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-manova":
            from .manova_smoke import run as manova_smoke  # MANOVA only: EN/IT, --theme, --size WxH.
            status = manova_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                  size=_option(argv, "--size"))
        elif only == "qt-sign-test":
            from .sign_test_smoke import run as sign_smoke  # Exact sign test only: EN/IT, --theme, --size WxH.
            status = sign_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                size=_option(argv, "--size"))
        elif only == "qt-mann-kendall":
            from .mann_kendall_smoke import run as mk_smoke  # Mann–Kendall trend only: EN/IT, --theme, --size WxH.
            status = mk_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                              size=_option(argv, "--size"))
        elif only == "qt-stratified-tables":
            from .cmh_strata_smoke import run as stratified_smoke  # Stratified 2×2 tables: EN/IT, --theme, --size.
            status = stratified_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                      size=_option(argv, "--size"))
        elif only == "qt-friedman-pairs":
            from .friedman_pairs_smoke import run as friedman_pairs_smoke  # Paired rank permutations: EN/IT, --theme, --size.
            status = friedman_pairs_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                          size=_option(argv, "--size"))
        elif only == "qt-hurdle-count":
            from .hurdle_smoke import run as hurdle_smoke  # Hurdle count regression only: EN/IT, --theme, --size WxH.
            status = hurdle_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                  size=_option(argv, "--size"))
        elif only == "qt-fleiss-kappa":
            from .fleiss_kappa_smoke import run as fleiss_smoke  # Fleiss' kappa only: EN/IT, --theme, --size WxH.
            status = fleiss_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                  size=_option(argv, "--size"))
        elif only == "qt-factor-analysis":
            from .factor_analysis_smoke import run as efa_smoke  # Factor analysis only: EN/IT, --theme, --size WxH.
            status = efa_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-factor-promax":
            from .factor_promax_smoke import run as promax_smoke  # Promax and parallel analysis: EN/IT, --theme, --size.
            status = promax_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                  size=_option(argv, "--size"))
        elif only == "qt-lin-ccc":
            from .lin_ccc_smoke import run as lin_smoke  # Lin's CCC only: EN/IT, --theme, --size WxH.
            status = lin_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                               size=_option(argv, "--size"))
        elif only == "qt-krippendorff-alpha":
            from .krippendorff_alpha_smoke import run as kripp_smoke  # Krippendorff's alpha: EN/IT, --theme, --size.
            status = kripp_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-cochran-q":
            from .cochran_q_smoke import run as cochran_smoke  # Cochran's Q only: EN/IT, --theme, --size WxH.
            status = cochran_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                   size=_option(argv, "--size"))
        elif only == "qt-ordinal-brant":
            from .ordinal_brant_smoke import run as brant_smoke  # Brant test of ordinal logit: EN/IT, --theme, --size.
            status = brant_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                 size=_option(argv, "--size"))
        elif only == "qt-meta-subgroups":
            from .meta_subgroups_smoke import run as subgroups_smoke  # Subgroup meta-analysis: EN/IT, --theme, --size.
            status = subgroups_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                     size=_option(argv, "--size"))
        elif only == "qt-meta-cumulative":
            from .meta_cumulative_smoke import run as cumulative_smoke  # Cumulative meta-analysis: EN/IT, --theme, --size.
            status = cumulative_smoke(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                      size=_option(argv, "--size"))
        elif only == "qt-mixed-covariance":
            from .mixed_covariance_smoke import run as covariance_smoke  # CSH/ARH1/UN: EN/IT, --theme, --size.
            status = covariance_smoke(folder,
                                      dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                                      size=_option(argv, "--size"))
        elif only == "qt-mcnemar-power":
            from .mcnemar_power_smoke import run  # Paired-proportion power only: EN/IT, light and dark.
            status = run(folder)
        elif only == "qt-startup":
            from .table_setup_smoke import run
            status = run(folder)
        elif only == "qt-point-style":
            from .point_style_smoke import run_dedicated
            status = run_dedicated(folder)
        elif only == "qt-observation-labels":
            from .observation_labels_smoke import run_dedicated as observation_labels
            status = observation_labels(folder)
        elif only == "qt-rows-series":
            from .rows_series_smoke import main as rows_smoke
            language = _option(argv, "--lang") or "it"
            mode = _option(argv, "--theme") or "light"
            status = "PASS" if rows_smoke([folder, "--lang", language, "--theme", mode]) == 0 else "FAIL"
        elif only == "qt-sort-rows":
            from .sort_rows_smoke import main as sort_smoke
            language = _option(argv, "--lang") or "it"
            mode = _option(argv, "--theme") or "light"
            status = "PASS" if sort_smoke([folder, "--lang", language, "--theme", mode]) == 0 else "FAIL"
        elif only == "qt-deming-paired":
            from .deming_paired_smoke import main as deming_smoke
            language = _option(argv, "--lang") or "it"
            mode = _option(argv, "--theme") or "light"
            status = "PASS" if deming_smoke([folder, "--languages", language, "--themes", mode]) == 0 else "FAIL"
        elif only == "qt-summary-twoway":
            from .summary_twoway_smoke import main as summary_smoke
            status = "PASS" if summary_smoke([folder]) == 0 else "FAIL"
        elif only == "qt-text-style":
            from .text_style_smoke import run_dedicated as text_style
            status = text_style(folder)
        elif only == "qt-linked-tables":
            from .linked_table_smoke import run_dedicated as linked_tables
            status = linked_tables(folder)
        elif only == "qt-coefficient-links":
            from .coefficient_links_smoke import main as coefficient_smoke
            language = _option(argv, "--lang") or "it"
            mode = _option(argv, "--theme") or "light"
            size = _option(argv, "--size") or "1024x768"
            status = "PASS" if coefficient_smoke([folder, "--lang", language, "--theme", mode, "--size", size]) == 0 else "FAIL"
        elif only == "qt-linked-table-move":
            from .linked_table_move_smoke import main as table_move_smoke
            language = _option(argv, "--lang") or "it"
            mode = _option(argv, "--theme") or "light"
            status = "PASS" if table_move_smoke([folder, "--lang", language, "--theme", mode]) == 0 else "FAIL"
        elif only == "qt-anova-marginal-means":
            from .marginal_means_smoke import main as means_smoke
            status = "PASS" if means_smoke([folder]) == 0 else "FAIL"
        elif only == "qt-category-levels":
            from .category_levels_smoke import run_smoke
            screen = app.primaryScreen().availableGeometry()
            sizes = tuple(dict.fromkeys((min(width, screen.width()), min(height, screen.height()))
                                        for width, height in ((1024, 768), (1600, 1000))))
            status = "PASS" if run_smoke(folder, sizes=sizes) == 0 else "FAIL"
        elif only == "qt-source-link":
            from .source_link_smoke import run_dedicated as source_link  # EN/IT, light/dark, 1024×768 and 1600×1000.
            status = source_link(folder)
        elif only == "qt-source-links":
            from .source_links_smoke import run_dedicated as source_links
            status = source_links(folder)
        elif only == "qt-pareto-plot":
            from .pareto_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-mosaic-plot":
            from .mosaic_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-alluvial-plot":
            from .alluvial_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-set-intersections":
            from .set_intersections_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-replicate-traces":
            from .replicate_traces_smoke import run
            status = run(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                         size=_option(argv, "--size"))
        elif only == "qt-layout-objects":
            from .layout_objects_smoke import run
            status = run(folder, dark=(_option(argv, "--theme") or os.environ.get("TRAMA_THEME")) == "dark",
                         size=_option(argv, "--size"))
        elif only == "qt-calendar-heatmap":
            from .calendar_heatmap_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-waterfall-plot":
            from .waterfall_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-dumbbell-plot":
            from .dumbbell_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-ridgeline-plot":
            from .ridgeline_plot_smoke import run
            status = run(folder, dark=os.environ.get("TRAMA_THEME") == "dark")
        elif only == "qt-replicate-lack-of-fit":
            from .replicate_lack_of_fit_smoke import main as lack_of_fit_smoke
            status = "PASS" if lack_of_fit_smoke([folder]) == 0 else "FAIL"
        elif only == "qt-weighted-logrank":
            from .weighted_logrank_smoke import run as weighted_logrank_smoke
            status = weighted_logrank_smoke(folder)
        else:
            from .smoke import SCENARIOS, run
            scenario = scenario or only
            if scenario is not None and scenario not in SCENARIOS:
                print(f"Unknown scenario {scenario}. Choose: {', '.join(SCENARIOS)}")
                return 2
            size = None
            if "--size" in argv:
                try:
                    width, height = map(int, (_option(argv, "--size") or "").lower().split("x"))
                    if min(width, height) <= 0:
                        raise ValueError
                except ValueError:
                    print("Use --size WIDTHxHEIGHT with positive dimensions.")
                    return 2
                size = (width, height)
            status = run(folder, scenario=scenario, size=size)
        smoke_name = only or scenario
        print(f"Qt smoke: {status} ({folder}{f', {smoke_name}' if smoke_name else ''})")
        return 0 if status == "PASS" else 1

    from .recovery import RecoveryController
    from .window import MainWindow
    window = MainWindow(recovery=RecoveryController.for_profile())  # Recovery copies in the user's profile.
    window.show()
    theme.keep_on_screen(window)
    if splash is not None:
        splash.finish(window)
    filename = _file_argument(argv)
    try:
        if filename:
            window.open_path(filename)
        return app.exec()
    finally:
        parallel.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
