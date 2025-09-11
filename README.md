# Barber Reservation System

A modern, scalable barber reservation system built with Next.js, FastAPI, and PostgreSQL. This monorepo includes a complete DevOps setup with Docker, CI/CD, and comprehensive testing.

## 🏗️ Architecture

- **Frontend**: Next.js 15+ with TypeScript, Tailwind CSS, and App Router
- **Backend**: FastAPI with SQLAlchemy, Alembic, and Pydantic
- **Database**: PostgreSQL 16
- **Containerization**: Docker with multi-stage builds
- **Orchestration**: Docker Compose with dev/prod profiles
- **CI/CD**: GitHub Actions
- **Testing**: Vitest + React Testing Library (Frontend), pytest (Backend)
- **Code Quality**: ESLint, Prettier, Ruff, Black

## 📁 Project Structure

```
barber-reservation/
├── apps/
│   ├── web/                 # Next.js frontend
│   │   ├── src/
│   │   │   ├── app/         # App Router pages
│   │   │   ├── components/  # React components
│   │   │   └── test/        # Test setup
│   │   ├── package.json
│   │   └── vitest.config.ts
│   └── api/                 # FastAPI backend
│       ├── app/
│       │   ├── api/v1/      # API routes
│       │   ├── core/        # Configuration
│       │   ├── db/          # Database models & session
│       │   └── main.py      # FastAPI app
│       ├── alembic/         # Database migrations
│       ├── tests/           # API tests
│       └── pyproject.toml
├── infra/
│   ├── docker/
│   │   ├── web.Dockerfile
│   │   ├── api.Dockerfile
│   │   ├── nginx.Dockerfile
│   │   ├── nginx.conf
│   │   └── secrets/         # Production secrets
│   ├── compose.yml          # Main compose file
│   └── compose.override.yml # Development overrides
├── .github/workflows/
│   └── ci.yml              # CI/CD pipeline
├── .env.example            # Environment variables template
├── Makefile               # Common commands
└── README.md
```

## 🚀 Quick Start

### Prerequisites

- Docker and Docker Compose
- Node.js 20+ (for local development)
- Python 3.12+ (for local development)
- Make (optional, for convenience commands)

### 1. Clone and Setup

```bash
git clone <your-repo-url>
cd barber-reservation
cp .env.example .env
```

### 2. Start Development Environment

```bash
# Using Make (recommended)
make dev

# Or using Docker Compose directly
docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml up -d
```

### 3. Access the Application

- **Web Application**: http://localhost:3000
- **API Documentation**: http://localhost:8000/docs
- **API Health Check**: http://localhost:8000/healthz
- **Database**: localhost:5432

## 🛠️ Development

### Environment Variables

Copy `.env.example` to `.env` and configure:

```bash
# Application Configuration
PROJECT_NAME=barber-reservation
ORG_NAME=your-github-username
DOMAIN=app.barber-reservation.com
REGISTRY=ghcr.io/your-github-username

# Port Configuration
PORT_WEB=3000
PORT_API=8000
PORT_NGINX=8080

# Database Configuration
DB_NAME=barber_reservation
DB_USER=app
DB_PASSWORD=changeme123
POSTGRES_HOST=db
POSTGRES_PORT=5432

# API Configuration
SECRET_KEY=your-secret-key-here-generate-a-secure-one
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

### Database Migrations

```bash
# Create a new migration
make db-migration

# Apply migrations
make db-migrate

# Reset database (WARNING: deletes all data)
make db-reset

# Access database shell
make db-shell
```

### Testing

```bash
# Run all tests
make test

# Run frontend tests only
make test-web

# Run backend tests only
make test-api
```

### Code Quality

```bash
# Run linting
make lint

# Fix linting issues
make lint-fix

# Format code
make format

# Check formatting
make format-check
```

## 🏭 Production Deployment

### 1. Build Production Images

```bash
make build-prod
```

### 2. Configure Production Secrets

Edit the secret files in `infra/docker/secrets/`:

```bash
# Generate secure passwords
openssl rand -base64 32 > infra/docker/secrets/postgres_password.txt
openssl rand -base64 32 > infra/docker/secrets/secret_key.txt
```

### 3. Start Production Environment

```bash
make prod
```

### 4. Access Production Application

- **Application**: http://localhost:8080

## 🔍 Health Checks

The application includes comprehensive health checks:

```bash
# Check all services
make health

# Individual checks
curl http://localhost:8000/healthz  # API health
curl http://localhost:3000/api/healthz  # Web health
```

Expected responses:
- API: `{"ok": true, "database": "connected"}`
- Web: `{"ok": true, "timestamp": "2024-01-01T00:00:00.000Z"}`

## 📊 Monitoring and Logs

```bash
# View all logs
make logs

# View specific service logs
make logs-web
make logs-api
make logs-db
```

## 🧹 Maintenance

```bash
# Stop all services
make down

# Stop and remove volumes
make down-volumes

# Clean up Docker resources
make clean

# Clean up everything (including images)
make clean-all
```

## 🔧 Available Make Commands

```bash
make help                 # Show all available commands
make dev                  # Start development environment
make prod                 # Start production environment
make build-dev            # Build development images
make build-prod           # Build production images
make down                 # Stop all services
make logs                 # Show logs for all services
make db-migrate           # Run database migrations
make db-migration         # Create a new database migration
make db-reset             # Reset database
make test                 # Run all tests
make lint                 # Run linting for all projects
make format               # Format all code
make health               # Check health of all services
make clean                # Clean up Docker resources
```

## 🚨 Troubleshooting

### Common Issues

1. **Port conflicts**: Check if ports 3000, 8000, or 5432 are already in use
2. **Database connection issues**: Ensure PostgreSQL is healthy before starting other services
3. **Permission issues**: Make sure Docker daemon is running and you have proper permissions

### Debug Commands

```bash
# Check service status
docker compose -f infra/compose.yml -f infra/compose.override.yml ps

# View service logs
docker compose -f infra/compose.yml -f infra/compose.override.yml logs [service-name]

# Execute commands in running containers
docker compose -f infra/compose.yml -f infra/compose.override.yml exec api bash
docker compose -f infra/compose.yml -f infra/compose.override.yml exec web sh
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your changes
4. Run tests: `make test`
5. Run linting: `make lint`
6. Commit your changes: `git commit -m 'Add amazing feature'`
7. Push to the branch: `git push origin feature/amazing-feature`
8. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Next.js team for the amazing React framework
- FastAPI team for the high-performance Python API framework
- PostgreSQL team for the reliable database system
- Docker team for containerization technology
