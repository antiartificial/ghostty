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
        else if mkdir "$XDG_STATE_HOME/second" 2>/dev/null
            set tag TOP
        else
            set tag BOTTOM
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
    return subprocess.Popen([launcher,"--gtk-single-instance=false","--linux-cgroup=never","--command="+fish,"--keybind=f5=new_split:right","--keybind=f6=new_split:down","--keybind=f7=resize_split:left,110","--keybind=f8=resize_split:up,80"],stdout=(root/name).open("w"),stderr=subprocess.STDOUT)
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
    until(lambda:(state/"second").exists())
    time.sleep(.5); key("F7"); time.sleep(.4); key("F6")
    until(lambda:len(list(state.rglob("session.json"))) and "vertical" in next(state.rglob("session.json")).read_text())
    time.sleep(.5); key("F8")
    tags=("LEFT","TOP","BOTTOM")
    until(lambda:len(snapshots())==3)
    def layout():
        wins=json.loads(next(state.rglob("session.json")).read_text())["windows"]
        assert len(wins)==len(wins[0]["tabs"])==1
        nodes=wins[0]["tabs"][0]["nodes"]
        main=nodes[0]["split"]; sub=nodes[main["right"]]["split"]
        assert (main["layout"],sub["layout"])==("horizontal","vertical")
        ratios=(main["ratio"],sub["ratio"])
        assert all(abs(r-.5)>.04 for r in ratios), ratios
        panes=[nodes[i]["leaf"] for i in (main["left"],sub["left"],sub["right"])]
        assert all(pane["working_directory"]==str(root) for pane in panes)
        return ratios,{str(pane["id"]):tag for pane,tag in zip(panes,tags)}
    ratios,labels=layout()
    for pid,tag in labels.items():
        assert (tag+"-row-1-end").encode() in snapshots()[pid]
    print("Before SIGKILL", ratios, labels,flush=True)
    p.kill(); assert p.wait()==-signal.SIGKILL
    (state/"relaunch").touch()
    p=launch("restored.log")
    until(lambda:"restored session windows=1" in (root/"restored.log").read_text())
    until(focus); time.sleep(2)
    for child in d.screen().root.query_tree().children:
        if "ghostty" in str(child.get_wm_class()).lower() and child.get_attributes().map_state==X.IsViewable:
            g=child.get_geometry()
            for fraction,height,word in ((.17,.53,"leftclick"),(.43,.23,"topclick"),(.83,.47,"bottomclick")):
                xtest.fake_input(d,X.MotionNotify,x=g.x+int(fraction*g.width),y=g.y+int(height*g.height))
                xtest.fake_input(d,X.ButtonPress,1); xtest.fake_input(d,X.ButtonRelease,1)
                d.sync(); time.sleep(.2)
                for k in ["e","c","h","o","space",*word,"Return"]: key(k)
                time.sleep(.3)
    until(lambda:sum(b"NEW_FISH_" in v for v in snapshots().values())==3)
    for pid,tag in labels.items():
        data=snapshots()[pid]
        assert all(f"{tag}-row-{n}-end".encode() in data for n in range(1,121))
        assert tag.lower().encode()+b"click" in data
        for other in set(tags)-{tag}:
            assert (other+"-row-").encode() not in data and (other.lower()+"click").encode() not in data
        print(f"PASS {tag}: 120 original rows, positional input, fresh fish, zero sibling rows")
    assert layout()==(ratios,labels)
    print("PASS restored ratios and ordered pane IDs",ratios,labels)
finally:
    if p.poll() is None: p.terminate(); p.wait(timeout=10)
    x.terminate(); x.wait()
