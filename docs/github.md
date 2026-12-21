# Private repository handoff

These are manual steps for an authenticated environment with writable Git metadata. No workflow runs them. Recheck AGENTS.md and stage only reviewed sources. GitHub CLI must be authorized on github.com for repository creation and Git transport. Never paste tokens into the repo or a chat.

1. Check the project root, existing remotes and [active account](https://cli.github.com/manual/gh_api). For an empty, uninitialized directory use `git init -b main`. Run `scripts/check-git.sh configure`. This derives [GitHub's noreply address](https://docs.github.com/en/account-and-profile/reference/email-addresses-reference) from the authenticated numeric ID and login. It changes local identity only.
2. Check for an existing repository and independently confirm ownership if present. Only when the name is unused run `gh repo create raynildev/dubstudio --private` ([CLI reference](https://cli.github.com/manual/gh_repo_create)). Verify owner, PRIVATE visibility and independent status. With no existing remote, run `git remote add origin https://github.com/raynildev/dubstudio.git`. Never replace a remote or push over existing history.
3. Inspect the exact staged diff and file list for secrets, attribution, private data and generated files. Run `git diff --cached --check` and `scripts/check-git.sh commit && git commit -m "Establish DubStudio A0 foundation and research"`.
4. Inspect every outgoing author and committer, message and diff locally (for a first push inspect all of HEAD). Keep authentic contributor credits. Run `scripts/check-git.sh push && git push -u origin HEAD:main`. This helper checks the current identity and remote. Reviewing the commits themselves is a separate requirement.
5. Confirm remote visibility again, compare the main SHA with the local commit, and check the actual Actions result. Never record a pass until it completes.

## A0.1 local CLI

On this VDS use the verified CLI under .local/bin. The project directory, including credential storage, must remain private to the VDS user. The .local directory is ignored and must never be staged. In an owner-controlled terminal use

```sh
source scripts/local-env.sh
export GH_CONFIG_DIR="$PWD/.local/gh-config"
gh auth login --hostname github.com --web --git-protocol https --skip-ssh-key --scopes workflow
gh api --hostname github.com user --jq .login
```

Decline any offer to configure Git globally. Keep the browser device code and credentials private. If the login is not raynildev stop. Use the same GH_CONFIG_DIR for all subsequent checks. After account verification, scope the Git credential helper to this repository with `git config --local credential.https://github.com.helper '!gh auth git-credential'`. Never use gh auth setup-git globally. Confirm credential storage is appropriate for the host. GitHub CLI may fall back to a local file if no keyring is available.

A0.1 authorizes the initial private push only. Check repository contents and ancestry before writing. The push workflow runs automatically. Match the workflow run head SHA to the pushed commit, inspect the job conclusion and verify visibility again. A passing local run is separate evidence.
