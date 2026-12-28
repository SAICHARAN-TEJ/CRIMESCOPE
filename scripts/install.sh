#!/usr/bin/env bash
# Installs Markedline on a Linux server with Docker.
#
#   scripts/install.sh --address evidence.example.com --admin ana.berger --ai local
#   scripts/install.sh --address 10.0.0.5 --admin ana.berger --ai cloud --ai-key-file key.txt
#
#   --address     name or IP address that people type in the browser
#   --ai local    the AI runs here and nothing can leave (NVIDIA card, 8 GB or more)
#   --ai cloud    evidence text goes to the AI service of your choice (OpenRouter key)
#   --tls         internal (default), an e-mail address for Let's Encrypt, or
#                 "/certs/site.crt /certs/site.key" for your own files in ./certs
#   --admin       name of the first administrator, for example ana.berger
#   --prepare     only write .env, so you can read it before anything starts
#
# Safe to run again: an existing .env is kept.
set -euo pipefail
cd "$(dirname "$0")/.."

address="" ai="" key="" tls="internal" prepare="" admin_name=""
while [ $# -gt 0 ]; do
    case "$1" in
        --address) address="$2"; shift 2 ;;
        --ai) ai="$2"; shift 2 ;;
        --ai-key-file) key="$(tr -d '[:space:]' < "$2")"; shift 2 ;;
        --tls) tls="$2"; shift 2 ;;
        --prepare) prepare=1; shift ;;
        --admin) admin_name="$2"; shift 2 ;;
        *) sed -n '2,17p' "$0"; exit 1 ;;
    esac
done

fail() { echo "Stopped: $*" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || fail "Docker with the compose plugin is needed (https://docs.docker.com/engine/install/)"
docker info >/dev/null 2>&1 || fail "Docker does not answer. Is it running, and may this user use it?"

if [ ! -f .env ]; then
    [[ "$address" =~ ^[A-Za-z0-9.-]+$ ]] || fail "--address is missing or not a plain name or IP address"
    [ "$ai" = local ] || [ "$ai" = cloud ] || fail "--ai must be local or cloud"
    [ "$ai" = local ] || [ -n "$key" ] || fail "--ai cloud needs --ai-key-file with an OpenRouter key"
    [[ "$admin_name" =~ ^[a-z0-9][a-z0-9_.-]{2,31}$ ]] || fail "--admin is missing: a name for the first administrator, small letters and digits"
    [[ "$admin_name" != admin && "$admin_name" != root ]] || fail "--admin: choose a name that attackers do not try first"
    random() { openssl rand -hex "$1"; }
    pg="$(random 24)" admin="$(random 9)"
    files="docker-compose.yml:docker-compose.server.yml"
    [ "$ai" = cloud ] || files="$files:docker-compose.offline.yml"
    umask 077
    {
        echo "# Made by scripts/install.sh. Keep it secret and back it up."
        echo "COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-crimescope}"
        echo "COMPOSE_PATH_SEPARATOR=:"
        echo "COMPOSE_FILE=$files"
        echo "ENVIRONMENT=production"
        echo "LICENCE_KEY="
        echo "SITE_ADDRESS=$address"
        echo "TLS=$tls"
        echo "CORS_ORIGINS=https://$address"
        echo "MINIO_ENDPOINT_PUBLIC=$address"
        echo "MINIO_PUBLIC_SECURE=true"
        echo "JWT_SECRET=$(random 32)"
        echo "DATA_KEY=$(random 32)"
        echo "APP_DB_PASSWORD=$(random 24)"
        echo "REDIS_PASSWORD=$(random 24)"
        echo "ADMIN_USERNAME=$admin_name"
        echo "ADMIN_PASSWORD=$admin"
        echo "POSTGRES_PASSWORD=$pg"
        echo "NEO4J_PASSWORD=$(random 24)"
        echo "MINIO_ACCESS_KEY=cs$(random 8)"
        echo "MINIO_SECRET_KEY=$(random 24)"
        if [ "$ai" = local ]; then
            printf '%s\n' OPENROUTER_API_KEY=local LLM_BASE_URL=http://ai:11434/v1 \
                LLM_FAST_MODEL=crimescope LLM_REASONING_MODEL=crimescope LLM_VISION_MODEL=crimescope \
                LLM_REASONING_EFFORT=none LLM_MAX_INPUT_CHARS=24000 LLM_CONCURRENCY=1 PIPELINE_CONCURRENCY=1
        else
            echo "OPENROUTER_API_KEY=$key"
        fi
        cores="$(nproc)"
        echo "MEDIA_CPUS=$(( cores < 4 ? cores : 4 )).0"
    } > .env
    echo "Settings written to .env"
fi
mkdir -p certs
[ -z "$prepare" ] || exit 0
# From .env, so a second run finds what the first one made.
project="$(sed -n 's/^COMPOSE_PROJECT_NAME=//p' .env)"
[ -n "$project" ] || fail "COMPOSE_PROJECT_NAME is missing in .env"
models="${project}_ai_models"

if [ -f images.tar.gz ]; then
    echo "Loading the programs from this package"
    docker load -q -i images.tar.gz
    how=(--no-build --pull never)
else
    how=(--build)
fi

if grep -q offline .env; then
    if ! docker volume inspect $models >/dev/null 2>&1; then
        docker volume create --label com.docker.compose.project=$project \
            --label com.docker.compose.volume=ai_models $models >/dev/null
        if [ -f ai-model.tar ]; then
            echo "Unpacking the AI model"
            docker run --rm -i -v $models:/to --entrypoint tar ollama/ollama:0.40.21 -xf - -C /to < ai-model.tar
        else
            # Only now, once, with internet access. The running system has none.
            echo "Downloading the AI model from Hugging Face (6.6 GB)"
            docker run -d --rm --name $project-get-model -v $models:/root/.ollama \
                -v "$PWD/models:/models:ro" ollama/ollama:0.40.21 >/dev/null
            trap 'docker stop $project-get-model >/dev/null 2>&1 || true' EXIT
            sleep 3
            docker exec $project-get-model ollama create crimescope -f /models/Modelfile \
                || { docker stop $project-get-model >/dev/null; docker volume rm $models >/dev/null; fail "The model could not be downloaded. Run this again"; }
        fi
    fi
fi

echo "Starting. The first time takes a few minutes"
docker compose up -d --wait --wait-timeout 600 "${how[@]}" || fail "Not everything started. See: docker compose ps, docker compose logs"

address="$(sed -n 's/^SITE_ADDRESS=//p' .env)"
echo
echo "Ready: https://$address"
echo "Sign in as $(sed -n 's/^ADMIN_USERNAME=//p' .env) with the ADMIN_PASSWORD in .env. You set up a second step at once."
grep -q '^TLS=internal' .env && echo "Browsers warn once about the certificate made here. To stop that, use --tls or trust Caddy's root certificate."
exit 0
