#!/bin/bash
set -eu
launcher=$(command -v "${GHOSTTY_RESTORE:-ghostty-restore}")
fish=$(command -v fish)
cd "$(mktemp -d)"
mkdir -p state config/fish
cat >config/fish/config.fish <<'FISH'
if status is-interactive
    if test -f "$XDG_STATE_HOME/second-launch"
        echo FRESH_SHELL_SECOND_LAUNCH
    else
        for i in (seq 1 120)
            echo ORIGINAL_SCROLLBACK_ROW_$i
        end
    end
end
FISH
export XDG_STATE_HOME=$PWD/state XDG_CONFIG_HOME=$PWD/config GDK_BACKEND=x11 LIBGL_ALWAYS_SOFTWARE=1 SHELL="$fish"
Xvfb -displayfd 3 -screen 0 1280x800x24 -nolisten tcp 3>display >xvfb.log 2>&1 &
xp=$!
pid=''
trap '[[ -z "$pid" ]] || kill "$pid" 2>/dev/null || :; kill "$xp" 2>/dev/null || :' EXIT
for i in {1..30}; do [[ -s display ]] && break; sleep .1; done
export DISPLAY=:$(cat display)
launch() { "$launcher" --gtk-single-instance=false --command="$fish" --linux-cgroup=never >"$1" 2>&1 & pid=$!; }
launch first.log
for i in {1..55}; do f=$(find state -name '*.vt' -print -quit); [[ -n "$f" ]] && break; kill -0 "$pid"; sleep 1; done
grep -aq ORIGINAL_SCROLLBACK_ROW_1 "$f"
old=$(stat -c %y "$f")
sleep 31
[[ $(stat -c %y "$f") = "$old" ]]
kill -KILL "$pid"; wait "$pid" || :
touch state/second-launch
launch second.log
for i in {1..55}; do grep -aq FRESH_SHELL_SECOND_LAUNCH "$f" && break; kill -0 "$pid"; sleep 1; done
grep -aq ORIGINAL_SCROLLBACK_ROW_1 "$f"
grep -aq ORIGINAL_SCROLLBACK_ROW_120 "$f"
grep -aq FRESH_SHELL_SECOND_LAUNCH "$f"
echo 'PASS: timer saved, idle file unchanged, new fish screen contains old scrollback and fresh output'
