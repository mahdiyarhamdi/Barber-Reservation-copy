#!/bin/bash

# Demo script showing one-step deployment for both dev and prod
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_header() {
    echo -e "${BLUE}🚀 $1${NC}"
    echo "=================================="
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}ℹ️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

# Function to check service health
check_health() {
    local service=$1
    local url=$2
    local max_attempts=30
    local attempt=1
    
    print_info "Waiting for $service to be ready..."
    
    while [ $attempt -le $max_attempts ]; do
        if curl -s -f "$url" > /dev/null 2>&1; then
            print_success "$service is healthy!"
            return 0
        fi
        
        echo -n "."
        sleep 2
        attempt=$((attempt + 1))
    done
    
    print_error "$service failed to start within expected time"
    return 1
}

# Main demo function
demo_dev() {
    print_header "Development Environment Demo"
    
    # Ensure .env exists
    if [ ! -f ".env" ]; then
        print_info "Creating .env file..."
        cp .env.example .env
    fi
    
    # Start development environment
    print_info "Starting development environment with hot reload..."
    make dev
    
    # Check service health
    check_health "API" "http://localhost:8000/healthz"
    check_health "Web" "http://localhost:3000/api/healthz"
    
    print_success "Development environment is ready!"
    echo
    echo "🌐 Access points:"
    echo "  • Web App: http://localhost:3000"
    echo "  • API: http://localhost:8000"
    echo "  • API Docs: http://localhost:8000/docs"
    echo "  • Database: localhost:5432"
    echo
    
    # Show health check results
    print_info "Health check results:"
    echo "API Health:"
    curl -s http://localhost:8000/healthz | jq . 2>/dev/null || curl -s http://localhost:8000/healthz
    echo
    echo "Web Health:"
    curl -s http://localhost:3000/api/healthz | jq . 2>/dev/null || curl -s http://localhost:3000/api/healthz
    echo
}

demo_prod() {
    print_header "Production Environment Demo"
    
    # Stop dev environment first
    print_info "Stopping development environment..."
    make down > /dev/null 2>&1 || true
    
    # Build and start production environment
    print_info "Building and starting production environment..."
    make prod-build
    
    # Check service health through Nginx
    check_health "Production Stack" "http://localhost:8080/healthz"
    
    print_success "Production environment is ready!"
    echo
    echo "🌐 Access point:"
    echo "  • Application: http://localhost:8080"
    echo
    
    # Show health check results through Nginx
    print_info "Health check results (via Nginx):"
    curl -s http://localhost:8080/healthz | jq . 2>/dev/null || curl -s http://localhost:8080/healthz
    echo
}

# Parse command line arguments
case "${1:-dev}" in
    "dev")
        demo_dev
        ;;
    "prod")
        demo_prod
        ;;
    "both")
        demo_dev
        echo
        read -p "Press Enter to continue with production demo..."
        demo_prod
        ;;
    *)
        echo "Usage: $0 [dev|prod|both]"
        echo "  dev  - Demo development environment (default)"
        echo "  prod - Demo production environment"
        echo "  both - Demo both environments"
        exit 1
        ;;
esac

print_success "Demo completed successfully!"
echo
print_info "Useful commands:"
echo "  make logs     - View logs"
echo "  make down     - Stop services"
echo "  make health   - Check health"
echo "  make help     - Show all commands"
