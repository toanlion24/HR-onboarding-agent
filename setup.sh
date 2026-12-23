#!/usr/bin/env bash
# Cai dat va chay HR Graph Assistant bang Docker (macOS / Linux / Git Bash).
# Chay lai bao nhieu lan cung duoc: buoc nao da xong se duoc bo qua.
set -euo pipefail
cd "$(dirname "$0")"

NEO4J_PASSWORD=hr_agent_neo4j_2026

say() { printf '\n==> %s\n' "$*"; }

if ! docker info >/dev/null 2>&1; then
  echo "Docker chua chay. Hay mo Docker Desktop roi chay lai script nay." >&2
  exit 1
fi

if [ ! -f .env ]; then
  say "Tao file .env tu .env.example"
  cp .env.example .env
fi

if grep -q '^GEMINI_API_KEY=replace-with-your-gemini-key' .env; then
  printf 'Nhap GEMINI_API_KEY (lay tai https://aistudio.google.com/apikey): '
  read -r key
  [ -n "$key" ] || { echo "Can co khoa Gemini." >&2; exit 1; }
  tmp=$(mktemp)
  sed "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=${key}|" .env > "$tmp" && mv "$tmp" .env
fi

say "Khoi dong Neo4j"
docker compose up -d neo4j
for _ in $(seq 1 60); do
  docker compose exec -T neo4j cypher-shell -u neo4j -p "$NEO4J_PASSWORD" 'RETURN 1' >/dev/null 2>&1 && break
  sleep 3
done

say "Build image ung dung (lan dau mat 10-20 phut)"
docker compose build hr-agent

chunks=$(docker compose exec -T neo4j cypher-shell -u neo4j -p "$NEO4J_PASSWORD" --format plain \
  'MATCH (c:Chunk) RETURN count(c)' 2>/dev/null | tail -n 1 | tr -dc '0-9')
if [ "${chunks:-0}" -eq 0 ]; then
  say "Dung do thi tu tai lieu (goi Gemini, co the mat lau; bi ngat thi chay lai script)"
  docker compose run --rm --no-deps hr-agent python -m scripts.reindex_graph
else
  say "Do thi da co ${chunks} chunk, bo qua buoc dung do thi"
fi

say "Khoi dong ung dung"
docker compose up -d hr-agent

say "Cho ung dung san sang (lan dau phai tai mo hinh embedding ~1 GB)"
for _ in $(seq 1 120); do
  if curl -fsS http://localhost:8060/api/health >/dev/null 2>&1; then
    if [ ! -f data/vector_indexes/current ]; then
      say "Dung chi muc cho che do RAG thuan"
      docker compose exec -T hr-agent python -m scripts.build_vector_index
    fi
    say "Xong. Mo http://localhost:8060  (Neo4j Browser: http://localhost:7475)"
    exit 0
  fi
  sleep 5
done
echo "Ung dung chua tra loi sau 10 phut. Xem log: docker compose logs -f hr-agent" >&2
exit 1
