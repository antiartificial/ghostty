import shutil, json, os, signal, subprocess, tempfile, time
from pathlib import Path
from Xlib import X, XK, display
from Xlib.ext import xtest

launcher = shutil.which(os.environ.get("GHOSTTY_RESTORE", "ghostty-restore"))
fish = shutil.which("fish")
if not launcher or not fish:
    raise SystemExit("ghostty-restore and fish must be available")
root = Path(tempfile.mkdtemp(prefix="ghostty-restore-test-"))
os.chdir(root)
print(root, flush=True)
state = root / "state"
config = root / "config"
(config / "fish").mkdir(parents=True)
state.mkdir(mode=0o700)
(config / "fish/config.fish").write_text("""
if status is-interactive
    if test -e "$XDG_STATE_HOME/relaunch"
        echo NEW_FISH_$fish_pid
    else
        if mkdir "$XDG_STATE_HOME/first" 2>/dev/null
            set tag LEFT
        else
            set tag RIGHT
        end
        for n in (seq 1 120)
            echo "$tag-row-$n-end"
        end
    end
end
""")
r,w=os.pipe()
x=subprocess.Popen(["Xvfb","-displayfd",str(w),"-screen","0","1280x800x24","-nolisten","tcp"],pass_fds=[w])
os.close(w)
os.environ.update(DISPLAY=":"+os.read(r,20).decode().strip(), XDG_STATE_HOME=str(state),XDG_CONFIG_HOME=str(config),GDK_BACKEND="x11",LIBGL_ALWAYS_SOFTWARE="1",SHELL=fish)
d=display.Display()
def launch(name):
    return subprocess.Popen([launcher,"--gtk-single-instance=false","--linux-cgroup=never","--command="+fish,"--keybind=f5=new_split:right","--keybind=f6=next_tab"],stdout=(root/name).open("w"),stderr=subprocess.STDOUT)
def key(name):
    for action in (X.KeyPress,X.KeyRelease):
        xtest.fake_input(d,action,d.keysym_to_keycode(XK.string_to_keysym(name)))
    d.sync()
def until(f,seconds=50):
    for _ in range(seconds*2):
        if f(): return
        assert p.poll() is None
        time.sleep(.5)
    raise AssertionError(f"Timed out: {f}")
def snapshots():
    return {f.stem:f.read_bytes() for f in state.rglob("*.vt")}
p=launch("first.log")
try:
    until(lambda:(state/"first").exists())
    def focus():
        for child in d.screen().root.query_tree().children:
            if "ghostty" in str(child.get_wm_class()).lower() and child.get_attributes().map_state==X.IsViewable:
                child.set_input_focus(X.RevertToParent,X.CurrentTime); d.sync(); return True
    until(focus)
    key("F5")
    until(lambda:len(snapshots())==2)
    before=snapshots()
    labels={}
    for pid,data in before.items():
        tag=next(t for t in ("LEFT","RIGHT") if (t+"-row-1-end").encode() in data)
        labels[pid]=tag
    assert set(labels.values())=={"LEFT","RIGHT"}
    tabs=json.loads(next(state.rglob("session.json")).read_text())["windows"][0]["tabs"]
    assert len(tabs)==1
    nodes=tabs[0]["nodes"]
    split=nodes[0]["split"]
    assert split["layout"]=="horizontal" and split["ratio"]==0.5
    for side in ("left","right"):
        pane=nodes[split[side]]["leaf"]
        assert pane["working_directory"]==str(root) and labels[str(pane["id"])]==side.upper()
    p.kill(); assert p.wait()==-signal.SIGKILL
    (state/"relaunch").touch()
    p=launch("restored.log")
    until(lambda:"restored session windows=1" in (root/"restored.log").read_text())
    until(focus); time.sleep(2)
    for child in d.screen().root.query_tree().children:
        if "ghostty" in str(child.get_wm_class()).lower() and child.get_attributes().map_state==X.IsViewable:
            g=child.get_geometry()
            for fraction,word in ((.25,"leftclick"),(.75,"rightclick")):
                xtest.fake_input(d,X.MotionNotify,x=g.x+int(fraction*g.width),y=g.y+g.height//2)
                xtest.fake_input(d,X.ButtonPress,1); xtest.fake_input(d,X.ButtonRelease,1)
                d.sync(); time.sleep(.2)
                for k in ["e","c","h","o","space",*word,"Return"]: key(k)
                time.sleep(.3)
    until(lambda:sum(b"NEW_FISH_" in v for v in snapshots().values())==2)
    for pid,tag in labels.items():
        data=snapshots()[pid]
        assert all(f"{tag}-row-{n}-end".encode() in data for n in range(1,121))
        assert tag.lower().encode()+b"click" in data
        other="LEFT" if tag=="RIGHT" else "RIGHT"
        assert (other+"-row-").encode() not in data and (other.lower()+"click").encode() not in data
        print(f"PASS {pid} {tag}: 120 original rows, fresh fish output, zero rows from sibling")
    after=json.loads(next(state.rglob("session.json")).read_text())["windows"]
    assert len(after)==1 and len(after[0]["tabs"])==1
    print("PASS: one window, one tab, both half-width panes received input on their original side")
finally:
    if p.poll() is None: p.terminate(); p.wait(timeout=10)
    x.terminate(); x.wait()
