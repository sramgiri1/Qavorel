#!/usr/bin/env bash

set -u

echo ""
echo "============================================================"
echo " AlphaHunter M5 Validation + Results"
echo "============================================================"
echo ""

PYTHON_CMD="python3"
SCANNER_MODULE="projects.alphahunter.nightly.run"
AUTOMATION_MODULE="projects.alphahunter.automation.run_premarket"

NIGHTLY_DIR="projects/alphahunter/output/nightly"
CAL_DIR="projects/alphahunter/output/nightly/calibration"
AUTO_DIR="projects/alphahunter/output/automation"

CAL_CONFIG="projects/alphahunter/nightly/config/calibration_config.example.json"

HAS_JQ=0
if command -v jq >/dev/null 2>&1; then
  HAS_JQ=1
fi

section() {
  echo ""
  echo "============================================================"
  echo " $1"
  echo "============================================================"
  echo ""
}

run_required() {
  echo "▶ $*"
  "$@"
  local status=$?
  if [ $status -ne 0 ]; then
    echo ""
    echo "❌ Required command failed with status $status:"
    echo "$*"
    exit $status
  fi
  echo "✅ OK"
  echo ""
}

run_optional() {
  echo "▶ $*"
  "$@"
  local status=$?
  if [ $status -ne 0 ]; then
    echo "⚠️ Optional command failed with status $status:"
    echo "$*"
  else
    echo "✅ OK"
  fi
  echo ""
}

show_file() {
  local file="$1"
  local lines="${2:-80}"

  echo ""
  echo "----- $file -----"

  if [ -f "$file" ]; then
    sed -n "1,${lines}p" "$file"
  else
    echo "⚠️ Missing file: $file"
  fi

  echo ""
}

show_json() {
  local file="$1"

  echo ""
  echo "----- $file -----"

  if [ ! -f "$file" ]; then
    echo "⚠️ Missing file: $file"
    echo ""
    return
  fi

  if [ "$HAS_JQ" -eq 1 ]; then
    jq '.' "$file" | sed -n '1,120p'
  else
    $PYTHON_CMD -m json.tool "$file" 2>/dev/null | sed -n '1,120p' || sed -n '1,120p' "$file"
  fi

  echo ""
}

section "1. Run M5 / nightly tests"

run_required pytest projects/alphahunter/nightly/tests -q

section "2. Verify scanner still works with calibration disabled"

run_required $PYTHON_CMD -m "$SCANNER_MODULE" --disable-calibration

section "3. Run scanner with M5 calibration enabled"

run_required $PYTHON_CMD -m "$SCANNER_MODULE" --calibration-config "$CAL_CONFIG"

section "4. Verify expected output files exist"

EXPECTED_FILES=(
  "$NIGHTLY_DIR/latest_report.md"
  "$NIGHTLY_DIR/latest_report.json"
  "$NIGHTLY_DIR/top_25.json"
  "$NIGHTLY_DIR/run_log.json"
  "$NIGHTLY_DIR/brain_v2_top_25.json"
  "$NIGHTLY_DIR/brain_v2_summary.json"
  "$CAL_DIR/latest_calibration_report.md"
  "$CAL_DIR/latest_calibration_report.json"
  "$CAL_DIR/candidate_diagnostics.json"
  "$CAL_DIR/universe_cleanup_suggestions.json"
  "$CAL_DIR/weight_suggestions.json"
  "$CAL_DIR/risk_diagnostics.json"
  "$CAL_DIR/sector_diagnostics.json"
  "$CAL_DIR/report_diagnostics.json"
)

MISSING=0
for file in "${EXPECTED_FILES[@]}"; do
  if [ -f "$file" ]; then
    echo "✅ $file"
  else
    echo "❌ Missing: $file"
    MISSING=1
  fi
done

if [ "$MISSING" -ne 0 ]; then
  echo ""
  echo "❌ Some expected files are missing."
  exit 1
fi

section "5. Show output directories"

echo "Nightly outputs:"
ls -lah "$NIGHTLY_DIR"

echo ""
echo "Calibration outputs:"
ls -lah "$CAL_DIR"

section "6. Show main nightly report preview"

show_file "$NIGHTLY_DIR/latest_report.md" 120

section "7. Show M5 calibration report preview"

show_file "$CAL_DIR/latest_calibration_report.md" 160

section "8. Show Top 25 preview"

