# Linux scrollback restoration for Ghostty 1.3.1

The openSUSE x86_64 release archive contains a standalone install prefix.
Extract it to a directory you intend to keep. Run its `bin/ghostty-restore`, or
symlink that launcher into a directory on your PATH. For a desktop menu entry,
copy `org.local.GhosttyRestore.desktop` to your applications directory and make
sure the desktop session can find `ghostty-restore` on PATH.

The launcher enables the patched GTK session restore and sets a 10,000,000-byte
limit per pane. Every 30 seconds the application checks the contents and writes
changed snapshots. State is private to the user under
`$XDG_STATE_HOME/ghostty-restore` (default `~/.local/state/ghostty-restore`).
Reopening restores nested splits, divider ratios and saved output above new
shell prompts. Snapshots may contain sensitive terminal output.

For a source build, use the upstream Ghostty 1.3.1 build instructions and
Zig 0.15.2. Install the supplied launcher alongside the built ghostty binary.

## Restore checks

Install fish, Xvfb, dbus-run-session and Python Xlib. Set GHOSTTY_RESTORE to
the absolute path of the installed launcher or put ghostty-restore on PATH.
From this directory run:

```sh
dbus-run-session -- bash check-idle.sh
dbus-run-session -- python3 check-layout.py
dbus-run-session -- python3 check-nested.py
```

The checks use temporary state and an isolated X display. They kill only
the test instance. The nested check verifies both divider ratios, pane IDs,
click positions and all 120 tagged output lines per pane.
