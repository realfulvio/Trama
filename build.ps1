param([string]$Iscc)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not $Iscc) {
        $compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        $Iscc = @($compiler.Source
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
            Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
    }
    if (-not $Iscc -or -not (Test-Path -LiteralPath $Iscc -PathType Leaf)) {
        throw 'Inno Setup 6 (6.3 or later) is required. Install it or pass -Iscc with the path to ISCC.exe.'
    }
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'Could not create virtual environment' }
    }
    & $python -m pip install -r requirements.txt pyinstaller==6.22.3
    if ($LASTEXITCODE) { throw 'Dependency installation failed' }
    & $python -m unittest discover -s tests -p 'test_qt_*.py' -v
    if ($LASTEXITCODE) { throw 'Tests failed' }
    & $python -m PyInstaller --noconfirm --clean --windowed --onedir --noupx --name Trama --icon assets\trama.ico --manifest assets\trama.manifest --add-data 'assets;assets' --add-data 'tests/data;tests/data' --add-data 'tests/firth_adapter.py;tests' --add-data 'tests/quantile_adapter.py;tests' --add-data 'tests/hurdle_adapter.py;tests' --add-data 'tests/distance_correlation_adapter.py;tests' --add-data 'tests/canonical_adapter.py;tests' --add-data 'tests/factor_analysis_adapter.py;tests' --add-data 'tests/factor_promax_check.py;tests' --add-data 'tests/sign_test_adapter.py;tests' --add-data 'tests/permanova_adapter.py;tests' --add-data 'tests/manova_adapter.py;tests' --add-data 'tests/control_chart_adapter.py;tests' --add-data 'tests/gage_rr_adapter.py;tests' --add-data 'tests/pcoa_adapter.py;tests' --add-data 'tests/kmedoids_adapter.py;tests' --add-data 'tests/anova_hc3_adapter.py;tests' --add-data 'tests/permanova_factorial_adapter.py;tests' --add-data 'tests/pls_adapter.py;tests' --add-data 'tests/pivot_table_adapter.py;tests' --add-data 'tests/bench_pivot_table.py;tests' --add-data 'tests/gage_rr_nested_adapter.py;tests' --add-data 'tests/meta_cumulative_adapter.py;tests' --add-data 'tests/ridge_adapter.py;tests' --add-data 'tests/ridge_logit_adapter.py;tests' --add-data 'tests/elastic_net_adapter.py;tests' --add-data 'tests/enet_logit_adapter.py;tests' --add-data 'tests/huber_adapter.py;tests' --add-data 'tests/process_capability_adapter.py;tests' --add-data 'tests/mann_kendall_adapter.py;tests' --add-data 'tests/lda_adapter.py;tests' --add-data 'tests/qda_adapter.py;tests' --add-data 'tests/rda_adapter.py;tests' --add-data 'tests/theil_sen_adapter.py;tests' --hidden-import tests._benchmark_memory --collect-data pypdfium2 --collect-all pypdfium2_raw --paths . --exclude-module tkinter --exclude-module _tkinter --exclude-module matplotlib.backends.backend_tkagg --hidden-import openpyxl --hidden-import _pylong --hidden-import matplotlib.backends.backend_pdf --hidden-import matplotlib.backends.backend_svg --hidden-import matplotlib.backends.backend_qtagg trama_qt/__main__.py
    if ($LASTEXITCODE) { throw 'Build failed' }
    & $python package_windows.py --iscc $Iscc
    if ($LASTEXITCODE) { throw 'Packaging failed' }
} finally {
    Pop-Location
}
