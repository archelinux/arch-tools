# archelinux tools for Arch

These three commands can run on a plain Arch Linux system. Their original implementations ship with [archelinux](https://github.com/archelinux/archelinux). The source is licensed under GPL-3.0-only.

| Component | Purpose |
| --- | --- |
| `arche-waybar-github` | Show unread GitHub pull requests and issues in Waybar using the current user's GitHub CLI session. |
| `arche-waybar-status disk\|vpn\|gpu` | Show low disk space, active VPNs or GPU readings as Waybar JSON. Each indicator hides when it has nothing to report. |
| `arche-rollback PACKAGE` | Select the newest cached version older than the installed package and reinstall it with pacman. Reads the cache directories from pacman.conf. |
| `neovim-archevim` | The distro’s Neovim colorscheme and matching lualine theme. Select it with `:colorscheme archevim`. |

## Waybar

Sign in with `gh auth login --hostname github.com`. Your token needs read access to notifications. Put `custom/github` in the appropriate `modules-left`, `modules-center` or `modules-right` array, then add this object to your Waybar configuration:

```json
"custom/github": {
  "exec": "arche-waybar-github",
  "return-type": "json",
  "interval": 120,
  "hide-empty-text": true,
  "on-click": "xdg-open https://github.com/notifications"
}
```

Restart Waybar. An empty inbox hides the widget. `GH login` asks you to sign in. `GH ?` means the check failed; hover for details. The optional click action uses xdg-utils. For the other indicators use the same module format, a separate module name, and one of `arche-waybar-status disk`, `arche-waybar-status vpn` or `arche-waybar-status gpu` as the command.

## Cached rollback

Use `sudo arche-rollback PACKAGE` for a specific package with a known-good older archive in your pacman cache. The tool runs the pacman transaction immediately. Related libraries may need to be downgraded together. On archelinux, the maintenance package already provides the rollback command.

## Install on plain Arch

Install `base-devel` and Git, then clone this repository. In the corresponding directory under `aur/`, inspect the PKGBUILD and run `makepkg -si` as your regular user. Runtime dependencies come from Arch repositories. On archelinux, use the signed distro repository for the packages shipped by the distro.

## Updating an AUR package

Run the plain Arch packaging checks for a new release. Each `aur/<package>` directory contains only the files that belong in that AUR Git repository. From a clean checkout, split the recipe history and keep a copy of the exact packaging branch on GitHub:

```sh
pkg=arche-waybar-github
revision=$(git subtree split --prefix="aur/$pkg" HEAD)
git push origin "$revision:refs/heads/aur/$pkg"
```

Use an AUR maintainer account with its public SSH key registered. Fetch the AUR repository before pushing the recipe branch. If the remote has history, check that the update is a fast-forward. A preexisting package may have a different maintainer. Inspect that package and coordinate ownership before uploading. The AUR receives the recipe, checksum and .SRCINFO. GitHub hosts the released source. The [installation guide](https://archelinux.github.io/archelinux.org/wiki/arch-tools.html) includes Waybar configuration and authentication.

## Keeping AUR current

After a release, run this on a machine with Docker and an AUR maintainer key:

```sh
scripts/aur-sync.py --distro ../archelinux          # report and test-build
scripts/aur-sync.py --distro ../archelinux --push   # publish
```

It covers the recipes in `aur/` and the distro packages, whose AUR recipes are generated into `distro/` from the distro's `pkgs/` directory. A package is pushed only when its `pkgver` or `pkgrel` differs from AUR, so bump one of them with every change. Commit any updated files under `distro/`.

The `Sync AUR` workflow runs the same command with `--push` every six hours, after changes to `aur/` reach `main`, and on demand (`gh workflow run aur.yml`). It uses the `AUR_SSH_KEY` repository secret. The files under `distro/` are a reference copy; the workflow generates its own from the distro's `main`.
