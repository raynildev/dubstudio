#!/usr/bin/env bash
# Verify identity without printing email addresses or credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "$1" >&2; exit 1; }
case "${1:-}" in
    configure|commit|push) ;;
    *) fail 'Expected configure, commit or push' ;;
esac

[[ $(git rev-parse --show-toplevel) == "$PWD" ]] || fail 'Unexpected repository root'
account=$(gh api --hostname github.com user --jq '[.login,.id] | @tsv')
IFS=$'\t' read -r login id <<< "$account"
[[ $login == raynildev && $id =~ ^[1-9][0-9]*$ ]] || fail 'Wrong GitHub session'
email="$id+$login@users.noreply.github.com"
if [[ $1 == configure ]]; then
    git config --local user.useConfigOnly true
    git config --local user.name "$login"
    git config --local user.email "$email"
fi
[[ $(git config --local --get user.name) == "$login" &&
   $(git config --local --get user.email) == "$email" ]] || fail 'Check local identity'

for role in AUTHOR COMMITTER; do
    ident=$(git var "GIT_${role}_IDENT")
    [[ $ident == "$login <$email> "* ]] || fail "Unexpected $role"
done

if [[ $1 == push ]]; then
    repo=raynildev/dubstudio
    [[ $(git remote get-url --push --all origin) == "https://github.com/$repo.git" ]] ||
        fail 'Unexpected push destination'
    [[ $(gh api --hostname github.com "repos/$repo" --jq '.full_name, .visibility, .fork') == \
        "$(printf '%s\nprivate\nfalse' "$repo")" ]] || fail 'Check owner, visibility and fork status'
    git show --no-patch --format='%h %an / %cn' HEAD
fi
echo "Verified $login author and committer for $1"
