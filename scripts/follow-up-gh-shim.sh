#!/usr/bin/env bash
# Pilot-only `gh` wrapper for Durable Task Follow-up phase 5.
#
# Copy it as `gh` into a directory that comes first on PATH when the scheduler
# is installed; the LaunchAgent then calls it instead of the real gh. Each call
# is logged *before* it is made, as
#
#   <utc time> TAB <caller pid> TAB <METHOD|CMD> TAB <api path|subcommand>
#
# and then the real gh is exec'd: stdout, stderr and the exit code are its own,
# and a call killed by mq-agent's 30 s timeout is still logged. The caller pid
# is the `mq-agent follow-up run` process, which groups the calls of one run.
# The pilot counts calls per observation and proves that every call was a GET.
# It is not installed by anything and is not part of mq-agent's runtime.
#
# Environment:
#   MQ_REAL_GH            the real gh (default: first gh on PATH outside this
#                         link's directory, then /opt/homebrew/bin, /usr/local/bin)
#   MQ_FOLLOW_UP_GH_LOG   log file (default ~/Library/Logs/mq/follow-up-gh-calls.log)
#
# Compatible with /bin/bash 3.2.

set -u

LOG="${MQ_FOLLOW_UP_GH_LOG:-$HOME/Library/Logs/mq/follow-up-gh-calls.log}"

# Resolve this script through any symlinks, to recognise a loop back to it.
self="$0"
while [ -L "$self" ]; do
  target="$(readlink "$self")"
  case "$target" in
    /*) self="$target" ;;
    *) self="$(dirname "$self")/$target" ;;
  esac
done
link_dir="$(cd "$(dirname "$0")" && pwd)"

is_self() { [ -f "$1" ] && cmp -s "$1" "$self"; }

find_real() {
  local dir candidate
  if [ -n "${MQ_REAL_GH:-}" ]; then
    printf '%s\n' "$MQ_REAL_GH"
    return
  fi
  local IFS=:
  for dir in $PATH /opt/homebrew/bin /usr/local/bin; do
    [ -n "$dir" ] || continue
    [ "$(cd "$dir" 2>/dev/null && pwd)" = "$link_dir" ] && continue
    candidate="$dir/gh"
    if [ -x "$candidate" ] && ! is_self "$candidate"; then
      printf '%s\n' "$candidate"
      return
    fi
  done
}

real="$(find_real)"
if [ -z "$real" ] || [ ! -x "$real" ]; then
  echo "follow-up-gh-shim: real gh not found; set MQ_REAL_GH" >&2
  exit 127
fi
if is_self "$real"; then
  echo "follow-up-gh-shim: refusing to call itself as the real gh ($real)" >&2
  exit 127
fi

# What the call does: the HTTP method for `gh api`, otherwise the subcommand.
kind="CMD"
what="${1:-}"
if [ "${1:-}" = "api" ]; then
  method=""
  fields=0
  what=""
  shift_args=("$@")
  i=1
  while [ "$i" -lt "${#shift_args[@]}" ]; do
    arg="${shift_args[$i]}"
    case "$arg" in
      -X|--method) i=$((i + 1)); method="${shift_args[$i]:-}" ;;
      --method=*) method="${arg#--method=}" ;;
      -X?*) method="${arg#-X}" ;;
      -f|-F|--field|--raw-field|--input) fields=1; i=$((i + 1)) ;;
      --field=*|--raw-field=*|--input=*|-f?*|-F?*) fields=1 ;;
      -H|--header|-q|--jq|-t|--template|--hostname|--cache|-p|--preview) i=$((i + 1)) ;;
      -*) ;;
      *) [ -z "$what" ] && what="$arg" ;;
    esac
    i=$((i + 1))
  done
  if [ -z "$method" ]; then
    if [ "$fields" -eq 1 ]; then method="POST"; else method="GET"; fi
  fi
  kind="$(printf '%s' "$method" | tr '[:lower:]' '[:upper:]')"
fi

(
  umask 077
  mkdir -p "$(dirname "$LOG")" 2>/dev/null &&
    printf '%s\t%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$PPID" \
      "$kind" "$what" >>"$LOG"
) 2>/dev/null || echo "follow-up-gh-shim: warning: cannot write $LOG" >&2

exec "$real" "$@"
