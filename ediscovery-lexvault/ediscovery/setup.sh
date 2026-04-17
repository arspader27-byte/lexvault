#!/bin/bash
set -e

# LexVault eDiscovery Platform — Setup Script
# Usage: bash setup.sh

BOLD='\033[1m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo ""
echo -e "${BOLD}⚖  LexVault eDiscovery Platform${NC}"
echo "──────────────────────────────────"
echo ""

# Check Docker
if ! command -v docker &> /dev/null; then
    echo -e "${RED}✗ Docker is not installed.${NC}"
    echo "  Install Docker Desktop from: https://www.docker.com/products/docker-desktop/"
    exit 1
fi

if ! docker info &> /dev/null; then
    echo -e "${RED}✗ Docker is not running.${NC}"
    echo "  Please start Docker Desktop and try again."
    exit 1
fi

echo -e "${GREEN}✓ Docker is running${NC}"

# Check Docker Compose
if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null 2>&1; then
    echo -e "${RED}✗ Docker Compose is not available.${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Docker Compose is available${NC}"

# Generate secrets if .env doesn't exist
if [ ! -f .env ]; then
    echo ""
    echo "Generating secure configuration..."
    DB_PASS=$(openssl rand -hex 16 2>/dev/null || cat /dev/urandom | tr -dc 'a-f0-9' | head -c 32)
    SECRET_KEY=$(openssl rand -hex 32 2>/dev/null || cat /dev/urandom | tr -dc 'a-f0-9' | head -c 64)
    cat > .env << EOF
DB_PASSWORD=${DB_PASS}
SECRET_KEY=${SECRET_KEY}
EOF
    echo -e "${GREEN}✓ Generated .env with secure passwords${NC}"
else
    echo -e "${GREEN}✓ Found existing .env${NC}"
fi

# Create data directories
mkdir -p data/uploads data/processed data/exports
echo -e "${GREEN}✓ Data directories ready${NC}"

echo ""
echo "Building and starting LexVault..."
echo "(First run downloads ~2GB of Docker images — this takes a few minutes)"
echo ""

# Build and start
if docker compose version &> /dev/null 2>&1; then
    COMPOSE="docker compose"
else
    COMPOSE="docker-compose"
fi

$COMPOSE up -d --build

echo ""
echo "Waiting for services to be ready..."

# Wait for app to be healthy
for i in {1..30}; do
    if curl -s http://localhost:8080/ > /dev/null 2>&1; then
        break
    fi
    sleep 3
    echo -n "."
done
echo ""

echo ""
echo -e "${BOLD}${GREEN}✓ LexVault is running!${NC}"
echo ""
echo "  Open your browser to: ${BOLD}http://localhost:8080${NC}"
echo ""
echo "  To stop:    ${BOLD}$COMPOSE down${NC}"
echo "  To restart: ${BOLD}$COMPOSE up -d${NC}"
echo "  To view logs: ${BOLD}$COMPOSE logs -f app${NC}"
echo ""
echo "  Your data is stored in: ${BOLD}./data/${NC}"
echo "  Back up this directory to preserve all documents and work."
echo ""
