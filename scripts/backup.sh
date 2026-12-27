#!/usr/bin/env bash
# Saves every case, file, account and setting into one encrypted-by-you folder.
#
#   scripts/backup.sh /mnt/backups          makes /mnt/backups/crimescope-<date>/
#   scripts/backup.sh --restore <folder>    puts it back, replacing what is there now
#
# The system stops for the time of the copy, so all parts fit together.
# The folder contains evidence and passwords in readable form. Store it encrypted.
set -euo pipefail
cd "$(dirname "$0")/.."

VOLUMES="postgres_data neo4j_data minio_data redis_data"
IMAGE=redis:7-alpine   # already here, and has tar
project="$(docker compose config --format json | sed -n 's/^  "name": "\(.*\)",$/\1/p')"
[ -n "$project" ] || { echo "The project name was not found" >&2; exit 1; }

if [ "${1:-}" = --restore ]; then
    from="${2:?Which folder?}"
    (cd "$from" && sha256sum -c --quiet SHA256SUMS) || { echo "The backup is damaged. Nothing was changed" >&2; exit 1; }
    read -r -p "This replaces all current cases of '$project'. Type yes to go on: " answer
    [ "$answer" = yes ] || exit 1
    docker compose down
    for v in $VOLUMES; do
        docker run --rm -i -v "${project}_$v:/data" --entrypoint sh $IMAGE \
            -c 'find /data -mindepth 1 -delete && tar -xzf - -C /data' < "$from/$v.tar.gz"
    done
    [ -f .env ] || cp "$from/env" .env
    docker compose up -d --wait
    echo "Restored. Passwords in .env must be the ones from the time of the backup."
    exit 0
fi

to="${1:?Where to?}/crimescope-$(date +%Y%m%d-%H%M%S)"
umask 077
mkdir -p "$to"
docker compose stop
trap 'docker compose start' EXIT   # also when the copy fails
for v in $VOLUMES; do
    docker run --rm -v "${project}_$v:/data:ro" --entrypoint tar $IMAGE -czf - -C /data . > "$to/$v.tar.gz"
done
cp .env "$to/env"
(cd "$to" && sha256sum ./*.gz env > SHA256SUMS)
echo "Saved to $to"
