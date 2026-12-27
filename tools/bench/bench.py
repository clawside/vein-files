#!/usr/bin/env python3
"""Reproducible startup / idle / tab-cycle benchmark: Vein Files vs Thunar.

Designed for the Fedora 44 Hyprland laptop (clawside@192.168.0.200), run as the
clawside user inside the desktop session (SSH is fine when XDG_RUNTIME_DIR,
WAYLAND_DISPLAY and HYPRLAND_INSTANCE_SIGNATURE point at that session).  It
never modifies application source and never uses sudo.  All launch/window
operations use a dedicated persistent workspace (5) and a 1920x1080 monitor.

Paths default from the environment (VEIN_BENCH_VEIN_BIN, VEIN_BENCH_DATA_ROOT,
VEIN_BENCH_DIR, VEIN_BENCH_OUTPUT, VEIN_BENCH_MARKDOWN) with sensible fallbacks
under $HOME and the repository.  See --help and tools/bench/README.md.  Raw
samples are written atomically after every run to the JSON output; Markdown is
regenerated after every run too.
"""
import argparse
import hashlib
import io
import json
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict

VERSION = "1.0"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/1000"
WAYLAND_DISPLAY = os.environ.get("WAYLAND_DISPLAY") or "wayland-1"
DEFAULT_BENCH_DIR = os.environ.get("VEIN_BENCH_DIR") or os.path.join(os.path.expanduser("~"), "bench")
DEFAULT_DATA_ROOT = os.environ.get("VEIN_BENCH_DATA_ROOT") or os.path.join(os.path.expanduser("~"), "bench-data")
WORKSPACE = "5"
EXPECT_W, EXPECT_H = 1920, 1080
WINDOW_AT = (12, 58)
WINDOW_SIZE = (1896, 1010)
NEUTRAL_XY = (1910, 1075)          # desktop gap below the tiled window
VEIN_PLUS_XY = (393, 81)           # tab bar + for a single-tab Vein Files window
VEIN_CLOSE_ACTIVE_2TAB_XY = (511, 82)  # x of the active (2nd) tab after clicking +
VEIN_TAB_REGION = "220,62 460x40"  # x=220..680, y=62..102
THUNAR_TAB_REGION = "180,128 1720x48"
VEIN_CLASS = "vein-files"
THUNAR_CLASS = "thunar"

SMALL_CASES = {"txt-100", "txt-1000"}
CASE_ORDER = ["txt-100", "txt-1000", "txt-10000", "txt-50000", "images"]

CASE_DEFS = {
    "txt-100": {"kind": "txt", "count": 100},
    "txt-1000": {"kind": "txt", "count": 1000},
    "txt-10000": {"kind": "txt", "count": 10000},
    "txt-50000": {"kind": "txt", "count": 50000},
    "images": {"kind": "images", "count": 800},
}


def default_vein_bin():
    env = os.environ.get("VEIN_BENCH_VEIN_BIN")
    if env:
        return env
    # Preserve the historical laptop default when it exists; otherwise use the
    # binary built in the repository root next to the vendored tools.
    legacy = os.path.join(os.path.expanduser("~"), "bench-bin-before", "vein-files")
    if os.path.exists(legacy):
        return legacy
    return os.path.join(REPO_ROOT, "vein-files")


def default_output_path():
    return os.environ.get("VEIN_BENCH_OUTPUT") or os.path.join(DEFAULT_BENCH_DIR, "results-baseline.json")


