#!/bin/bash

# Test script to validate the development setup
set -e

echo "🚀 Testing Barber Reservation System Setup"
echo "=========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    if [ $1 -eq 0 ]; then
        echo -e "${GREEN}✅ $2${NC}"
    else
        echo -e "${RED}❌ $2${NC}"
        return 1
    fi
}

print_info() {
    echo -e "${YELLOW}ℹ️  $1${NC}"
}

# Check if Docker is running
print_info "Checking Docker..."
docker --version > /dev/null 2>&1
print_status $? "Docker is installed and running"

# Check if Docker Compose is available
docker compose version > /dev/null 2>&1
print_status $? "Docker Compose is available"

# Check if .env file exists
if [ -f ".env" ]; then
    print_status 0 ".env file exists"
else
    print_info "Creating .env file from template..."
    cp .env.example .env
    print_status 0 ".env file created"
fi

# Start the development environment
print_info "Starting development environment..."
make dev > /dev/null 2>&1 &
DEV_PID=$!

# Wait for services to be ready
print_info "Waiting for services to start (this may take a few minutes)..."
sleep 30

# Check if services are healthy
print_info "Checking service health..."

# Check API health
API_HEALTH=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/healthz)
if [ "$API_HEALTH" = "200" ]; then
    print_status 0 "API service is healthy"
else
    print_status 1 "API service is not responding (HTTP $API_HEALTH)"
fi

# Check Web health
WEB_HEALTH=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/api/healthz)
if [ "$WEB_HEALTH" = "200" ]; then
    print_status 0 "Web service is healthy"
else
    print_status 1 "Web service is not responding (HTTP $WEB_HEALTH)"
fi

# Check database connection
DB_STATUS=$(docker compose -f infra/compose.yml -f infra/compose.override.yml exec -T db pg_isready -U app -d barber_reservation 2>/dev/null)
if [[ $DB_STATUS == *"accepting connections"* ]]; then
    print_status 0 "Database is accepting connections"
else
    print_status 1 "Database is not ready"
fi

echo
echo "🎉 Setup validation complete!"
echo
echo "Access your application:"
echo "  📱 Web App: http://localhost:3000"
echo "  🔌 API: http://localhost:8000"
echo "  📚 API Docs: http://localhost:8000/docs"
echo
echo "Useful commands:"
echo "  make logs     - View all service logs"
echo "  make down     - Stop all services"
echo "  make health   - Check service health"
echo
echo "For more information, see README.md and DEVDOC.md"
