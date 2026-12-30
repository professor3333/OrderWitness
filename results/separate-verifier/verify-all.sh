#!/bin/bash
# Verify the 18 published claims as this account, with its own key and its own container engine.
# Usage: bash verify-all.sh CONTROLLER_ACCOUNT [KIT] [OUT]
set -uo pipefail
controller=${1:?usage: verify-all.sh CONTROLLER_ACCOUNT [KIT] [OUT]}
kit=${2:-/Users/Shared/orderwitness}
out=${3:-/Users/Shared/orderwitness-verdicts}
code="$HOME/OrderWitness"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
stop() { echo "stopped: $*" >&2; exit 1; }

command -v uv >/dev/null || stop "uv is not on this account's PATH"
docker version --format 'engine {{.Server.Version}}' || stop "start OrbStack in this account first"
mkdir -p "$out" || stop "cannot write $out"

[ -d "$code" ] || git clone -q https://github.com/professor3333/OrderWitness.git "$code" || stop "clone failed"
cd "$code" || stop "no $code"
git checkout -q "$(cat "$kit/commit")" || stop "the declared commit is not in the clone"
uv sync --frozen -q || stop "could not install the tools"

[ -f "$HOME/.config/orderwitness-verifier/verifier.key" ] || uv run ow-verifier init || stop "no key"
uv run ow-verifier public-key > "$out/verifier.pub" || stop "no public key"
uv run ow-verifier doctor --controller-user "$controller" | tee "$out/doctor.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || [ -n "${REHEARSAL:-}" ] || stop "the separation check failed"

echo "loading the images"
docker load -q -i "$kit/images.tar" || stop "could not load the images"
for candidate in results/separate-verifier/candidates/*.candidate.json; do
  image=$(sed -n 's/^  "image": "\(sha256:[0-9a-f]*\)".*/\1/p' "$candidate")
  docker image inspect "$image" >/dev/null 2>&1 || stop "$image is not in this engine"
done

failed=0
for candidate in results/separate-verifier/candidates/*.candidate.json; do
  name=$(basename "$candidate" .candidate.json)
  project=${name%%-claim-*}; project=${project%%-control-*}
  [ -e "$out/$name.verdict.json" ] && { echo "$name: already done"; continue; }
  uv run ow-verifier verify --candidate "$candidate" --project "$kit/projects/$project" \
    --out "$out/$name.verdict.json" > "$out/$name.log" 2>&1
  status=$?   # 0: mechanism supported, 1: any other signed verdict, 2 and 3: nothing signed
  [ "$status" -le 1 ] || failed=$((failed + 1))
  echo "$name: $(head -1 "$out/$name.log")"
done
echo "done: $failed not signed; everything is in $out"
[ "$failed" -eq 0 ]
