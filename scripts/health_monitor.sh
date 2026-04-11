#!/bin/bash
# Health monitor script - checks if frontend is responding and restarts if needed

PREVIEW_URL="https://retail-analytics-hub-18.preview.emergentagent.com"
MAX_RETRIES=3
RETRY_COUNT=0

check_health() {
    response=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "$PREVIEW_URL/api/health" 2>/dev/null)
    if [ "$response" = "200" ]; then
        return 0
    else
        return 1
    fi
}

restart_expo() {
    echo "$(date): Restarting expo due to health check failure..."
    pkill -f ngrok 2>/dev/null
    pkill -f "expo start" 2>/dev/null
    sleep 2
    sudo supervisorctl restart expo
    sleep 60  # Wait for expo to fully start
}

# Main loop
while true; do
    if check_health; then
        RETRY_COUNT=0
        echo "$(date): Health check passed"
    else
        RETRY_COUNT=$((RETRY_COUNT + 1))
        echo "$(date): Health check failed (attempt $RETRY_COUNT/$MAX_RETRIES)"
        
        if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
            restart_expo
            RETRY_COUNT=0
        fi
    fi
    sleep 30  # Check every 30 seconds
done
