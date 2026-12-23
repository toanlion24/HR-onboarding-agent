# Cai dat va chay HR Graph Assistant bang Docker tren Windows (PowerShell).
# Chay:  powershell -ExecutionPolicy Bypass -File setup.ps1
# Chay lai bao nhieu lan cung duoc: buoc nao da xong se duoc bo qua.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$Neo4jPassword = 'hr_agent_neo4j_2026'

function Say($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Run { & $args[0] $args[1..($args.Length - 1)]; if ($LASTEXITCODE -ne 0) { throw "Loi khi chay: $args" } }

docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host 'Docker chua chay. Hay mo Docker Desktop roi chay lai script nay.' -ForegroundColor Red; exit 1 }

if (-not (Test-Path .env)) { Say 'Tao file .env tu .env.example'; Copy-Item .env.example .env }

$envText = Get-Content .env -Raw
if ($envText -match '(?m)^GEMINI_API_KEY=replace-with-your-gemini-key') {
    $key = Read-Host 'Nhap GEMINI_API_KEY (lay tai https://aistudio.google.com/apikey)'
    if (-not $key) { Write-Host 'Can co khoa Gemini.' -ForegroundColor Red; exit 1 }
    $envText = $envText -replace '(?m)^GEMINI_API_KEY=.*$', "GEMINI_API_KEY=$key"
    [IO.File]::WriteAllText((Join-Path $PWD '.env'), $envText)
}

Say 'Khoi dong Neo4j'
Run docker compose up -d neo4j
for ($i = 0; $i -lt 60; $i++) {
    docker compose exec -T neo4j cypher-shell -u neo4j -p $Neo4jPassword 'RETURN 1' *> $null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep 3
}

Say 'Build image ung dung (lan dau mat 10-20 phut)'
Run docker compose build hr-agent

$out = docker compose exec -T neo4j cypher-shell -u neo4j -p $Neo4jPassword --format plain 'MATCH (c:Chunk) RETURN count(c)' 2>$null
$chunks = 0
if ($out) { [int]::TryParse((($out | Select-Object -Last 1) -replace '\D', ''), [ref]$chunks) | Out-Null }
if ($chunks -eq 0) {
    Say 'Dung do thi tu tai lieu (goi Gemini, co the mat lau; bi ngat thi chay lai script)'
    Run docker compose run --rm --no-deps hr-agent python -m scripts.reindex_graph
} else {
    Say "Do thi da co $chunks chunk, bo qua buoc dung do thi"
}

Say 'Khoi dong ung dung'
Run docker compose up -d hr-agent

Say 'Cho ung dung san sang (lan dau phai tai mo hinh embedding ~1 GB)'
for ($i = 0; $i -lt 120; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 http://localhost:8060/api/health | Out-Null
        if (-not (Test-Path data/vector_indexes/current)) {
            Say 'Dung chi muc cho che do RAG thuan'
            Run docker compose exec -T hr-agent python -m scripts.build_vector_index
        }
        Say 'Xong. Mo http://localhost:8060  (Neo4j Browser: http://localhost:7475)'
        Start-Process 'http://localhost:8060'
        exit 0
    } catch { Start-Sleep 5 }
}
Write-Host 'Ung dung chua tra loi sau 10 phut. Xem log: docker compose logs -f hr-agent' -ForegroundColor Yellow
exit 1
