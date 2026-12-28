#!/bin/sh
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec sh "$(dirname "$0")/start.sh"
