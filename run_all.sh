#!/usr/bin/env bash
# Rebuild every output from the raw registry snapshots.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p outputs
echo "1/3  Verifying the RP4 tariff engine against TNB's bill calculator"
python3 src/rp4_tariff.py
echo "2/3  Building the appliance database and validating it"
python3 src/build_db.py data/raw/st_meps_export_2026-08-15 data/raw/st_edik_scrape_2026-11-29.xlsx outputs > outputs/build_log.txt
echo "3/3  Running the RP4 analyses and drawing the figures"
python3 src/analysis.py outputs > outputs/analysis_log.txt
echo "Done. Results are in outputs/."
