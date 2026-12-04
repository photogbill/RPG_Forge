"""Photoshop driven from the forge (BUILD 116 Part 2) — Windows only, through COM, with nothing to install.

How: Python writes an ExtendScript file (.jsx) and starts Windows' own script host (`cscript.exe`, part of Windows) on a
four-line JScript runner that does `new ActiveXObject("Photoshop.Application").DoJavaScriptFile(<the .jsx>)` and prints
what the script returns. ExtendScript and COM are what Adobe still documents for scripting Photoshop from outside it (UXP
scripts cannot be started from another program or take arguments; checked 2026-11-27 on developer.adobe.com:
"There are currently no plans to remove ExtendScript support from Photoshop"). No pywin32, no Python package.

The switch: Photoshop is driven only while the person has switched the bridge on (Home → Photoshop, or Workshop → Outside
tools), because he cannot use Photoshop while the forge has it. With it off, every call here refuses and says so — the
round trip (forge/roundtrip.py) is not driving: it only opens a file he asked to open. An assistant may switch it off,
never on.

Every script and its answer is kept in out/photoshop/runs/<stamp>/ (script.jsx, answer.txt), and every call is logged.
A script that fails is an error with Photoshop's own words; it never takes the queue down (each job fails alone).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

from forge import config as cfgmod
from forge.log import get

log = get("photoshop")

WINDOWS_ONLY = "Photoshop is driven on Windows only for now — on this computer the bridge shows its state and does nothing."
OFF = ("The Photoshop bridge is switched off, so the forge does not touch Photoshop. Switch it on (Home → Photoshop) when "
       "you are not using Photoshop yourself.")


class PhotoshopError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ the switch
def switch_file(cfg: dict) -> Path:
    return Path(cfg.get("_root") or cfgmod.ROOT) / "local" / "photoshop_switch.json"


def switch(cfg: dict) -> dict:
    try:
        return json.loads(switch_file(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"on": False}


def is_on(cfg: dict) -> bool:
    return bool(switch(cfg).get("on"))


def set_switch(cfg: dict, on: bool, who: str) -> dict:
    from forge.suite import settings
    if not who:
        raise PhotoshopError("say who you are first")
    if on and settings.is_assistant(who):
        raise PhotoshopError("only the person switches the Photoshop bridge on (he may be using Photoshop himself); "
                             "an assistant may only switch it off")
    d = {"on": bool(on), "by": who, "at": datetime.now().isoformat(timespec="seconds")}
    p = switch_file(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    log.info("photoshop bridge switched %s by %s", "ON" if on else "off", who)
    return d


def need_on(cfg: dict, any_os: bool = False) -> None:
    if os.name != "nt" and not any_os:
        raise PhotoshopError(WINDOWS_ONLY)
    if not is_on(cfg):
        raise PhotoshopError(OFF)


# ------------------------------------------------------------------------------------------------ running a script
RUNNER = r"""// the forge's Photoshop runner (BUILD 116): run one .jsx in Photoshop through COM and print its answer
var app = new ActiveXObject("Photoshop.Application");
var answer = app.DoJavaScriptFile(WScript.Arguments(0), null, 1);
WScript.StdOut.Write(String(answer));
"""

PRELUDE = r"""#target photoshop
function _q(s){return '"'+String(s).replace(/\\/g,'\\\\').replace(/"/g,'\\"').replace(/\r/g,'\\r').replace(/\n/g,'\\n').replace(/\t/g,'\\t')+'"'}
function J(v){if(v===null||v===undefined)return 'null';var t=typeof v;if(t=='number')return isFinite(v)?String(v):'null';
 if(t=='boolean')return String(v);if(t=='string')return _q(v);
 if(v instanceof Array){var a=[];for(var i=0;i<v.length;i++)a.push(J(v[i]));return '['+a.join(',')+']'}
 var o=[];for(var k in v){if(v.hasOwnProperty(k))o.push(_q(k)+':'+J(v[k]))}return '{'+o.join(',')+'}'}
function cT(s){return charIDToTypeID(s)} function sT(s){return stringIDToTypeID(s)}
function openFile(p){return app.open(new File(p))}
function savePNG(doc,p){var o=new PNGSaveOptions();o.compression=6;doc.saveAs(new File(p),o,true,Extension.LOWERCASE)}
function savePSD(doc,p){var o=new PhotoshopSaveOptions();o.layers=true;o.embedColorProfile=true;doc.saveAs(new File(p),o,true,Extension.LOWERCASE)}
function closeNoSave(doc){try{doc.close(SaveOptions.DONOTSAVECHANGES)}catch(e){}}
var ARGS = %(args)s;
"""

EPILOGUE = r"""
var _old = app.displayDialogs; app.displayDialogs = DialogModes.NO; var _out;
try { _out = 'OK' + J(main(ARGS)); } catch (e) { _out = 'ERR' + J({error: String(e), line: e.line}); }
app.displayDialogs = _old;
_out;
"""


def runs_dir(cfg: dict) -> Path:
    return cfgmod.path_of(cfg, "out") / "photoshop" / "runs"


def _cscript() -> str:
    sysroot = os.environ.get("SystemRoot") or r"C:\Windows"
    return str(Path(sysroot) / "System32" / "cscript.exe")


def run(cfg: dict, body: str, args: dict, timeout: float = 600, runner=None) -> dict:
    """Run one script in Photoshop. `body` defines `function main(ARGS){... return {...}}`. Returns main's answer.
    `runner(cmd, timeout) -> (returncode, stdout, stderr)` is for tests (a stand-in for Photoshop)."""
    need_on(cfg, any_os=runner is not None)          # the switch holds for the stand-in too; only the OS check is lifted
    if runner is None:
        ensure_photoshop(cfg)
    _exe, major = chosen(cfg) if runner is None else (None, None)
    d = runs_dir(cfg) / f"{datetime.now():%Y%m%d-%H%M%S-%f}"
    d.mkdir(parents=True, exist_ok=True)
    check = (f"if (parseInt(app.version, 10) != {int(major)}) throw new Error('Photoshop ' + app.version + ' answered, not "
             f"version {int(major)} (the one the forge drives): close the other Photoshop');") if major else ""
    js = PRELUDE % {"args": json.dumps(args, ensure_ascii=True)} + body + EPILOGUE.replace("try { _out", "try { " + check + " _out", 1)
    (d / "script.jsx").write_text(js, encoding="utf-8")
    (d / "runner.js").write_text(RUNNER, encoding="ascii")
    cmd = [_cscript(), "//nologo", "//E:JScript", str(d / "runner.js"), str(d / "script.jsx")]
    t0 = time.time()
    try:
        rc, out, err = (runner or _run)(cmd, timeout)
    except subprocess.TimeoutExpired:
        (d / "answer.txt").write_text(f"stopped after {timeout:.0f} s", encoding="utf-8")
        raise PhotoshopError(f"Photoshop did not answer within {timeout:.0f} s — it may be showing a dialog; look at it. "
                             f"The script is {d / 'script.jsx'}")
    (d / "answer.txt").write_text(f"exit {rc}\n--- out\n{out}\n--- err\n{err}", encoding="utf-8")
    log.info("photoshop: %s ran in %.1f s (exit %s)", d.name, time.time() - t0, rc)
    out = (out or "").strip()
    if rc != 0 or not out.startswith(("OK", "ERR")):
        raise PhotoshopError("Photoshop could not be reached through COM: " + ((err or out).strip()[:600] or f"exit {rc}")
                             + " — is Photoshop installed and has it been started once (so Windows knows it)?")
    ans = json.loads(out[3:] if out.startswith("ERR") else out[2:])
    if out.startswith("ERR"):
        raise PhotoshopError(f"Photoshop said: {ans.get('error')} (script line {ans.get('line')}; {d / 'script.jsx'})")
    return ans


def _run(cmd, timeout):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return p.returncode, p.stdout, p.stderr


# ------------------------------------------------------------------------------------------------ the scripts
JS_STATUS = r"""
function main(A){return {version: app.version, name: app.name, documents: app.documents.length}}
"""

JS_ACTIONS = r"""
function main(A){
  var out=[]; for (var i=1; i<500; i++){
    var ref=new ActionReference(); ref.putIndex(cT("ASet"), i); var d;
    try { d=executeActionGet(ref) } catch(e) { break }
    var n = d.hasKey(cT("NmbC")) ? d.getInteger(cT("NmbC")) : 0; var acts=[];
    for (var j=1; j<=n; j++){ var r2=new ActionReference(); r2.putIndex(cT("Actn"), j); r2.putIndex(cT("ASet"), i);
      try { acts.push(executeActionGet(r2).getString(cT("Nm  "))) } catch(e) {} }
    out.push({set: d.getString(cT("Nm  ")), actions: acts});
  }
  return {sets: out};
}
"""

JS_ACTION_FOLDER = r"""
function main(A){
  var done=[], failed=[];
  for (var i=0; i<A.files.length; i++){
    var src=A.files[i], dst=A.outs[i], doc=null;
    try {
      doc=openFile(src); var before=app.documents.length;
      app.doAction(A.action, A.set);
      if (app.documents.length>0){ savePNG(app.activeDocument, dst); }
      done.push(dst);
    } catch(e) { failed.push({file: src, error: String(e)}); }
    while (app.documents.length>0 && A.close_all) { closeNoSave(app.activeDocument); }
  }
  return {done: done, failed: failed};
}
"""

JS_ALPHA = r"""
function main(A){
  var doc=openFile(A.input);
  try {
    if (doc.mode != DocumentMode.RGB) doc.changeMode(ChangeMode.RGB);
    if (doc.layers.length>1) doc.flatten();
    var L=doc.activeLayer; if (L.isBackgroundLayer) L.isBackgroundLayer=false;
    var d=new ActionDescriptor(); d.putBoolean(sT("sampleAllLayers"), false);
    executeAction(sT("autoCutout"), d, DialogModes.NO);                    // Select > Subject
    if (A.feather>0) doc.selection.feather(A.feather);
    doc.selection.invert(); doc.selection.clear(); doc.selection.deselect();
    savePNG(doc, A.output);
    return {output: A.output, width: doc.width.as("px"), height: doc.height.as("px")};
  } finally { closeNoSave(doc); }
}
"""

JS_FILL = r"""
function main(A){
  var m=openFile(A.mask); m.flatten(); if (m.mode!=DocumentMode.GRAYSCALE) m.changeMode(ChangeMode.GRAYSCALE);
  m.selection.selectAll(); m.selection.copy(); closeNoSave(m);
  var doc=openFile(A.input);
  try {
    if (doc.layers.length>1) doc.flatten();
    var ch=doc.channels.add(); ch.name="forge mask"; doc.activeChannels=[ch]; doc.paste();
    doc.activeChannels=doc.componentChannels; doc.selection.load(ch); ch.remove();
    if (A.expand>0) doc.selection.expand(A.expand);
    var d=new ActionDescriptor(); d.putEnumerated(cT("Usng"), cT("FlCn"), sT("contentAware"));
    d.putUnitDouble(cT("Opct"), cT("#Prc"), 100); d.putEnumerated(cT("Md  "), cT("BlnM"), cT("Nrml"));
    executeAction(cT("Fl  "), d, DialogModes.NO);                          // Edit > Fill > Content-Aware
    doc.selection.deselect(); savePNG(doc, A.output);
    return {output: A.output};
  } finally { closeNoSave(doc); }
}
"""

JS_LAYERS_OUT = r"""
function main(A){
  var doc=openFile(A.layers[0].file); doc.activeLayer.isBackgroundLayer && (doc.activeLayer.isBackgroundLayer=false);
  doc.activeLayer.name=A.layers[0].name;
  try {
    for (var i=1;i<A.layers.length;i++){ var s=openFile(A.layers[i].file); var dup=s.activeLayer.duplicate(doc, ElementPlacement.PLACEATBEGINNING);
      closeNoSave(s); app.activeDocument=doc; doc.activeLayer.name=A.layers[i].name; }
    savePSD(doc, A.output); return {output: A.output, layers: doc.layers.length};
  } finally { closeNoSave(doc); }
}
"""

JS_LAYERS_BACK = r"""
function main(A){
  var doc=openFile(A.input); var out=[];
  try {
    var n=doc.artLayers.length; var vis=[]; for (var i=0;i<n;i++) vis.push(doc.artLayers[i].visible);
    for (var i=0;i<n;i++){ for (var j=0;j<n;j++) doc.artLayers[j].visible=(j==i);
      var p=A.folder+"/"+(i+1)+"_"+doc.artLayers[i].name.replace(/[^A-Za-z0-9_\-]+/g,"_")+".png"; savePNG(doc, p);
      out.push({name: doc.artLayers[i].name, file: p}); }
    return {layers: out};
  } finally { closeNoSave(doc); }
}
"""

JS_EXPAND = r"""
function main(A){
  var doc=openFile(A.input);
  try {
    if (doc.layers.length>1) doc.flatten();
    var L=doc.activeLayer; if (L.isBackgroundLayer) L.isBackgroundLayer=false;
    var w=doc.width.as("px"), h=doc.height.as("px");
    doc.resizeCanvas(UnitValue(Math.round(w*(1+A.left+A.right)),"px"), UnitValue(Math.round(h*(1+A.top+A.bottom)),"px"), AnchorPosition.MIDDLECENTER);
    if (A.left!=A.right || A.top!=A.bottom) {
      L.translate(UnitValue(Math.round(w*(A.left-A.right)/2),"px"), UnitValue(Math.round(h*(A.top-A.bottom)/2),"px"));
    }
    var r=new ActionReference(); r.putProperty(cT("Chnl"), cT("fsel"));          // select the empty border
    var d=new ActionDescriptor(); d.putReference(cT("null"), r);
    var t=new ActionReference(); t.putEnumerated(cT("Chnl"), cT("Chnl"), cT("Trsp")); d.putReference(cT("T   "), t);
    executeAction(cT("setd"), d, DialogModes.NO); doc.selection.invert();
    var g=new ActionDescriptor(); var gr=new ActionReference(); gr.putEnumerated(cT("Dcmn"), cT("Ordn"), cT("Trgt"));
    g.putReference(cT("null"), gr); g.putString(sT("prompt"), A.prompt || "");
    g.putString(sT("serviceID"), "clio"); g.putEnumerated(sT("workflow"), sT("workflow"), sT("out_painting"));
    executeAction(sT("syntheticFill"), g, DialogModes.NO);                    // Generative Fill (online, credits)
    doc.selection.deselect(); savePNG(doc, A.output);
    return {output: A.output, width: doc.width.as("px"), height: doc.height.as("px")};
  } finally { closeNoSave(doc); }
}
"""


def status(cfg: dict, runner=None) -> dict:
    return run(cfg, JS_STATUS, {}, timeout=180, runner=runner)


def action_sets(cfg: dict, runner=None) -> list[dict]:
    """His recorded Actions, by set, read from Photoshop's own Actions panel."""
    return run(cfg, JS_ACTIONS, {}, timeout=120, runner=runner).get("sets") or []


def _p(p) -> str:
    return str(Path(p).resolve()).replace("\\", "/")      # ExtendScript's File() takes forward slashes on Windows too


# ------------------------------------------------------------------------------------------------ an edit recipe (BUILD 116, the forge drives)
# ps_edit: a list of steps an assistant writes, run in one Photoshop session on one picture. Only these ops exist; every
# number is checked in Python (jobs.check_steps) before a script is written, so no free code ever reaches Photoshop.
JS_EDIT = r"""
function rect(doc,r){var W=doc.width.as("px"),H=doc.height.as("px");var x=r.x,y=r.y,w=r.w,h=r.h;
  if(r.fraction){x*=W;y*=H;w*=W;h*=H}return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]}
function loadMask(doc,p){var m=openFile(p);m.flatten();if(m.mode!=DocumentMode.GRAYSCALE)m.changeMode(ChangeMode.GRAYSCALE);
  m.selection.selectAll();m.selection.copy();closeNoSave(m);app.activeDocument=doc;
  var ch=doc.channels.add();doc.activeChannels=[ch];doc.paste();doc.activeChannels=doc.componentChannels;doc.selection.load(ch);ch.remove()}
function unlock(L){if(L.isBackgroundLayer)L.isBackgroundLayer=false}
function main(A){
  var doc=openFile(A.input); var did=[];
  try {
    if (doc.mode!=DocumentMode.RGB) doc.changeMode(ChangeMode.RGB);
    if (doc.layers.length>1) doc.flatten();
    for (var i=0;i<A.steps.length;i++){ var s=A.steps[i]; var L=doc.activeLayer;
      if (s.op=="auto_tone") L.autoLevels();
      else if (s.op=="auto_contrast") L.autoContrast();
      else if (s.op=="levels") L.adjustLevels(s.black,s.white,s.gamma,0,255);
      else if (s.op=="brightness_contrast") L.adjustBrightnessContrast(s.brightness,s.contrast);
      else if (s.op=="hue_saturation"){var d=new ActionDescriptor();d.putBoolean(cT("Clrz"),false);var l=new ActionList();var a=new ActionDescriptor();
        a.putInteger(cT("H   "),s.hue);a.putInteger(cT("Strt"),s.saturation);a.putInteger(cT("Lght"),s.lightness);l.putObject(cT("Hst2"),a);
        d.putList(cT("Adjs"),l);executeAction(cT("HStr"),d,DialogModes.NO);}
      else if (s.op=="unsharp") L.applyUnSharpMask(s.amount,s.radius,s.threshold);
      else if (s.op=="gaussian_blur") L.applyGaussianBlur(s.radius);
      else if (s.op=="median") L.applyMedianNoise(s.radius);
      else if (s.op=="select_all") doc.selection.selectAll();
      else if (s.op=="select_rect") doc.selection.select(rect(doc,s), s.add?SelectionType.EXTEND:SelectionType.REPLACE);
      else if (s.op=="select_mask") loadMask(doc,s.mask);
      else if (s.op=="select_subject"){var d2=new ActionDescriptor();d2.putBoolean(sT("sampleAllLayers"),false);executeAction(sT("autoCutout"),d2,DialogModes.NO);}
      else if (s.op=="invert") doc.selection.invert();
      else if (s.op=="deselect") doc.selection.deselect();
      else if (s.op=="feather") doc.selection.feather(s.px);
      else if (s.op=="expand") doc.selection.expand(s.px);
      else if (s.op=="contract") doc.selection.contract(s.px);
      else if (s.op=="content_aware_fill"){var f=new ActionDescriptor();f.putEnumerated(cT("Usng"),cT("FlCn"),sT("contentAware"));
        f.putUnitDouble(cT("Opct"),cT("#Prc"),100);f.putEnumerated(cT("Md  "),cT("BlnM"),cT("Nrml"));executeAction(cT("Fl  "),f,DialogModes.NO);}
      else if (s.op=="fill_color"){var c=new SolidColor();c.rgb.red=s.rgb[0];c.rgb.green=s.rgb[1];c.rgb.blue=s.rgb[2];doc.selection.fill(c);}
      else if (s.op=="clear"){unlock(L);doc.selection.clear();}
      else if (s.op=="generative_fill"){var g=new ActionDescriptor();var gr=new ActionReference();gr.putEnumerated(cT("Dcmn"),cT("Ordn"),cT("Trgt"));
        g.putReference(cT("null"),gr);g.putString(sT("prompt"),s.prompt);g.putString(sT("serviceID"),"clio");
        g.putEnumerated(sT("workflow"),sT("workflow"),sT("in_painting"));executeAction(sT("syntheticFill"),g,DialogModes.NO);
        if (doc.layers.length>1) doc.flatten();}
      else if (s.op=="crop") doc.crop(rect(doc,s)[0].concat(rect(doc,s)[2]));
      else if (s.op=="resize") doc.resizeImage(UnitValue(s.w,"px"),UnitValue(s.h,"px"));
      else if (s.op=="action"){app.doAction(s.action,s.set);app.activeDocument=doc;if(doc.layers.length>1)doc.flatten();}
      did.push(s.op);
    }
    try { doc.selection.deselect(); } catch(e) {}
    savePNG(doc, A.output);
    return {output: A.output, did: did, width: doc.width.as("px"), height: doc.height.as("px")};
  } finally { closeNoSave(doc); }
}
"""


# ------------------------------------------------------------------------------------------------ which Photoshop
def chosen(cfg: dict) -> tuple[str | None, int | None]:
    """The Photoshop the forge drives: the first of the tool list's paths that exists (2027 first), and the version
    number it answers with (Photoshop 2027 is 28.x, 2026 is 27.x: the year less 1999)."""
    from forge import roundtrip
    import re as _re
    try:
        t = roundtrip.tool_record(cfg, "photoshop")
    except Exception:  # noqa: BLE001
        return None, None
    m = _re.search(r"(20\d\d)", t.get("name") or "")
    return t.get("exe"), (int(m.group(1)) - 1999) if m else None


def _running_paths() -> list[str]:
    """The full paths of every Photoshop.exe running now (Windows' own PowerShell; nothing installed)."""
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-Process Photoshop -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                           capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [ln.strip() for ln in (p.stdout or "").splitlines() if ln.strip()]
    except Exception:  # noqa: BLE001
        return []


def ensure_photoshop(cfg: dict, wait: float = 180) -> None:
    """Make sure the chosen Photoshop is the one that answers: start it if no Photoshop is open; refuse in plain words if
    another version is open (COM talks to whichever is running)."""
    exe, _major = chosen(cfg)
    if not exe:
        raise PhotoshopError("Photoshop is not where forge/tools/registry.json looks")
    running = _running_paths()
    if running and not any(Path(r).resolve() == Path(exe).resolve() for r in running):
        raise PhotoshopError(f"another Photoshop is open ({running[0]}); the forge drives {exe}. Close the other one and "
                             "the forge starts the right one by itself next time")
    if not running:
        log.info("photoshop: starting %s", exe)
        subprocess.Popen([exe], close_fds=True)
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(5)
            if _running_paths():
                time.sleep(20)            # its window is up; give its scripting a moment more
                return
        raise PhotoshopError(f"{exe} did not start within {wait:.0f} s")
