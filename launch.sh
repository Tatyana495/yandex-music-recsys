#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! test -f .env && test -z "${S3_BUCKET_NAME:-}${S3_BUCKET:-}"; then
    echo 'Сначала укажите настройки S3 в .env'
    exit 1
fi
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required
export AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
python -u run.py
python -u verify_s3.py | tee s3_check.log
