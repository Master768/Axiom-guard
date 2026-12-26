$ErrorActionPreference = "Stop"

if (-not (Get-Command uvx -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv (required for zero-install uvx)..." -ForegroundColor Cyan
    irm https://astral.sh/uv/install.ps1 | iex
    $env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
}

Write-Host "Setting up AXIOM Guard in $PWD..." -ForegroundColor Cyan
uvx --from git+https://github.com/Master768/Axiom-guard axiom-init --target "$PWD" --plugin
Write-Host "Done! Restart or open your AI IDE in $PWD to use AXIOM Guard." -ForegroundColor Green
