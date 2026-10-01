#!/bin/bash
# usage: source scripts/_tok.sh <employee_id> <password>  -> sets TOKEN and API
API=$(grep REACT_APP_BACKEND_URL /app/frontend/.env | cut -d '=' -f2)
TOKEN=$(curl -s -m 30 -X POST "$API/api/login" -H 'Content-Type: application/json' -d "{\"employee_id\":\"$1\",\"password\":\"$2\"}" | python3 -c "import sys,json;print(json.load(sys.stdin).get('access_token',''))")
export API TOKEN
