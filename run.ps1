# PowerShell script alternative to Makefile

param(
    [Parameter(Position=0)]
    [string]$Command = "help"
)

switch ($Command) {
    "up" {
        docker-compose up --build
    }
    "down" {
        docker-compose down
    }
    "build" {
        docker-compose build
    }
    "test" {
        Set-Location tests
        python test_idempotency.py
        python test_retry_dlq.py
        Set-Location ..
    }
    "clean" {
        docker-compose down -v
        docker system prune -f
    }
    "logs" {
        docker-compose logs -f
    }
    "logs-api" {
        docker-compose logs -f api
    }
    "logs-worker" {
        docker-compose logs -f worker
    }
    "logs-db" {
        docker-compose logs -f postgres
    }
    default {
        Write-Host "Usage: .\run.ps1 [up|down|build|test|clean|logs|logs-api|logs-worker|logs-db]"
        Write-Host ""
        Write-Host "Examples:"
        Write-Host "  .\run.ps1 up        - Start all services"
        Write-Host "  .\run.ps1 down      - Stop all services"
        Write-Host "  .\run.ps1 test      - Run tests"
        Write-Host "  .\run.ps1 logs-api  - View API logs"
    }
}
