#!/usr/bin/env bash
set -eu
mkdir -p .deps
checkout() {
    if [ ! -d ".deps/$1/.git" ]; then
        git clone --depth 1 --branch "$3" "https://github.com/$2.git" ".deps/$1"
    fi
    if [ "$(git -C ".deps/$1" rev-parse HEAD)" != "$4" ]; then
        git -C ".deps/$1" fetch --depth 1 origin "$4"
        git -C ".deps/$1" checkout --detach "$4"
    fi
}
checkout cc65 cc65/cc65 V2.19 555282497c3ecf8b313d87d5973093af19c35bd5
checkout c64rom mist64/c64rom master 5af165d73077625cbb0ebde68c603d7927a6110f
make -C .deps/cc65/src -j4 ca65 ld65
command -v x64sc || { echo "Install VICE: sudo pacman -S vice"; exit 1; }
