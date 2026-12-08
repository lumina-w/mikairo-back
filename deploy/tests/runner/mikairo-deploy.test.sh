#!/usr/bin/env bash
# Tests deploy/runner/mikairo-deploy against throwaway git repositories: bad
# arguments are rejected, a back commit that is not on the environment's
# branch is refused, and valid calls run deploy.sh or deploy-front.sh with the
# right arguments. Needs bash and git only.
# Run: bash deploy/tests/runner/mikairo-deploy.test.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="${here%/tests/runner}/runner/mikairo-deploy"
T="$(mktemp -d /tmp/mikairo-deploy-test.XXXXXX)"
trap 'rm -rf "$T"' EXIT
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.test GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.test
DIGEST="sha256:$(printf 'b%.0s' $(seq 64))"
fail() { echo "FAIL: $*" >&2; exit 1; }

git init -q -b stg "$T/origin"
mkdir -p "$T/origin/deploy/scripts"
# shellcheck disable=SC2016 # $1, $2 and $(...) belong to the stub script, not to this shell
printf '#!/bin/sh\necho "back $1 $2 at $(git rev-parse HEAD)" > "%s/ran"\n' "$T" > "$T/origin/deploy/scripts/deploy.sh"
# shellcheck disable=SC2016 # $1 and $2 belong to the stub script
printf '#!/bin/sh\necho "front $1 $2" > "%s/ran"\n' "$T" > "$T/origin/deploy/scripts/deploy-front.sh"
chmod +x "$T/origin/deploy/scripts/"*.sh
git -C "$T/origin" add -A && git -C "$T/origin" commit -q -m stg
ON_STG="$(git -C "$T/origin" rev-parse HEAD)"
git -C "$T/origin" checkout -q -b feature
git -C "$T/origin" commit -q --allow-empty -m feature
OFF_STG="$(git -C "$T/origin" rev-parse HEAD)"
git -C "$T/origin" checkout -q stg
mkdir -p "$T/root/staging"
git clone -q "$T/origin" "$T/root/staging/mikairo-back"

run() { MIKAIRO_ROOT="$T/root" bash "$SCRIPT" "$@"; }

run 2>/dev/null && fail "accepted no arguments"
run db stg "$DIGEST" 2>/dev/null && fail "accepted component db"
run back dev "$ON_STG" "$DIGEST" 2>/dev/null && fail "accepted target dev"
run back stg "${ON_STG:0:7}" "$DIGEST" 2>/dev/null && fail "accepted a short sha"
run back stg "$ON_STG" "sha256:abc" 2>/dev/null && fail "accepted a bad digest"
run front stg "$ON_STG" "$DIGEST" 2>/dev/null && fail "accepted extra front arguments"
run back stg "$ON_STG; rm -rf /" "$DIGEST" 2>/dev/null && fail "accepted shell text in the sha"

run back stg "$OFF_STG" "$DIGEST" 2>/dev/null && fail "deployed a commit that is not on stg"
[ ! -e "$T/ran" ] || fail "deploy.sh ran for a commit off stg"

run back stg "$ON_STG" "$DIGEST" || fail "refused a commit on stg"
[ "$(cat "$T/ran")" = "back stg $DIGEST at $ON_STG" ] || fail "unexpected back deploy: $(cat "$T/ran")"

run front stg "$DIGEST" || fail "refused a front deploy"
[ "$(cat "$T/ran")" = "front stg $DIGEST" ] || fail "unexpected front deploy: $(cat "$T/ran")"

echo "mikairo-deploy: all tests passed"
