# مستندات توسعه‌دهنده - سیستم رزرو آرایشگاه

## 📋 فهرست مطالب

1. [مقدمه](#مقدمه)
2. [معماری سیستم](#معماری-سیستم)
3. [پیش‌نیازها](#پیش‌نیازها)
4. [راه‌اندازی محیط توسعه](#راه‌اندازی-محیط-توسعه)
5. [ساختار پروژه](#ساختار-پروژه)
6. [تکنولوژی‌های استفاده‌شده](#تکنولوژی‌های-استفاده‌شده)
7. [Docker و کانتینری‌سازی](#docker-و-کانتینری‌سازی)
8. [مدیریت پایگاه‌داده](#مدیریت-پایگاه‌داده)
9. [تست‌ها](#تست‌ها)
10. [CI/CD](#ci-cd)
11. [استقرار در محیط تولید](#استقرار-در-محیط-تولید)
12. [نظارت و عیب‌یابی](#نظارت-و-عیب‌یابی)

---

## مقدمه

این پروژه یک سیستم کامل رزرو آرایشگاه است که با استفاده از بهترین تکنولوژی‌های روز طراحی شده. هدف اصلی این سیستم ارائه یک پلتفرم قابل اعتماد، مقیاس‌پذیر و قابل نگهداری برای مدیریت رزروهای آرایشگاه است.

### ویژگی‌های کلیدی:
- **مونو‌ریپو (Monorepo)**: تمام بخش‌های پروژه در یک مخزن
- **کانتینری‌سازی کامل**: استفاده از Docker برای همه سرویس‌ها
- **CI/CD خودکار**: پایپ‌لاین تست و استقرار خودکار
- **امنیت بالا**: مدیریت رازها و تنظیمات امنیتی
- **قابلیت مشاهده‌پذیری**: Health checks و لاگ‌گیری جامع

---

## معماری سیستم

### نمای کلی معماری:

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Nginx Proxy   │    │   Next.js Web   │    │  FastAPI API    │
│   (Production)  │────│   (Frontend)    │────│   (Backend)     │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                        │
                                                        │
                                               ┌─────────────────┐
                                               │  PostgreSQL DB  │
                                               │   (Database)    │
                                               │                 │
                                               └─────────────────┘
```

### لایه‌های سیستم:

1. **لایه ارائه (Presentation Layer)**
   - Next.js با TypeScript
   - Tailwind CSS برای استایل‌دهی
   - React Testing Library برای تست

2. **لایه API (API Layer)**
   - FastAPI با Python 3.12
   - SQLAlchemy ORM
   - Pydantic برای validation

3. **لایه داده (Data Layer)**
   - PostgreSQL 16
   - Alembic برای migration

4. **لایه زیرساخت (Infrastructure Layer)**
   - Docker containers
   - Docker Compose orchestration
   - Nginx reverse proxy

---

## پیش‌نیازها

### نرم‌افزارهای مورد نیاز:

1. **Docker Desktop** (نسخه 20.10+)
   ```bash
   # بررسی نسخه Docker
   docker --version
   docker-compose --version
   ```

2. **Git** (برای clone کردن پروژه)
   ```bash
   git --version
   ```

3. **Make** (اختیاری، برای راحتی کار)
   ```bash
   make --version
   ```

### برای توسعه محلی (اختیاری):

4. **Node.js** (نسخه 20+)
   ```bash
   node --version
   npm --version
   ```

5. **Python** (نسخه 3.12+)
   ```bash
   python --version
   ```

6. **Poetry** (برای مدیریت dependency های Python)
   ```bash
   poetry --version
   ```

---

## راه‌اندازی محیط توسعه

### گام ۱: دریافت کد

```bash
# کلون کردن پروژه
git clone https://github.com/sedmahdiyar/barber-reservation.git
cd barber-reservation
```

### گام ۲: پیکربندی متغیرهای محیطی

```bash
# کپی کردن فایل نمونه تنظیمات
cp .env.example .env

# ویرایش فایل تنظیمات
nano .env  # یا از ویرایشگر دلخواه استفاده کنید
```

### گام ۳: راه‌اندازی محیط توسعه

```bash
# استفاده از Make (توصیه می‌شود)
make dev

# یا استفاده مستقیم از Docker Compose
docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml up -d
```

### گام ۴: بررسی وضعیت سرویس‌ها

```bash
# بررسی سلامت سرویس‌ها
make health

# مشاهده لاگ‌ها
make logs
```

### دسترسی به برنامه:

- **وب‌سایت**: http://localhost:3000
- **API**: http://localhost:8000
- **مستندات API**: http://localhost:8000/docs
- **پایگاه‌داده**: localhost:5432

---

## ساختار پروژه

### درخت پوشه‌ها:

```
barber-reservation/
├── 📁 apps/                    # برنامه‌های اصلی
│   ├── 📁 web/                 # Frontend (Next.js)
│   │   ├── 📁 src/
│   │   │   ├── 📁 app/         # صفحات App Router
│   │   │   │   ├── 📁 api/     # API routes داخلی
│   │   │   │   ├── layout.tsx  # Layout اصلی
│   │   │   │   └── page.tsx    # صفحه اصلی
│   │   │   ├── 📁 components/  # کامپوننت‌های React
│   │   │   └── 📁 test/        # تنظیمات تست
│   │   ├── 📄 package.json
│   │   ├── 📄 vitest.config.ts
│   │   └── 📄 tailwind.config.js
│   └── 📁 api/                 # Backend (FastAPI)
│       ├── 📁 app/
│       │   ├── 📁 api/v1/      # مسیرهای API
│       │   ├── 📁 core/        # پیکربندی‌ها
│       │   ├── 📁 db/          # مدل‌های پایگاه‌داده
│       │   └── 📄 main.py      # نقطه ورود FastAPI
│       ├── 📁 alembic/         # Migration های پایگاه‌داده
│       ├── 📁 tests/           # تست‌های API
│       └── 📄 pyproject.toml   # تنظیمات Poetry
├── 📁 infra/                   # زیرساخت
│   ├── 📁 docker/              # فایل‌های Docker
│   │   ├── 📄 web.Dockerfile
│   │   ├── 📄 api.Dockerfile
│   │   ├── 📄 nginx.Dockerfile
│   │   ├── 📄 nginx.conf
│   │   └── 📁 secrets/         # رازهای تولید
│   ├── 📄 compose.yml          # Docker Compose اصلی
│   └── 📄 compose.override.yml # تنظیمات توسعه
├── 📁 .github/workflows/       # CI/CD
│   └── 📄 ci.yml
├── 📄 .env.example             # نمونه متغیرهای محیطی
├── 📄 Makefile                 # دستورات مفید
└── 📄 README.md
```

### توضیح هر بخش:

#### 📁 apps/web (Frontend)
- **Next.js 15+** با App Router
- **TypeScript** برای type safety
- **Tailwind CSS** برای استایل‌دهی
- **Vitest** و **React Testing Library** برای تست

#### 📁 apps/api (Backend)
- **FastAPI** برای API سریع و مدرن
- **SQLAlchemy** برای ORM
- **Alembic** برای migration های پایگاه‌داده
- **Pydantic** برای validation

#### 📁 infra (زیرساخت)
- **Docker files** برای کانتینری‌سازی
- **Compose files** برای orchestration
- **Nginx config** برای reverse proxy

---

## تکنولوژی‌های استفاده‌شده

### Frontend Stack:

| تکنولوژی | نسخه | هدف استفاده |
|-----------|------|-------------|
| Next.js | 15+ | React framework |
| TypeScript | 5+ | Type safety |
| Tailwind CSS | 4+ | Utility-first CSS |
| Vitest | 3+ | Unit testing |
| ESLint | 9+ | Code linting |
| Prettier | 3+ | Code formatting |

### Backend Stack:

| تکنولوژی | نسخه | هدف استفاده |
|-----------|------|-------------|
| FastAPI | 0.115+ | Modern Python API |
| SQLAlchemy | 2.0+ | Python ORM |
| Alembic | 1.14+ | Database migrations |
| Pydantic | 2+ | Data validation |
| Uvicorn | 0.32+ | ASGI server |
| pytest | 8+ | Testing framework |

### Database & Infrastructure:

| تکنولوژی | نسخه | هدف استفاده |
|-----------|------|-------------|
| PostgreSQL | 16 | Primary database |
| Docker | 20.10+ | Containerization |
| Docker Compose | 2.0+ | Container orchestration |
| Nginx | Alpine | Reverse proxy |

---

## Docker و کانتینری‌سازی

### ساختار کانتینرها:

#### 1. Web Container (Next.js)
```dockerfile
# Multi-stage build برای بهینه‌سازی اندازه
FROM node:20-alpine AS base
FROM base AS deps     # نصب dependencies
FROM base AS builder  # Build کردن برنامه
FROM base AS runner   # اجرای نهایی
```

**ویژگی‌ها:**
- Multi-stage build برای کاهش اندازه image
- Non-root user برای امنیت
- Standalone output برای بهینه‌سازی

#### 2. API Container (FastAPI)
```dockerfile
# Python 3.12 slim برای کاهش اندازه
FROM python:3.12-slim AS base
FROM base AS builder  # نصب Poetry dependencies
FROM python:3.12-slim AS production  # اجرای نهایی
```

**ویژگی‌ها:**
- Poetry برای مدیریت dependencies
- Virtual environment جداگانه
- Non-root user برای امنیت

#### 3. Database Container (PostgreSQL)
```yaml
# استفاده از official PostgreSQL image
postgres:16-alpine
```

**ویژگی‌ها:**
- Volume mapping برای persistence
- Health checks
- Environment-based configuration

#### 4. Nginx Container (Production Only)
```dockerfile
# Nginx Alpine برای reverse proxy
FROM nginx:alpine
```

**ویژگی‌ها:**
- Custom configuration
- Gzip compression
- Security headers

### Profiles در Docker Compose:

#### Development Profile:
```yaml
# فعال‌سازی: --profile dev
services:
  - db (با port mapping)
  - api (با hot reload)
  - web (با hot reload)
```

#### Production Profile:
```yaml
# فعال‌سازی: --profile prod
services:
  - db (بدون port mapping)
  - api (optimized)
  - web (optimized)
  - nginx (reverse proxy)
```

---

## مدیریت پایگاه‌داده

### Alembic Migrations:

#### ایجاد Migration جدید:
```bash
# ایجاد migration خودکار
make db-migration

# یا به صورت دستی
docker compose exec api alembic revision --autogenerate -m "توضیح تغییرات"
```

#### اعمال Migration ها:
```bash
# اعمال تمام migration های pending
make db-migrate

# یا به صورت دستی
docker compose exec api alembic upgrade head
```

#### مدیریت Database Schema:

**مدل نمونه User:**
```python
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
```

### دستورات مفید Database:

```bash
# دسترسی به shell پایگاه‌داده
make db-shell

# Reset کامل پایگاه‌داده (خطرناک!)
make db-reset

# Backup گیری از پایگاه‌داده
docker compose exec db pg_dump -U app barber_reservation > backup.sql

# Restore کردن backup
docker compose exec -i db psql -U app barber_reservation < backup.sql
```

---

## تست‌ها

### Frontend Tests (Vitest + RTL):

#### ساختار تست:
```typescript
// apps/web/src/app/__tests__/page.test.tsx
import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import Home from '../page'

describe('Home', () => {
  it('renders without crashing', () => {
    render(<Home />)
    expect(screen.getByText(/Get started/)).toBeInTheDocument()
  })
})
```

#### اجرای تست‌ها:
```bash
# تمام تست‌های frontend
make test-web

# تست‌ها در حالت watch
cd apps/web && npm run test:watch

# تست‌ها با UI
cd apps/web && npm run test:ui
```

### Backend Tests (pytest):

#### ساختار تست:
```python
# apps/api/tests/test_main.py
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["ok"] is True
```

#### اجرای تست‌ها:
```bash
# تمام تست‌های backend
make test-api

# تست‌ها با coverage
cd apps/api && poetry run pytest --cov=app

# تست‌ها در حالت verbose
cd apps/api && poetry run pytest -v
```

---

## CI/CD

### GitHub Actions Pipeline:

#### مراحل Pipeline:

1. **Test Web**
   - Setup Node.js
   - Install dependencies
   - Run ESLint
   - Check Prettier formatting
   - Run Vitest tests

2. **Test API**
   - Setup Python & Poetry
   - Setup PostgreSQL service
   - Install dependencies
   - Run Ruff (linter)
   - Run Black (formatter)
   - Run pytest

3. **Build & Push Images**
   - Login to GitHub Container Registry
   - Build Docker images
   - Push to registry with tags

#### تنظیمات مورد نیاز:

```yaml
# .github/workflows/ci.yml
env:
  REGISTRY: ghcr.io
  IMAGE_NAME_WEB: ${{ github.repository }}/web
  IMAGE_NAME_API: ${{ github.repository }}/api
```

#### Secrets مورد نیاز:
- `GITHUB_TOKEN` (خودکار)

---

## استقرار در محیط تولید

### آماده‌سازی Production:

#### 1. تولید رازهای امن:
```bash
# تولید password امن برای PostgreSQL
openssl rand -base64 32 > infra/docker/secrets/postgres_password.txt

# تولید secret key برای API
openssl rand -base64 32 > infra/docker/secrets/secret_key.txt
```

#### 2. پیکربندی متغیرهای محیطی:
```bash
# ویرایش .env برای production
ENVIRONMENT=production
NODE_ENV=production
DOMAIN=your-production-domain.com
```

#### 3. Build و راه‌اندازی:
```bash
# Build کردن images
make build-prod

# راه‌اندازی production stack
make prod
```

### تنظیمات امنیتی:

#### Nginx Security Headers:
```nginx
add_header X-Frame-Options DENY;
add_header X-Content-Type-Options nosniff;
add_header X-XSS-Protection "1; mode=block";
```

#### Docker Security:
- استفاده از non-root users
- محدود کردن capabilities
- Secrets management با Docker secrets

---

## نظارت و عیب‌یابی

### Health Checks:

#### API Health Check:
```bash
curl http://localhost:8000/healthz
# Response: {"ok": true, "database": "connected"}
```

#### Web Health Check:
```bash
curl http://localhost:3000/api/healthz
# Response: {"ok": true, "timestamp": "2024-01-01T00:00:00.000Z"}
```

### مدیریت لاگ‌ها:

```bash
# مشاهده تمام لاگ‌ها
make logs

# لاگ سرویس خاص
make logs-api
make logs-web
make logs-db

# لاگ‌ها به صورت realtime
docker compose logs -f --tail=100
```

### عیب‌یابی مسائل رایج:

#### 1. مشکل اتصال پایگاه‌داده:
```bash
# بررسی وضعیت PostgreSQL
docker compose ps db

# بررسی لاگ‌های پایگاه‌داده
make logs-db

# تست اتصال دستی
docker compose exec db psql -U app -d barber_reservation -c "SELECT 1;"
```

#### 2. مشکل Port Conflicts:
```bash
# بررسی پورت‌های در حال استفاده
lsof -i :3000
lsof -i :8000
lsof -i :5432

# تغییر پورت‌ها در .env
PORT_WEB=3001
PORT_API=8001
```

#### 3. مشکل Docker:
```bash
# بررسی وضعیت Docker
docker system info

# پاک‌سازی منابع
make clean

# Restart کامل
make down
make dev
```

### نظارت عملکرد:

```bash
# بررسی مصرف منابع containers
docker stats

# بررسی disk usage
docker system df

# بررسی network
docker network ls
docker network inspect barber-reservation_app_net
```

---

## نکات مهم برای توسعه‌دهندگان تازه‌کار

### 1. درک معماری:
- ابتدا README.md را کاملاً مطالعه کنید
- با ساختار monorepo آشنا شوید
- مفهوم containerization را درک کنید

### 2. محیط توسعه:
- همیشه از `make dev` برای شروع استفاده کنید
- قبل از commit، تست‌ها را اجرا کنید
- از health checks برای بررسی وضعیت استفاده کنید

### 3. مدیریت کد:
- از pre-commit hooks استفاده کنید
- کد را قبل از push format کنید
- تست‌های جدید برای feature های جدید بنویسید

### 4. عیب‌یابی:
- همیشه لاگ‌ها را بررسی کنید
- از `make health` برای بررسی سلامت استفاده کنید
- در صورت مشکل، services را restart کنید

### 5. بهترین practices:
- هرگز secrets را commit نکنید
- از environment variables استفاده کنید
- کد را clean و documented نگه دارید

---

## منابع اضافی

### مستندات رسمی:
- [Next.js Documentation](https://nextjs.org/docs)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Docker Documentation](https://docs.docker.com/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)

### ابزارهای مفید:
- [Docker Desktop](https://www.docker.com/products/docker-desktop)
- [VS Code](https://code.visualstudio.com/) با extensions مناسب
- [Postman](https://www.postman.com/) برای تست API
- [pgAdmin](https://www.pgadmin.org/) برای مدیریت PostgreSQL

### کتابخانه‌های مفید:
- [React Hook Form](https://react-hook-form.com/) برای forms
- [Zod](https://zod.dev/) برای validation
- [React Query](https://tanstack.com/query) برای data fetching
- [Zustand](https://zustand-demo.pmnd.rs/) برای state management

---

**نکته پایانی**: این مستند زنده است و با پیشرفت پروژه به‌روزرسانی می‌شود. اگر سوال یا پیشنهادی دارید، issue ایجاد کنید.
