# Run from the project root in PowerShell.
# Schedule this script with Windows Task Scheduler (e.g. weekly).
$ErrorActionPreference = 'Stop'
python -m ml.scripts.kaggle.retrain_with_actual_sales
if ($LASTEXITCODE -ne 0) {
    Write-Error "Retraining did not complete successfully. Existing model was not replaced."
    exit $LASTEXITCODE
}
