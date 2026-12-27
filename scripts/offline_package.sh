#!/usr/bin/env bash
# Makes a folder that installs on a server without internet (Enterprise).
# Run it on a computer that has already run scripts/install.sh --ai local.
#
#   scripts/offline_package.sh /mnt/usb       about 14 GB
#
# On the server: check with "sha256sum -c SHA256SUMS", then run scripts/install.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
to="${1:?Where to?}/crimescope-offline"
mkdir -p "$to/scripts"
project="$(sed -n 's/^COMPOSE_PROJECT_NAME=//p' .env)"
export COMPOSE_PATH_SEPARATOR=: COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml:docker-compose.offline.yml
mapfile -t images < <(docker compose config --images | sort -u)
echo "Saving ${#images[@]} programs"
docker save "${images[@]}" | gzip -1 > "$to/images.tar.gz"
echo "Saving the AI model"
docker run --rm -v ${project:-crimescope}_ai_models:/from:ro --entrypoint tar ollama/ollama:0.40.21 -cf - -C /from . > "$to/ai-model.tar"
cp docker-compose*.yml LICENSE README.md .env.example "$to/"
cp -r server models "$to/"
cp scripts/install.sh scripts/backup.sh "$to/scripts/"
(cd "$to" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
echo "Ready: $to"
