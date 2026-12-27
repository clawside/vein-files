#!/usr/bin/env python3
"""Launch one app on Hyprland workspace 5 and sample map time, RSS and CPU.

Diagnostic helper used while calibrating bench.py.  Requires the desktop
session environment (hyprctl, the app binary/Thunar) and writes a small log
under --log-dir.
"""
import argparse
import json
import os
import subprocess
import time

DEFAULT_RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/1000"
DEFAULT_WAYLAND_DISPLAY = os.environ.get("WAYLAND_DISPLAY") or "wayland-1"
DEFAULT_LOG_DIR = os.environ.get("VEIN_BENCH_LOG_DIR") or os.path.expanduser("~/bench/logs")
DEFAULT_VEIN_BIN = os.environ.get("VEIN_BENCH_VEIN_BIN") or os.path.expanduser(
    "~/bench-bin-before/vein-files"
)


def make_env(runtime_dir, wayland_display, hypr_sig):
    env = dict(os.environ)
    env["XDG_RUNTIME_DIR"] = runtime_dir
    env["WAYLAND_DISPLAY"] = wayland_display
    sig = hypr_sig or env.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig:
        hypr_dir = os.path.join(runtime_dir, "hypr")
        cands = sorted(os.listdir(hypr_dir))
        if not cands:
            raise RuntimeError(f"no Hyprland instance under {hypr_dir}")
        sig = next(
            (c for c in cands if os.path.exists(os.path.join(hypr_dir, c, ".socket.sock"))),
            cands[0],
        )
    env["HYPRLAND_INSTANCE_SIGNATURE"] = sig
    return env


def hypr(env, *args):
    return subprocess.check_output(["hyprctl", *args], env=env, timeout=3)


def active(env):
    return json.loads(hypr(env, "activeworkspace", "-j"))["name"]


def clients(env):
    return json.loads(hypr(env, "clients", "-j"))


def run(app, folder, args, env):
    # ensure ws 5
    subprocess.run(
        ["hyprctl", "dispatch", 'hl.dsp.focus({workspace="5"})'],
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    time.sleep(0.15)
    if app == "thunar":
        subprocess.run(["thunar", "-q"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        cmd = ["thunar", folder]
        cls = "thunar"
    else:
        cmd = [args.vein_bin, folder]
        cls = "vein-files"
    os.makedirs(args.log_dir, exist_ok=True)
    log_path = os.path.join(args.log_dir, f"probe-{app}.log")
    log = open(log_path, "wb")
    t0 = time.monotonic()
    p = subprocess.Popen(cmd, env=env, stdout=log, stderr=log, start_new_session=True)
    print(f"started {app} pid={p.pid} active_ws={active(env)}")
    tmap = None
    while time.monotonic() - t0 < 15:
        if p.poll() is not None:
            print("EXITED", p.returncode)
            return
        try:
            cs = clients(env)
            for c in cs:
                if c.get("pid") == p.pid and c.get("class", "").lower() == cls:
                    if c.get("mapped"):
                        tmap = time.monotonic() - t0
                        print(
                            f"mapped {tmap:.3f}s title={c.get('title')!r} "
                            f"size={c.get('size')} at={c.get('at')} "
                            f"ws={c.get('workspace', {}).get('name')}"
                        )
                        break
            if tmap is not None:
                break
        except Exception as e:
            print("poll err", e)
        time.sleep(0.03)
    if tmap is None:
        print("NO MAP within 15s")
        p.terminate()
        return
    ticks = os.sysconf("SC_CLK_TCK")

    def stat():
        try:
            parts = open(f"/proc/{p.pid}/stat").read().split()
            utime = int(parts[13])
            stime = int(parts[14])
            status = open(f"/proc/{p.pid}/status").read().splitlines()
            rss = next(int(x.split()[1]) for x in status if x.startswith("VmRSS:"))
            return utime + stime, rss
        except Exception:
            return None

    tstart = time.monotonic()
    prev_t, prev_r = stat()
    print(f"t=0.000 ticks={prev_t} rss={prev_r}kB")
    last_print = -1
    while time.monotonic() - tstart < 8:
        time.sleep(0.1)
        el = time.monotonic() - tstart
        s = stat()
        if not s:
            print("gone")
            break
        t, r = s
        if el - last_print >= 0.2:
            last_print = el
            print(f"t={el:5.2f} dticks={t - prev_t:3d} rss={r:7d}kB")
        prev_t, prev_r = t, r
    try:
        p.terminate()
        p.wait(timeout=5)
    except Exception:
        p.kill()
        p.wait()
    time.sleep(0.4)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("app", choices=["vein", "thunar"])
    ap.add_argument("folder")
    ap.add_argument("--vein-bin", default=DEFAULT_VEIN_BIN,
                    help="Vein Files binary (default: $VEIN_BENCH_VEIN_BIN or ~/bench-bin-before/vein-files)")
    ap.add_argument("--log-dir", default=DEFAULT_LOG_DIR,
                    help="log directory (default: $VEIN_BENCH_LOG_DIR or ~/bench/logs)")
    ap.add_argument("--runtime-dir", default=DEFAULT_RUNTIME_DIR,
                    help="XDG runtime dir (default: $XDG_RUNTIME_DIR or /run/user/1000)")
    ap.add_argument("--wayland-display", default=DEFAULT_WAYLAND_DISPLAY,
                    help="Wayland display (default: $WAYLAND_DISPLAY or wayland-1)")
    ap.add_argument("--hypr-sig", default=None,
                    help="Hyprland instance signature (default: env or discovered in runtime dir)")
    args = ap.parse_args()
    env = make_env(args.runtime_dir, args.wayland_display, args.hypr_sig)
    run(args.app, args.folder, args, env)


if __name__ == "__main__":
    main()
