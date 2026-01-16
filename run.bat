@echo off
REM Windows batch script alternative to Makefile

if "%1"=="up" (
    docker-compose up --build
) else if "%1"=="down" (
    docker-compose down
) else if "%1"=="build" (
    docker-compose build
) else if "%1"=="test" (
    cd tests
    python test_idempotency.py
    python test_retry_dlq.py
    cd ..
) else if "%1"=="clean" (
    docker-compose down -v
    docker system prune -f
) else if "%1"=="logs" (
    docker-compose logs -f
) else if "%1"=="logs-api" (
    docker-compose logs -f api
) else if "%1"=="logs-worker" (
    docker-compose logs -f worker
) else if "%1"=="logs-db" (
    docker-compose logs -f postgres
) else (
    echo Usage: run.bat [up^|down^|build^|test^|clean^|logs^|logs-api^|logs-worker^|logs-db]
    echo.
    echo Examples:
    echo   run.bat up        - Start all services
    echo   run.bat down      - Stop all services
    echo   run.bat test      - Run tests
    echo   run.bat logs-api  - View API logs
)