def default_markdown_path():
    return os.environ.get("VEIN_BENCH_MARKDOWN") or os.path.join(DEFAULT_BENCH_DIR, "results-baseline.md")


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def read_file(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def loadavg():
    parts = read_file("/proc/loadavg").split()
    return [float(x) for x in parts[:3]] if len(parts) >= 3 else []


def find_hypr_sig():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if sig:
        return sig
    try:
        hypr_dir = os.path.join(RUNTIME_DIR, "hypr")
        cands = sorted(os.listdir(hypr_dir))
        for c in cands:
            if os.path.exists(os.path.join(hypr_dir, c, ".socket.sock")):
                return c
        if cands:
            return cands[0]
    except OSError:
        pass
    raise RuntimeError(
        f"Cannot determine HYPRLAND_INSTANCE_SIGNATURE (looked in {os.path.join(RUNTIME_DIR, 'hypr')}; "
        "set HYPRLAND_INSTANCE_SIGNATURE or --hypr-sig)"
    )


class Bench:
    def __init__(self, args):
        self.args = args
        self.env = dict(os.environ)
        self.env["XDG_RUNTIME_DIR"] = RUNTIME_DIR
        self.env["WAYLAND_DISPLAY"] = WAYLAND_DISPLAY
        self.env["HYPRLAND_INSTANCE_SIGNATURE"] = args.hypr_sig or find_hypr_sig()
        self.clk = os.sysconf("SC_CLK_TCK")
        self.vein_bin = args.vein_bin
        self.data_root = args.data_root
        self.need_stop = False
        self.results = None
        self.mouse = None
        self.keyboard = None

    # ---------- low level ----------
    def cmd(self, argv, timeout=5, check=False, env=None):
        r = subprocess.run(argv, env=env or self.env, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError(f"{argv} failed ({r.returncode}): {r.stderr.decode(errors='replace')[:500]}")
        return r

    def hypr(self, *args, timeout=5):
        r = self.cmd(["hyprctl", *args], timeout=timeout, check=True)
        return r.stdout.decode(errors="replace")

    def hypr_json(self, *args):
        out = self.hypr(*args)
        return json.loads(out)

    def hypr_dispatch(self, lua):
        return self.cmd(["hyprctl", "dispatch", lua], timeout=5, check=True)

    def move_cursor(self, x, y):
        self.hypr_dispatch(f"hl.dsp.cursor.move({{x={x},y={y}}})")
        time.sleep(0.03)

    def active_workspace(self):
        try:
            return self.hypr_json("activeworkspace", "-j").get("name")
        except Exception:
            return None

    def active_window_pid(self):
        try:
            d = self.hypr_json("activewindow", "-j")
            return d.get("pid")
        except Exception:
            return None

    def clients(self):
        try:
            return self.hypr_json("clients", "-j")
        except Exception:
            return []

    def ensure_workspace(self, attempts=12):
        # Make workspace 5 persistent (runtime Lua rule; does not edit config file).
        try:
            self.hypr("repl", 'return pcall(hl.workspace_rule, { workspace = "5", is_persistent = true })')
        except Exception:
            pass
        for _ in range(attempts):
            if self.active_workspace() == WORKSPACE:
                return True
            try:
                self.hypr_dispatch(f'hl.dsp.focus({{workspace="{WORKSPACE}"}})')
            except Exception:
                pass
            time.sleep(0.12)
        return self.active_workspace() == WORKSPACE

    @staticmethod
    def pgrep_x(name):
        r = subprocess.run(["pgrep", "-x", name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if r.returncode != 0:
            return []
        return [int(x) for x in r.stdout.decode().split()]

    def read_proc(self, pid):
        try:
            stat = read_file(f"/proc/{pid}/stat")
            if not stat:
                return None
            rest = stat.rsplit(")", 1)[1].split()
            # rest[0] == state (field 3); utime field 14 -> rest[11]; stime 15 -> rest[12]
            ticks = int(rest[11]) + int(rest[12])
            rss = None
            hwm = None
            for line in read_file(f"/proc/{pid}/status").splitlines():
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1])
                elif line.startswith("VmHWM:"):
                    hwm = int(line.split()[1])
            if rss is None:
                return None
            return {"t": time.monotonic(), "ticks": ticks, "rss": rss, "hwm": hwm or rss}
        except (OSError, ValueError, IndexError):
            return None

    # ---------- setup / metadata ----------
    def init_results(self):
        if self.args.resume and os.path.exists(self.args.output):
            with open(self.args.output) as f:
                self.results = json.load(f)
            self.results.setdefault("startup", [])
            self.results.setdefault("tabs", [])
            self.results.setdefault("invalid_attempts", [])
            self.results.setdefault("meta", {})["resumed_at"] = now_iso()
            return
        cpu_model = ""
        for line in read_file("/proc/cpuinfo").splitlines():
            if line.lower().startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
        mem_total = ""
        for line in read_file("/proc/meminfo").splitlines():
            if line.startswith("MemTotal:"):
                mem_total = line.strip()
                break
        try:
            hypr_ver = self.cmd(["hyprctl", "version"], timeout=5).stdout.decode(errors="replace").splitlines()[0]
        except Exception:
            hypr_ver = "unknown"
        try:
            thunar_ver = self.cmd(["thunar", "--version"], timeout=5).stdout.decode(errors="replace").splitlines()[0]
        except Exception:
            thunar_ver = "unknown"
        vein_sha = None
        try:
            h = hashlib.sha256()
            with open(self.vein_bin, "rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(chunk)
            vein_sha = h.hexdigest()
        except OSError:
            pass
        self.results = {
            "meta": {
                "schema": "vein-bench-v1",
                "harness_version": VERSION,
                "label": self.args.label,
                "started_at": now_iso(),
                "finished_at": None,
                "hostname": platform.node(),
                "kernel": platform.release(),
                "os": platform.platform(),
                "cpu_model": cpu_model,
                "meminfo": mem_total,
                "hyprland_version": hypr_ver,
                "wayland_display": WAYLAND_DISPLAY,
                "runtime_dir": RUNTIME_DIR,
                "hyprland_signature": self.env["HYPRLAND_INSTANCE_SIGNATURE"],
                "monitor": {"width": EXPECT_W, "height": EXPECT_H, "scale": 1},
                "workspace": WORKSPACE,
                "vein_binary": self.vein_bin,
                "vein_sha256": vein_sha,
                "thunar_version": thunar_ver,
                "data_root": self.data_root,
                "bench_dir": self.args.bench_dir,
                "log_dir": self.args.log_dir,
                "python": sys.version.split()[0],
                "loadavg_start": loadavg(),
                "initial_active_workspace": self.active_workspace(),
                "raw_json": self.args.output,
                "markdown": self.args.markdown,
                "conditions": {
                    "cold": "fresh process; every file under the case dir passed through os.posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED); directory fadvise attempted; system libraries, previous app pages, inode/dentry caches and thumbnails (except bench-image thumbnails for images cold runs) are NOT dropped (no root).",
                    "warm": "fresh process launched immediately after the previous sample closed and its window disappeared, with warm page cache.",
                    "map": "wall time from just before fork/exec (Popen) until `hyprctl clients -j` reports mapped=true for the launched PID in the expected window class (and workspace 5 / 1896x1010 geometry).",
                    "settle": "after map: RSS must stay within max(256 kB, 0.5%) over a trailing 1.0 s window AND process CPU must be <= 30% of one core over a trailing 0.5 s window; minimum 1.0 s after map. Poll interval 50 ms.",
                    "idle": "5.0 s immediately after settle, window focused on workspace 5, cursor parked at the desktop gap; RSS from /proc/PID/status VmRSS, CPU from /proc/PID/stat utime+stime (main process only, children excluded).",
                    "tab_cycles": "fresh warm launch, settle as above; Vein: left click + at (393,81), left click active tab x at (511,82) when 2 tabs; Thunar: Ctrl+T / Ctrl+W via uinput virtual keyboard; state transitions detected from region screenshots (grim, cursor parked outside region). 10 cycles. uinput mouse/keyboard need no root (ACL on /dev/uinput).",
                    "measurement_note": "All launches on dedicated persistent workspace 5 on the 1920x1080 laptop display via SSH; window tiled at 1896x1010. Shared desktop background load (Firefox, Spotify, Hermes, etc.) was NOT quiesced; loadavg is recorded. One app instance at a time; only this harness's PIDs are terminated.",
                },
                "background_processes_note": "Shared laptop desktop; unrelated Firefox/Spotify/Hermes/qs processes were running. See loadavg_start/finish and raw sample loadavg.",
            },
            "config": vars(self.args),
            "data": {},
            "startup": [],
            "tabs": [],
            "invalid_attempts": [],
            "summary": {},
        }
        self.results["meta"]["data_stats"] = self.data_stats()

    def data_stats(self):
        stats = {}
        for case in CASE_ORDER:
            d = os.path.join(self.data_root, case)
            entry = {"path": d, "exists": os.path.isdir(d)}
            if os.path.isdir(d):
                n = 0
                total = 0
                exts = defaultdict(int)
                for root, dirs, files in os.walk(d):
                    n += len(files)
                    for fn in files:
                        exts[os.path.splitext(fn)[1].lower() or "<none>"] += 1
                        try:
                            total += os.path.getsize(os.path.join(root, fn))
                        except OSError:
                            pass
                entry.update({"count": n, "bytes": total, "exts": dict(sorted(exts.items()))})
            stats[case] = entry
        return stats

    def check_data(self):
        for case in self.args.cases:
            d = os.path.join(self.data_root, case)
            if not os.path.isdir(d):
                raise SystemExit(f"missing data dir: {d}")
            expected = CASE_DEFS[case]["count"]
            actual = sum(len(fs) for _, _, fs in os.walk(d))
            if actual != expected:
                raise SystemExit(f"data count mismatch {d}: expected {expected}, got {actual}")
            if actual == 0:
                raise SystemExit(f"empty data dir {d}")

    def check_no_apps(self):
        bad = []
        for n in ("vein-files", "thunar"):
            pids = self.pgrep_x(n)
            if pids:
                bad.append(f"{n}:{pids}")
        if bad:
            raise SystemExit("Refusing to benchmark while another instance is open: " + ", ".join(bad))
        # also stale vein_actions python helper (only ours could exist; report)
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                cmd = read_file(f"/proc/{p}/cmdline").replace("\0", " ")
            except Exception:
                continue
            if "vein_actions.py" in cmd:
                bad.append(f"vein_actions:{p}")
        if bad:
            raise SystemExit("Refusing to benchmark with leftover helper: " + ", ".join(bad))

    # ---------- cache / thumbnails ----------
    def evict_cache(self, path, kind):
        t = time.monotonic()
        files = 0
        errors = 0
        for root, dirs, fnames in os.walk(path):
            try:
                dfd = os.open(root, os.O_RDONLY)
                try:
                    os.posix_fadvise(dfd, 0, 0, os.POSIX_FADV_DONTNEED)
                finally:
                    os.close(dfd)
            except OSError:
                pass
            for fn in fnames:
                try:
                    fd = os.open(os.path.join(root, fn), os.O_RDONLY)
                    try:
                        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                    finally:
                        os.close(fd)
                    files += 1
                except OSError:
                    errors += 1
        purged_thumbs = 0
        if kind == "images":
            purged_thumbs = self.purge_bench_thumbnails(path)
        return {"evict_s": round(time.monotonic() - t, 4), "files_fadvised": files,
                "fadvise_errors": errors, "bench_thumbnails_removed": purged_thumbs}

    def purge_bench_thumbnails(self, images_dir):
        md5s = set()
        for fn in os.listdir(images_dir):
            uri = "file://" + os.path.join(images_dir, fn)
            md5s.add(hashlib.md5(uri.encode()).hexdigest())
        removed = 0
        base = os.path.expanduser("~/.cache/thumbnails")
        for sub in ("normal", "large", "x-large", "xx-large"):
            d = os.path.join(base, sub)
            if not os.path.isdir(d):
                continue
            for fn in os.listdir(d):
                stem = fn.rsplit(".", 1)[0]
                if stem in md5s:
                    try:
                        os.unlink(os.path.join(d, fn))
                        removed += 1
                    except OSError:
                        pass
        return removed

    # ---------- launch / measurement ----------
    def launch_sample(self, app, case, mode, sample_idx, timeout):
        folder = os.path.join(self.data_root, case)
        kind = CASE_DEFS[case]["kind"]
        record = {
            "app": app, "case": case, "kind": kind, "mode": mode, "sample": sample_idx,
            "started_at": now_iso(), "folder": folder,
            "loadavg_start": loadavg(),
        }
        evict = None
        if mode == "cold":
            evict = self.evict_cache(folder, kind)
            record["cache_eviction"] = evict
        self.check_no_apps_for_launch()
        if not self.ensure_workspace():
            record.update(status="error", error="could not focus workspace 5")
            return record
        self.move_cursor(*NEUTRAL_XY)
        # wait a moment so workspace/focus state is stable before measuring
        time.sleep(0.15)

        if app == "vein":
            argv = [self.vein_bin, folder]
            wclass = VEIN_CLASS
        else:
            argv = ["thunar", folder]
            wclass = THUNAR_CLASS
        if not self.ensure_workspace():
            record.update(status="error", error="workspace left 5 before launch")
            return record
        log_path = os.path.join(self.args.log_dir, f"run-{app}-{case}-{mode}-{sample_idx}.log")
        log_f = open(log_path, "wb")
        record["log"] = log_path
        t0 = time.monotonic()
        try:
            proc = subprocess.Popen(argv, env=self.env, stdout=log_f, stderr=log_f,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        except Exception as e:
            log_f.close()
            record.update(status="error", error=f"Popen failed: {e}")
            return record
        finally:
            try:
                log_f.close()
            except Exception:
                pass
        record["pid"] = proc.pid
        record["launch_cmd"] = argv
        record["t_launch_epoch"] = time.time()
        map_info = None
        status = "ok"
        error = None
        settle_info = None
        deadline = t0 + timeout
        try:
            # --- map ---
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    status, error = "error", f"process exited before map rc={proc.returncode}"
                    break
                for c in self.clients():
                    if c.get("pid") == proc.pid and str(c.get("class", "")).lower() == wclass and c.get("mapped"):
                        map_info = c
                        break
                if map_info:
                    break
                time.sleep(0.025)
            if not map_info:
                if status == "ok":
                    status, error = "timeout", f"window not mapped within {timeout}s"
                raise RuntimeError(error)
            tmap = time.monotonic()
            record["map_s"] = round(tmap - t0, 4)
            record["map_ms"] = round((tmap - t0) * 1000, 1)
            record["window"] = {
                "class": map_info.get("class"), "title": map_info.get("title"),
                "workspace": (map_info.get("workspace") or {}).get("name"),
                "at": map_info.get("at"), "size": map_info.get("size"), "xwayland": map_info.get("xwayland"),
            }
            ws_ok = record["window"]["workspace"] == WORKSPACE
            geom_ok = record["window"]["size"] == list(WINDOW_SIZE)
            if not ws_ok or not geom_ok:
                status = "invalid_window"
                error = f"window workspace/geometry mismatch: {record['window']}"
                raise RuntimeError(error)
            # --- settle ---
            hist = []
            while time.monotonic() < deadline:
                s = self.read_proc(proc.pid)
                if s is None:
                    status, error = "error", "process disappeared during settle"
                    break
                hist.append(s)
                now = s["t"]
                if now - tmap >= 1.0:
                    ref1 = None
                    ref05 = None
                    for h in reversed(hist):
                        if ref1 is None and h["t"] <= now - 1.0:
                            ref1 = h
                        if ref05 is None and h["t"] <= now - 0.5:
                            ref05 = h
                        if ref1 is not None and ref05 is not None:
                            break
                    if ref1 is not None and ref05 is not None:
                        rss_stable = abs(s["rss"] - ref1["rss"]) <= max(256.0, 0.005 * ref1["rss"])
                        dt = now - ref05["t"]
                        cpu_pct = (s["ticks"] - ref05["ticks"]) / self.clk / dt * 100.0 if dt > 0 else 999.0
                        if rss_stable and cpu_pct <= 30.0:
                            settle_info = {
                                "t": now, "rss": s["rss"], "hwm": s["hwm"], "ticks": s["ticks"],
                                "cpu_trailing_0p5s_pct": round(cpu_pct, 2),
                                "rss_delta_1s_kb": s["rss"] - ref1["rss"],
                            }
                            break
                time.sleep(0.05)
            if settle_info is None:
                if status == "ok":
                    status, error = "timeout", f"not settled within {timeout}s"
                raise RuntimeError(error)
            record["settle_s"] = round(settle_info["t"] - t0, 4)
            record["settle_after_map_s"] = round(settle_info["t"] - tmap, 4)
            record["rss_map_kb"] = None
            record["rss_settle_kb"] = settle_info["rss"]
            record["rss_settle_mb"] = round(settle_info["rss"] / 1024.0, 2)
            record["hwm_settle_kb"] = settle_info["hwm"]
            record["settle_confirm_cpu_pct"] = settle_info["cpu_trailing_0p5s_pct"]
            record["settle_confirm_rss_delta_1s_kb"] = settle_info["rss_delta_1s_kb"]
            # --- idle 5 s, focused ---
            self.ensure_workspace()
            time.sleep(0.12)
            active_pid = self.active_window_pid()
            record["focus_pid_ok_before_idle"] = (active_pid == proc.pid)
            self.move_cursor(*NEUTRAL_XY)
            idle_start = time.monotonic()
            s0 = self.read_proc(proc.pid)
            if s0 is None:
                status, error = "error", "process disappeared before idle"
                raise RuntimeError(error)
            n_bins = 10
            bin_s = 0.5
            idle_bins = []
            prev_t, prev_ticks = s0["t"], s0["ticks"]
            last = s0
            for i in range(n_bins):
                target = idle_start + (i + 1) * bin_s
                while time.monotonic() < target:
                    time.sleep(min(0.05, max(0.0, target - time.monotonic())))
                if proc.poll() is not None:
                    status, error = "error", f"process exited during idle rc={proc.returncode}"
                    break
                s = self.read_proc(proc.pid)
                if s is None:
                    status, error = "error", "process disappeared during idle"
                    break
                dt = s["t"] - prev_t
                cpu = (s["ticks"] - prev_ticks) / self.clk / dt * 100.0 if dt > 0 else 0.0
                idle_bins.append(round(cpu, 2))
                prev_t, prev_ticks = s["t"], s["ticks"]
                last = s
            if status != "ok":
                raise RuntimeError(error)
            idle_elapsed = last["t"] - idle_start
            idle_ticks = last["ticks"] - s0["ticks"]
            record["idle_window_s"] = round(idle_elapsed, 4)
            record["idle_ticks"] = idle_ticks
            record["idle_cpu_pct"] = round(idle_ticks / self.clk / idle_elapsed * 100.0, 3)
            record["idle_cpu_bins_0p5s_pct"] = idle_bins
            record["rss_idle_start_kb"] = s0["rss"]
            record["rss_idle_end_kb"] = last["rss"]
            record["rss_idle_mb"] = round(last["rss"] / 1024.0, 2)
            record["hwm_idle_end_kb"] = last["hwm"]
            record["focus_pid_ok_after_idle"] = (self.active_window_pid() == proc.pid)
            record["active_workspace_after_idle"] = self.active_workspace()
            # close
            close_info = self.close_app(proc, app)
            record.update(close_info)
            record["status"] = status
            record["error"] = error
            record["finished_at"] = now_iso()
            record["loadavg_end"] = loadavg()
            return record
        except Exception as e:
            if status == "ok":
                status = "error"
            if error is None:
                error = str(e)
            record["status"] = status
            record["error"] = error
            if proc.poll() is None:
                close_info = self.close_app(proc, app)
                record.update(close_info)
            record["finished_at"] = now_iso()
            record["loadavg_end"] = loadavg()
            return record

    def check_no_apps_for_launch(self):
        # Only our harness should be running; abort if an external instance appeared.
        bad = []
        for n, pids in (("vein-files", self.pgrep_x("vein-files")), ("thunar", self.pgrep_x("thunar"))):
            if pids:
                bad.append(f"{n}:{pids}")
        if bad:
            raise SystemExit("Another app instance appeared; refusing to continue: " + ", ".join(bad))

    def close_app(self, proc, app):
        info = {"close_method": "SIGTERM" if app == "vein" else "thunar -q"}
        t = time.monotonic()
        try:
            if app == "thunar":
                try:
                    self.cmd(["thunar", "-q"], timeout=3)
                except Exception:
                    pass
            else:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                info["close_had_to_kill"] = True
                proc.kill()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
            # Reap any helpers in our own session/process group.
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            time.sleep(0.05)
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        except Exception as e:
            info["close_error"] = str(e)
        # wait for window to disappear
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            found = [c for c in self.clients() if c.get("pid") == proc.pid]
            if not found:
                break
            time.sleep(0.05)
        info["close_s"] = round(time.monotonic() - t, 3)
        info["returncode"] = proc.poll()
        # Make sure no leftover processes of this app were left behind.
        time.sleep(0.12)
        leftovers = self.pgrep_x("vein-files" if app == "vein" else "thunar")
        info["leftover_app_pids"] = leftovers
        if leftovers:
            # These would be unexpected externals or helpers; do not kill unknown PIDs.
            info["leftover_warning"] = True
        return info

    # ---------- screenshot / tabs ----------
    def screenshot_region(self, region):
        r = self.cmd(["grim", "-g", region, "-"], timeout=5)
        return r.stdout

    @staticmethod
    def img_diff(a_bytes, b_bytes):
        from PIL import Image, ImageChops, ImageStat
        a = Image.open(io.BytesIO(a_bytes)).convert("RGB")
        b = Image.open(io.BytesIO(b_bytes)).convert("RGB")
        if a.size != b.size:
            return 255.0
        diff = ImageChops.difference(a, b)
        stat = ImageStat.Stat(diff)
        mean = sum(stat.mean) / 3.0
        return mean

    def uinput_helpers(self):
        if self.mouse is None:
            from bench_input import UinputMouse
            self.mouse = UinputMouse()
        if self.keyboard is None:
            from bench_input import UinputKeyboard
            self.keyboard = UinputKeyboard()

    def close_helpers(self):
        if self.mouse is not None:
            try:
                self.mouse.close()
            except Exception:
                pass
            self.mouse = None
        if self.keyboard is not None:
            try:
                self.keyboard.close()
            except Exception:
                pass
            self.keyboard = None

    def wait_short_idle(self, pid, max_wait=4.0, rss_stable_s=0.4, cpu_window=0.3, cpu_thresh=40.0):
        start = time.monotonic()
        hist = []
        while time.monotonic() - start < max_wait:
            s = self.read_proc(pid)
            if s is None:
                return False
            hist.append(s)
            now = s["t"]
            if now - start >= max(rss_stable_s, cpu_window) + 0.05:
                r1 = None
                r2 = None
                for h in reversed(hist):
                    if r1 is None and h["t"] <= now - rss_stable_s:
                        r1 = h
                    if r2 is None and h["t"] <= now - cpu_window:
                        r2 = h
                    if r1 is not None and r2 is not None:
                        break
                if r1 and r2:
                    stable = abs(s["rss"] - r1["rss"]) <= max(128.0, 0.005 * r1["rss"])
                    dt = now - r2["t"]
                    cpu = (s["ticks"] - r2["ticks"]) / self.clk / dt * 100.0 if dt > 0 else 999.0
                    if stable and cpu <= cpu_thresh:
                        return True
            time.sleep(0.04)
        return False

    def run_tab_cycles(self, app, tab_case):
        folder = os.path.join(self.data_root, tab_case)
        rec = {
            "app": app, "case": tab_case, "folder": folder, "started_at": now_iso(),
            "cycles": [], "status": "ok", "notes": [],
        }
        if not self.ensure_workspace():
            rec.update(status="error", notes=["could not focus workspace 5"])
            return rec
        self.move_cursor(*NEUTRAL_XY)
        time.sleep(0.15)
        self.check_no_apps_for_launch()
        if app == "vein":
            argv = [self.vein_bin, folder]
            wclass = VEIN_CLASS
        else:
            argv = ["thunar", folder]
            wclass = THUNAR_CLASS
        log_path = os.path.join(self.args.log_dir, f"tabs-{app}-{tab_case}.log")
        log_f = open(log_path, "wb")
        t0 = time.monotonic()
        proc = subprocess.Popen(argv, env=self.env, stdout=log_f, stderr=log_f,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        log_f.close()
        rec["pid"] = proc.pid
        rec["log"] = log_path
        region = VEIN_TAB_REGION if app == "vein" else THUNAR_TAB_REGION
        rec["region"] = region
        try:
            # wait for map
            deadline = t0 + self.args.timeout
            mapped = False
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"process exited before map rc={proc.returncode}")
                if any(c.get("pid") == proc.pid and str(c.get("class", "")).lower() == wclass and c.get("mapped")
                       for c in self.clients()):
                    mapped = True
                    break
                time.sleep(0.025)
            if not mapped:
                raise RuntimeError("tab test: window did not map")
            rec["map_s"] = round(time.monotonic() - t0, 4)
            # settle using same long settle heuristic
            settle = self.wait_long_settle(proc.pid, time.monotonic(), deadline)
            rec["settle_s"] = round(time.monotonic() - t0, 4) if settle else None
            if not settle:
                raise RuntimeError("tab test: app did not settle")
            self.ensure_workspace()
            time.sleep(0.12)
            self.move_cursor(*NEUTRAL_XY)
            time.sleep(0.08)
            base = self.screenshot_region(region)
            with open(os.path.join(self.args.log_dir, f"tabs-{app}-base.png"), "wb") as f:
                f.write(base)
            rec["rss_start_kb"] = (self.read_proc(proc.pid) or {}).get("rss")
            self.uinput_helpers()
            DIFF_THRESH = 3.0
            # helper to poll until screenshot differs from reference
            def wait_state_change(ref, want_diff=True, max_wait=3.0, interval=0.03):
                st = time.monotonic()
                best = 0.0
                while time.monotonic() - st < max_wait:
                    shot = self.screenshot_region(region)
                    d = self.img_diff(shot, ref)
                    best = d
                    if want_diff and d > DIFF_THRESH:
                        return True, time.monotonic() - st, d
                    if (not want_diff) and d <= DIFF_THRESH:
                        return True, time.monotonic() - st, d
                    time.sleep(interval)
                return False, time.monotonic() - st, best

            # calibration sanity: first open must differ, close must return to base
            for cyc in range(1, self.args.tab_cycles + 1):
                if self.need_stop:
                    raise RuntimeError("stopped by signal")
                self.ensure_workspace()
                self.move_cursor(*NEUTRAL_XY)
                time.sleep(0.05)
                r_before = self.read_proc(proc.pid)
                self.wait_short_idle(proc.pid, max_wait=2.0)
                # OPEN
                tc = time.monotonic()
                if app == "vein":
                    self.move_cursor(*VEIN_PLUS_XY)
                    self.mouse.click()
                else:
                    self.keyboard.ctrl(20)  # KEY_T = 20
                # park cursor out of the tab region for clean diffs
                self.move_cursor(*NEUTRAL_XY)
                open_change_ok, _, open_diff = wait_state_change(base, True, max_wait=3.0)
                open_change_s = (time.monotonic() - tc) if open_change_ok else None
                two_tab_shot = self.screenshot_region(region)
                with open(os.path.join(self.args.log_dir, f"tabs-{app}-cycle{cyc}-open.png"), "wb") as f:
                    f.write(two_tab_shot)
                open_settled = self.wait_short_idle(proc.pid, max_wait=5.0)
                open_settle_s = time.monotonic() - tc
                r_open = self.read_proc(proc.pid)
                # CLOSE
                tcl = time.monotonic()
                if app == "vein":
                    self.move_cursor(*VEIN_CLOSE_ACTIVE_2TAB_XY)
                    self.mouse.click()
                else:
                    self.keyboard.ctrl(17)  # KEY_W = 17
                self.move_cursor(*NEUTRAL_XY)
                close_change_ok, _, close_diff = wait_state_change(base, want_diff=False, max_wait=3.0)
                close_change_s = time.monotonic() - tcl if close_change_ok else None
                close_settled = self.wait_short_idle(proc.pid, max_wait=5.0)
                close_settle_s = time.monotonic() - tcl if close_change_ok else None
                r_close = self.read_proc(proc.pid)
                cycle = {
                    "cycle": cyc,
                    "open_change_ms": round(open_change_s * 1000, 1) if open_change_ok else None,
                    "open_settle_ms": round(open_settle_s * 1000, 1) if open_change_ok else None,
                    "open_settled": open_settled,
                    "open_diff": round(open_diff, 3),
                    "close_change_ms": round(close_change_s * 1000, 1) if close_change_ok else None,
                    "close_settle_ms": round(close_settle_s * 1000, 1) if close_change_ok else None,
                    "close_settled": close_settled,
                    "close_diff": round(close_diff, 3),
                    "rss_open_kb": r_open["rss"] if r_open else None,
                    "rss_close_kb": r_close["rss"] if r_close else None,
                    "status": "ok" if (open_change_ok and close_change_ok and open_settled and close_settled) else "partial",
                }
                rec["cycles"].append(cycle)
                if not (open_change_ok and close_change_ok):
                    rec["notes"].append(f"cycle {cyc} state detection failed (open_ok={open_change_ok}, close_ok={close_change_ok}, open_diff={open_diff:.2f}, close_diff={close_diff:.2f})")
                    break
                if not (open_settled and close_settled):
                    rec["notes"].append(f"cycle {cyc} did not reach short idle (open_settled={open_settled}, close_settled={close_settled})")
            rec["rss_end_kb"] = (self.read_proc(proc.pid) or {}).get("rss")
            rec["finished_at"] = now_iso()
            rec["total_wall_s"] = round(time.monotonic() - t0, 3)
            rec["loadavg_end"] = loadavg()
            return rec
        except Exception as e:
            rec["status"] = "error"
            rec["error"] = str(e)
            rec["finished_at"] = now_iso()
            rec["total_wall_s"] = round(time.monotonic() - t0, 3)
            return rec
        finally:
            self.close_helpers()
            if proc.poll() is None:
                info = self.close_app(proc, app)
                rec["close"] = info

    def wait_long_settle(self, pid, map_t, deadline):
        hist = []
        while time.monotonic() < deadline:
            s = self.read_proc(pid)
            if s is None:
                return False
            hist.append(s)
            now = s["t"]
            if now - map_t >= 1.0:
                r1 = r05 = None
                for h in reversed(hist):
                    if r1 is None and h["t"] <= now - 1.0:
                        r1 = h
                    if r05 is None and h["t"] <= now - 0.5:
                        r05 = h
                    if r1 and r05:
                        break
                if r1 and r05:
                    stable = abs(s["rss"] - r1["rss"]) <= max(256.0, 0.005 * r1["rss"])
                    dt = now - r05["t"]
                    cpu = (s["ticks"] - r05["ticks"]) / self.clk / dt * 100.0 if dt > 0 else 999.0
                    if stable and cpu <= 30.0:
                        return True
            time.sleep(0.05)
        return False

    # ---------- run driver ----------
    def sample_counts(self):
        out = {}
        for c in self.args.cases:
            out[c] = self.args.samples_small if c in SMALL_CASES else self.args.samples_large
        return out

    def find_existing_startup(self, app, case, mode, idx):
        if not self.args.resume:
            return None
        for s in self.results.get("startup", []):
            if s.get("app") == app and s.get("case") == case and s.get("mode") == mode and s.get("sample") == idx and s.get("status") == "ok":
                return s
        return None

    def run(self):
        self.args.bench_dir = self.args.bench_dir or DEFAULT_BENCH_DIR
        self.args.log_dir = self.args.log_dir or os.path.join(self.args.bench_dir, "logs")
        os.makedirs(self.args.log_dir, exist_ok=True)
        for target in (self.args.output, self.args.markdown):
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        self.args.hypr_sig = self.env["HYPRLAND_INSTANCE_SIGNATURE"]
        self.init_results()
        self.check_data()
        self.check_no_apps()
        self.ensure_workspace()
        counts = self.sample_counts()
        apps = self.args.apps
        try:
            if not self.args.skip_startup:
                # sample index outer: every case gets its first sample before slow cases dominate
                max_n = max(counts.values()) if counts else 0
                for idx in range(1, max_n + 1):
                    for case in self.args.cases:
                        if idx > counts[case]:
                            continue
                        for mode in ("cold", "warm"):
                            for app in apps:
                                if self.need_stop:
                                    raise KeyboardInterrupt
                                existing = self.find_existing_startup(app, case, mode, idx)
                                if existing is not None:
                                    print(f"[resume] skip {app} {case} {mode} #{idx}", flush=True)
                                    continue
                                print(f"[startup] {app} {case} {mode} #{idx}", flush=True)
                                rec = self.launch_sample(app, case, mode, idx, self.args.timeout)
                                if rec.get("status") != "ok":
                                    self.results["invalid_attempts"].append(rec)
                                    # retry once for transient focus/window geometry issues
                                    if rec.get("status") in ("invalid_window", "error", "timeout"):
                                        print(f"  retry after {rec.get('status')}: {rec.get('error')}", flush=True)
                                        rec2 = self.launch_sample(app, case, mode, idx, self.args.timeout)
                                        if rec2.get("status") == "ok":
                                            rec = rec2
                                        else:
                                            self.results["invalid_attempts"].append(rec2)
                                            rec = rec2
                                self.results["startup"].append(rec)
                                self.results["meta"]["loadavg_end"] = loadavg()
                                self.write_results()
                                print(f"  -> {rec.get('status')} map={rec.get('map_s')} settle={rec.get('settle_s')} rss={rec.get('rss_settle_mb')}MB idle_cpu={rec.get('idle_cpu_pct')}%", flush=True)
            if not self.args.skip_tabs:
                for app in apps:
                    if self.need_stop:
                        raise KeyboardInterrupt
                    already = None
                    if self.args.resume:
                        for t in self.results.get("tabs", []):
                            if t.get("app") == app and t.get("case") == self.args.tab_case and t.get("status") == "ok" and len(t.get("cycles", [])) >= self.args.tab_cycles:
                                already = t
                                break
                    if already is not None:
                        print(f"[resume] skip tabs {app}", flush=True)
                        continue
                    print(f"[tabs] {app} {self.args.tab_case} x{self.args.tab_cycles}", flush=True)
                    rec = self.run_tab_cycles(app, self.args.tab_case)
                    self.results["tabs"].append(rec)
                    self.write_results()
                    print(f"  -> tabs {rec.get('status')} cycles={len(rec.get('cycles', []))} {rec.get('error', '')}", flush=True)
        except KeyboardInterrupt:
            print("Interrupted; writing partial results", flush=True)
            self.need_stop = True
        finally:
            self.close_helpers()
            self.results["meta"]["finished_at"] = now_iso()
            self.results["meta"]["loadavg_end"] = loadavg()
            # restore initial active workspace if it was a normal numeric one and not the bench ws
            init_ws = self.results["meta"].get("initial_active_workspace")
            try:
                if init_ws and init_ws != WORKSPACE:
                    self.hypr_dispatch(f'hl.dsp.focus({{workspace="{init_ws}"}})')
            except Exception:
                pass
            self.write_results()
            print("WROTE", self.args.output, self.args.markdown, flush=True)

    def write_results(self):
        self.results["summary"] = self.compute_summary(self.results)
        tmp = self.args.output + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.results, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.args.output)
        md = render_markdown(self.results)
        tmp2 = self.args.markdown + ".tmp"
        with open(tmp2, "w") as f:
            f.write(md)
        os.replace(tmp2, self.args.markdown)

    @staticmethod
    def compute_summary(res):
        def med(vals):
            vals = [v for v in vals if v is not None]
            return round(statistics.median(vals), 4) if vals else None

        def stats_for(vals, nd=4):
            vals = [v for v in vals if v is not None]
            if not vals:
                return {"n": 0}
            return {"n": len(vals), "median": round(statistics.median(vals), nd),
                    "min": round(min(vals), nd), "max": round(max(vals), nd)}

        groups = defaultdict(list)
        for s in res.get("startup", []):
            groups[(s.get("app"), s.get("case"), s.get("mode"))].append(s)
        out = {"startup": {}, "tabs": {}}
        apps = sorted({s.get("app") for s in res.get("startup", [])} | set(res.get("meta", {}).get("apps", [])))
        for (app, case, mode), items in groups.items():
            ok = [x for x in items if x.get("status") == "ok"]
            entry = {
                "n_total": len(items), "n_ok": len(ok),
                "statuses": {st: sum(1 for x in items if x.get("status") == st) for st in sorted({x.get("status") for x in items})},
                "map_s": stats_for([x.get("map_s") for x in ok], 4),
                "settle_s": stats_for([x.get("settle_s") for x in ok], 4),
                "rss_settle_mb": stats_for([x.get("rss_settle_mb") for x in ok], 2),
                "idle_cpu_pct": stats_for([x.get("idle_cpu_pct") for x in ok], 3),
                "rss_idle_mb": stats_for([x.get("rss_idle_mb") for x in ok], 2),
                "focus_ok_all": all(x.get("focus_pid_ok_before_idle") and x.get("focus_pid_ok_after_idle") for x in ok) if ok else None,
            }
            out["startup"].setdefault(app, {}).setdefault(case, {})[mode] = entry
        for t in res.get("tabs", []):
            app = t.get("app")
            cyc = [c for c in t.get("cycles", []) if c.get("status") == "ok"]
            entry = {
                "case": t.get("case"), "status": t.get("status"), "cycles_total": len(t.get("cycles", [])),
                "cycles_ok": len(cyc),
                "open_change_ms": stats_for([c.get("open_change_ms") for c in cyc], 1),
                "open_settle_ms": stats_for([c.get("open_settle_ms") for c in cyc], 1),
                "close_change_ms": stats_for([c.get("close_change_ms") for c in cyc], 1),
                "close_settle_ms": stats_for([c.get("close_settle_ms") for c in cyc], 1),
                "rss_start_mb": round(t.get("rss_start_kb") / 1024.0, 2) if t.get("rss_start_kb") else None,
                "rss_end_mb": round(t.get("rss_end_kb") / 1024.0, 2) if t.get("rss_end_kb") else None,
                "total_wall_s": t.get("total_wall_s"),
                "notes": t.get("notes"),
            }
            out["tabs"][app] = entry
        return out


def proc_alive_error(rec):
    # True if error mentions exited before map / disappeared -> retry not useful for crashed binary,
    # but still we only retry once for non-too-broad errors.
    return False


def fmt(v, nd=3):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def mb(kb):
    return f"{kb / 1024.0:.1f}" if isinstance(kb, (int, float)) else "—"


def render_markdown(res):
    m = res.get("meta", {})
    s = res.get("summary", {})
    lines = []
    lines.append(f"# Vein Files vs Thunar benchmark — {m.get('label', 'run')}")
    lines.append("")
    lines.append(f"- Started: `{m.get('started_at')}`  |  Finished: `{m.get('finished_at')}`")
    lines.append(f"- Hardened host: `{m.get('hostname')}` — kernel `{m.get('kernel')}`")
    lines.append(f"- CPU: {m.get('cpu_model')}  |  {m.get('meminfo')}")
    lines.append(f"- Hyprland: {m.get('hyprland_version')}  |  monitor: {m.get('monitor')}  |  workspace: `{m.get('workspace')}`")
    lines.append(f"- Vein Files binary: `{m.get('vein_binary')}`")
    lines.append(f"- Vein SHA-256: `{m.get('vein_sha256')}`")
    lines.append(f"- Thunar: `{m.get('thunar_version')}`")
    lines.append(f"- Data root: `{m.get('data_root')}` (kept for after-benchmark)")
    lines.append(f"- Raw JSON: `{m.get('raw_json', '')}` | Markdown: `{m.get('markdown', '')}`")
    lines.append(f"- Loadavg start/end: `{m.get('loadavg_start')}` / `{m.get('loadavg_end')}`")
    lines.append("")
    lines.append("## Conditions and definitions")
    lines.append("")
    cond = m.get("conditions", {})
    for k in ("cold", "warm", "map", "settle", "idle", "tab_cycles", "measurement_note"):
        if k in cond:
            lines.append(f"- **{k}**: {cond[k]}")
    lines.append("")
    lines.append("### Test data")
    lines.append("")
    lines.append("| Case | Path | Files | Size |")
    lines.append("|---|---|---:|---:|")
    for case, d in (m.get("data_stats") or {}).items():
        if d.get("exists"):
            lines.append(f"| {case} | `{d['path']}` | {d.get('count')} | {d.get('bytes', 0)/1048576:.1f} MiB |")
    lines.append("")
    lines.append("## Startup and idle — medians")
    lines.append("")
    lines.append("| App | Case | Mode | ok/n | Map median (s) [min–max] | Settle median (s) [min–max] | RSS @settle median (MiB) | Idle CPU median (%) | RSS @idle median (MiB) |")
    lines.append("|---|---|---|---:|---|---|---:|---:|---:|")
    apps = list(s.get("startup", {}).keys())
    for app in apps:
        for case in CASE_ORDER:
            if case not in s["startup"][app]:
                continue
            for mode in ("cold", "warm"):
                e = s["startup"][app][case].get(mode)
                if not e:
                    continue
                mp = e["map_s"]; st = e["settle_s"]; rs = e["rss_settle_mb"]; ic = e["idle_cpu_pct"]; ri = e["rss_idle_mb"]
                def srange(x):
                    if not x.get("n"):
                        return "—"
                    return f"{x['median']:.3f} [{x['min']:.3f}–{x['max']:.3f}]"
                lines.append(f"| {app} | {case} | {mode} | {e['n_ok']}/{e['n_total']} | {srange(mp)} | {srange(st)} | {rs.get('median', '—')} | {ic.get('median', '—')} | {ri.get('median', '—')} |")
    lines.append("")
    lines.append("## Startup and idle — raw samples")
    lines.append("")
    lines.append("| App | Case | Mode | # | Map (s) | Settle (s) | RSS @settle (MiB) | Idle CPU (%) | RSS @idle (MiB) | Status | Focus ok | Load1 start |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|")
    for rec in sorted(res.get("startup", []), key=lambda r: (str(r.get("app")), CASE_ORDER.index(r["case"]) if r.get("case") in CASE_ORDER else 99, r.get("mode", ""), r.get("sample", 0))):
        e = s.get("startup", {}).get(rec.get("app"), {}).get(rec.get("case"), {}).get(rec.get("mode"), {})
        lines.append("| {app} | {case} | {mode} | {i} | {mp} | {st} | {rss} | {cpu} | {rssi} | {status} | {focus} | {load} |".format(
            app=rec.get("app"), case=rec.get("case"), mode=rec.get("mode"), i=rec.get("sample"),
            mp=fmt(rec.get("map_s"), 3), st=fmt(rec.get("settle_s"), 3),
            rss=fmt(rec.get("rss_settle_mb"), 1), cpu=fmt(rec.get("idle_cpu_pct"), 2),
            rssi=fmt(rec.get("rss_idle_mb"), 1), status=rec.get("status"),
            focus=("yes" if (rec.get("focus_pid_ok_before_idle") and rec.get("focus_pid_ok_after_idle")) else "NO"),
            load=fmt((rec.get("loadavg_start") or [None])[0], 2)))
    if res.get("invalid_attempts"):
        lines.append("")
        lines.append("### Invalid / retried startup attempts")
        lines.append("")
        lines.append("| App | Case | Mode | # | Status | Error |")
        lines.append("|---|---|---|---:|---|---|")
        for r in res["invalid_attempts"]:
            lines.append(f"| {r.get('app')} | {r.get('case')} | {r.get('mode')} | {r.get('sample')} | {r.get('status')} | {str(r.get('error'))[:160]} |")
    lines.append("")
    lines.append("## Repeated tab open/close — summary")
    lines.append("")
    lines.append("| App | Folder | Cycles ok/total | Open state-change median (ms) | Open settle median (ms) | Close state-change median (ms) | Close settle median (ms) | RSS start→end (MiB) | Total wall (s) | Notes |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---|---:|---|")
    for app, e in s.get("tabs", {}).items():
        def ms(x):
            return f"{x['median']:.1f} [{x['min']:.1f}–{x['max']:.1f}]" if x.get("n") else "—"
        lines.append(f"| {app} | {e.get('case')} | {e.get('cycles_ok')}/{e.get('cycles_total')} | {ms(e.get('open_change_ms', {}))} | {ms(e.get('open_settle_ms', {}))} | {ms(e.get('close_change_ms', {}))} | {ms(e.get('close_settle_ms', {}))} | {e.get('rss_start_mb')} → {e.get('rss_end_mb')} | {fmt(e.get('total_wall_s'), 2)} | {'; '.join(e.get('notes') or [])} |")
    lines.append("")
    lines.append("### Repeated tab open/close — raw cycles")
    lines.append("")
    lines.append("| App | Cycle | Open change (ms) | Open settle (ms) | Close change (ms) | Close settle (ms) | RSS open (MiB) | RSS close (MiB) | Status |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for t in res.get("tabs", []):
        for c in t.get("cycles", []):
            lines.append(f"| {t.get('app')} | {c.get('cycle')} | {fmt(c.get('open_change_ms'),1)} | {fmt(c.get('open_settle_ms'),1)} | {fmt(c.get('close_change_ms'),1)} | {fmt(c.get('close_settle_ms'),1)} | {mb(c.get('rss_open_kb'))} | {mb(c.get('rss_close_kb'))} | {c.get('status')} |")
    lines.append("")
    lines.append("## Reproduce / benchmark an optimized build")
    lines.append("")
    lines.append("Same harness and data, different binary and output paths:")
    lines.append("")
    data_root = m.get("data_root") or "~/bench-data"
    vein_bin = m.get("vein_binary") or "$PWD/vein-files"
    lines.append("```bash")
    lines.append("python3 tools/bench/bench.py \\")
    lines.append(f"  --vein-bin {vein_bin} \\")
    lines.append(f"  --data-root {data_root} \\")
    lines.append("  --label after \\")
    lines.append("  --output bench-results/after.json \\")
    lines.append("  --markdown bench-results/after.md")
    lines.append("```")
    lines.append("")
    lines.append(f"Harness: `tools/bench/bench.py`; input helper `tools/bench/bench_input.py`; data generator `tools/bench/make_data.py`; data root `{data_root}` (not copied into the repository).")
    lines.append("")
    return "\n".join(lines)


def parse_cases(s):
    if not s:
        return CASE_ORDER
    out = []
    for x in s.split(","):
        x = x.strip()
        if x in CASE_DEFS:
            out.append(x)
        elif x.isdigit():
            name = f"txt-{x}"
            if name in CASE_DEFS:
                out.append(name)
            else:
                raise SystemExit(f"unknown case {x}")
        else:
            raise SystemExit(f"unknown case {x}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vein-bin", default=default_vein_bin(),
                    help="Vein Files binary (default: $VEIN_BENCH_VEIN_BIN, legacy ~/bench-bin-before/vein-files if present, else <repo>/vein-files)")
    ap.add_argument("--data-root", default=DEFAULT_DATA_ROOT,
                    help="Benchmark data root (default: $VEIN_BENCH_DATA_ROOT or ~/bench-data)")
    ap.add_argument("--bench-dir", default=DEFAULT_BENCH_DIR,
                    help="Harness work/log root (default: $VEIN_BENCH_DIR or ~/bench)")
    ap.add_argument("--log-dir", default=None,
                    help="Per-run log/screenshot dir (default: <bench-dir>/logs)")
    ap.add_argument("--output", default=default_output_path(),
                    help="JSON output path (default: $VEIN_BENCH_OUTPUT or <bench-dir>/results-baseline.json)")
    ap.add_argument("--markdown", default=default_markdown_path(),
                    help="Markdown output path (default: $VEIN_BENCH_MARKDOWN or <bench-dir>/results-baseline.md)")
    ap.add_argument("--label", default="baseline-before")
    ap.add_argument("--apps", default="vein,thunar", help="comma list: vein,thunar")
    ap.add_argument("--cases", default=",".join(CASE_ORDER), help="comma list of txt-100,txt-1000,txt-10000,txt-50000,images or counts")
    ap.add_argument("--samples-small", type=int, default=5)
    ap.add_argument("--samples-large", type=int, default=3)
    ap.add_argument("--tab-cycles", type=int, default=10)
    ap.add_argument("--tab-case", default="txt-1000")
    ap.add_argument("--timeout", type=float, default=45.0)
    ap.add_argument("--skip-startup", action="store_true")
    ap.add_argument("--skip-tabs", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--hypr-sig", default=None)
    args = ap.parse_args()
    args.apps = [x.strip() for x in args.apps.split(",") if x.strip()]
    for a in args.apps:
        if a not in ("vein", "thunar"):
            raise SystemExit(f"unknown app {a}")
    args.cases = parse_cases(args.cases)
    b = Bench(args)

    def sigterm(signum, frame):
        b.need_stop = True
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, sigterm)
    signal.signal(signal.SIGINT, sigterm)
    b.run()


if __name__ == "__main__":
    main()
