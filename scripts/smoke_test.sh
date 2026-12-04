#!/usr/bin/env bash
# End-to-end smoke test against a running instance of the API.
# Creates a vehicle and a simulation run, executes it, checks the responses,
# then deletes the test data.
#
# Usage:  bash scripts/smoke_test.sh                      # http://localhost:8000
#         BASE_URL=http://<ec2-public-ip> bash scripts/smoke_test.sh
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
API="$BASE_URL/api/v1"
NAME="smoke-test-$(date +%s)"
pass=0

check() {  # check <description> <expected-status> <actual-status>
    if [[ "$2" == "$3" ]]; then
        echo "PASS  $1 ($3)"
        pass=$((pass + 1))
    else
        echo "FAIL  $1: expected $2, got $3" >&2
        echo "      body: $(cat /tmp/smoke_body)" >&2
        exit 1
    fi
}

request() {  # request <method> <url> [json-body]  -> prints HTTP status, body saved to /tmp/smoke_body
    if [[ $# -eq 3 ]]; then
        curl -s -o /tmp/smoke_body -w "%{http_code}" -X "$1" -H "Content-Type: application/json" -d "$3" "$2"
    else
        curl -s -o /tmp/smoke_body -w "%{http_code}" -X "$1" "$2"
    fi
}

json_field() {  # json_field <key>  -> reads a top-level field from /tmp/smoke_body
    python3 -c "import json,sys; print(json.load(open('/tmp/smoke_body'))['$1'])"
}

echo "Smoke testing $API"

check "health check" 200 "$(request GET "$API/health/")"

check "create vehicle" 201 "$(request POST "$API/vehicles/" \
    "{\"name\":\"$NAME\",\"manufacturer\":\"Smoke\",\"powertrain\":\"EV\",\"mass_kg\":1800,\"drag_coefficient\":\"0.23\",\"frontal_area_m2\":\"2.2\",\"battery_capacity_kwh\":\"75\"}")"
VEHICLE_ID="$(json_field id)"

check "reject invalid vehicle" 400 "$(request POST "$API/vehicles/" \
    "{\"name\":\"$NAME-bad\",\"manufacturer\":\"Smoke\",\"powertrain\":\"EV\",\"mass_kg\":10,\"drag_coefficient\":\"0.23\",\"frontal_area_m2\":\"2.2\"}")"

check "list vehicles" 200 "$(request GET "$API/vehicles/?powertrain=EV")"

check "update vehicle" 200 "$(request PATCH "$API/vehicles/$VEHICLE_ID/" '{"mass_kg":1850}')"

check "create run" 201 "$(request POST "$API/runs/" \
    "{\"vehicle\":$VEHICLE_ID,\"scenario\":\"HIGHWAY\",\"distance_km\":\"100\",\"target_speed_kmh\":\"100\",\"ambient_temp_c\":\"21\"}")"
RUN_ID="$(json_field id)"

check "execute run" 200 "$(request POST "$API/runs/$RUN_ID/execute/")"
STATUS="$(json_field status)"
[[ "$STATUS" == "COMPLETED" ]] || { echo "FAIL  run status is $STATUS" >&2; exit 1; }
echo "      result: $(python3 -c "import json; print(json.load(open('/tmp/smoke_body'))['result'])")"

check "get run" 200 "$(request GET "$API/runs/$RUN_ID/")"
check "delete vehicle (cascades to run)" 204 "$(request DELETE "$API/vehicles/$VEHICLE_ID/")"
check "run is gone" 404 "$(request GET "$API/runs/$RUN_ID/")"

echo
echo "All $pass checks passed."