if [ "$HAS_JQ" -eq 1 ]; then
  echo "Top 10 from top_25.json:"
  jq '.[0:10]' "$NIGHTLY_DIR/top_25.json" 2>/dev/null || jq '.' "$NIGHTLY_DIR/top_25.json" | sed -n '1,120p'

  echo ""
  echo "Top 10 from brain_v2_top_25.json:"
  jq '.[0:10]' "$NIGHTLY_DIR/brain_v2_top_25.json" 2>/dev/null || jq '.' "$NIGHTLY_DIR/brain_v2_top_25.json" | sed -n '1,120p'
else
  show_json "$NIGHTLY_DIR/top_25.json"
  show_json "$NIGHTLY_DIR/brain_v2_top_25.json"
fi

section "9. Show candidate diagnostics summary"

if [ "$HAS_JQ" -eq 1 ]; then
  jq '.[] | {
    ticker,
    company_name,
    quality_status,
    brain_v2_score,
    base_score,
    confidence,
    data_quality,
    main_risk_flags,
    missing_data
  }' "$CAL_DIR/candidate_diagnostics.json" 2>/dev/null | sed -n '1,200p' \
  || jq '.' "$CAL_DIR/candidate_diagnostics.json" | sed -n '1,160p'
else
  show_json "$CAL_DIR/candidate_diagnostics.json"
fi

section "10. Show likely false positives"

if [ "$HAS_JQ" -eq 1 ]; then
  jq '.[] | select(.quality_status == "likely_false_positive") | {
    ticker,
    company_name,
    brain_v2_score,
    confidence,
    main_risk_flags,
    diagnostic_notes
  }' "$CAL_DIR/candidate_diagnostics.json" 2>/dev/null \
  || echo "No likely_false_positive records found or field shape differs."
else
  echo "Install jq for filtered false-positive view, or inspect:"
  echo "$CAL_DIR/candidate_diagnostics.json"
fi

section "11. Show weight suggestions"

if [ -f "$CAL_DIR/weight_suggestions.md" ]; then
  show_file "$CAL_DIR/weight_suggestions.md" 120
else
  show_json "$CAL_DIR/weight_suggestions.json"
fi

section "12. Show universe cleanup suggestions"

if [ -f "$CAL_DIR/universe_cleanup_suggestions.md" ]; then
  show_file "$CAL_DIR/universe_cleanup_suggestions.md" 120
else
  show_json "$CAL_DIR/universe_cleanup_suggestions.json"
fi

section "13. Show sector diagnostics"

if [ -f "$CAL_DIR/sector_diagnostics.md" ]; then
  show_file "$CAL_DIR/sector_diagnostics.md" 120
else
  show_json "$CAL_DIR/sector_diagnostics.json"
fi

section "14. Show risk diagnostics"

if [ -f "$CAL_DIR/risk_diagnostics.md" ]; then
  show_file "$CAL_DIR/risk_diagnostics.md" 120
else
  show_json "$CAL_DIR/risk_diagnostics.json"
fi

section "15. Show report diagnostics"

if [ -f "$CAL_DIR/report_diagnostics.md" ]; then
  show_file "$CAL_DIR/report_diagnostics.md" 120
else
  show_json "$CAL_DIR/report_diagnostics.json"
fi

section "16. Show run log"

show_json "$NIGHTLY_DIR/run_log.json"

section "17. Verify M2 automation still works in dry-run mode"

run_optional $PYTHON_CMD -m "$AUTOMATION_MODULE" --dry-run

section "18. Verify M2 automation can force-run scanner without email"

run_optional $PYTHON_CMD -m "$AUTOMATION_MODULE" --force --skip-email

if [ -f "$AUTO_DIR/latest_automation_log.json" ]; then
  section "19. Show latest automation log"
  show_json "$AUTO_DIR/latest_automation_log.json"
fi

section "DONE"

echo "✅ M5 validation script completed."
echo ""
echo "Main files to review:"
echo "1. $NIGHTLY_DIR/latest_report.md"
echo "2. $CAL_DIR/latest_calibration_report.md"
echo "3. $CAL_DIR/candidate_diagnostics.json"
echo "4. $CAL_DIR/weight_suggestions.json"
echo "5. $CAL_DIR/universe_cleanup_suggestions.json"
echo ""
echo "Primary daily command:"
echo "$PYTHON_CMD -m $SCANNER_MODULE"
echo ""
