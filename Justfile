id := "io.github._0cwa.MAGDA"

build:
    flatpak run org.flatpak.Builder --ccache --force-clean --install-deps-from=flathub --repo=repo builddir {{id}}.yml

build-bundle: build
    flatpak build-bundle repo magda-x86_64.flatpak {{id}} master --runtime-repo=https://flathub.org/repo/flathub.flatpakrepo

check:
    bash tests/check.sh source

# Starts the installed app on the current DISPLAY.
check-installed:
    bash tests/check.sh installed
