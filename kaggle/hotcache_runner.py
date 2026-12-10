"""AFA Hot-Cache — SINGLE-FILE Kaggle runner (paste into ONE cell, or !python it).

No external imports, no uploads, no path juggling. Manifest regenerates from
the HF API (needs Internet ON). Measures H_restart, T_cold, T_server_ready,
T_first_token (streaming TTFT), gen tok/s; writes hotcache_run_*.json and
optionally pushes it to an rclone remote if the RCLONE_CONFIG_B64 Secret is set.

Reuses the proven runbook pieces (curl flags, -t 32, /dev/shm, chat endpoint).

Env knobs (optional):
  AFA_HF_REPO=bartowski/MiniMax-M3-GGUF  AFA_QUANT=MiniMax-M3-IQ2_M
  AFA_SHM=/dev/shm/m3  AFA_THREADS=32  AFA_SKIP_INFER=1
  AFA_RCLONE_DEST=<remote>:AFA/manifests/hotcache_runs
"""

from __future__ import annotations
import json, os, shutil, subprocess, time, urllib.request
from dataclasses import dataclass
from pathlib import Path

WORK = Path("/kaggle/working")
SHM = Path(os.environ.get("AFA_SHM", "/dev/shm/m3"))
HF_REPO = os.environ.get("AFA_HF_REPO", "bartowski/MiniMax-M3-GGUF")
QUANT = os.environ.get("AFA_QUANT", "MiniMax-M3-IQ2_M")
THREADS = os.environ.get("AFA_THREADS", "32")
RCLONE_DEST = os.environ.get("AFA_RCLONE_DEST", "")
LLAMA = WORK / "llama.cpp"
RCLONE = WORK / "rclone"
PRESENT, MISSING, SIZE_MISMATCH = "PRESENT", "MISSING", "SIZE_MISMATCH"


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def sh(cmd, check=True, timeout=None):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"exit {r.returncode}: {cmd}\n{r.stderr[-500:]}")
    return r.stdout


# --- manifest (regenerate from HF: sha256=lfs.oid, size=lfs.size) -------------
@dataclass(slots=True)
class Shard:
    name: str
    size_bytes: int
    sha256: str
    hf_path: str


def manifest_from_hf():
    url = f"https://huggingface.co/api/models/{HF_REPO}/tree/main/{QUANT}"
    with urllib.request.urlopen(url, timeout=60) as r:
        tree = json.load(r)
    files = sorted((f for f in tree if f.get("type") == "file" and f["path"].endswith(".gguf")),
                   key=lambda x: x["path"])
    shards = [Shard(f["path"].split("/")[-1],
                    int((f.get("lfs") or {}).get("size") or f.get("size") or 0),
                    str((f.get("lfs") or {}).get("oid") or ""), f["path"]) for f in files]
    if not shards:
        raise RuntimeError(f"no .gguf shards for {HF_REPO}/{QUANT}")
    total = sum(s.size_bytes for s in shards)
    base = f"https://huggingface.co/{HF_REPO}/resolve/main"
    return shards, total, base


# --- cache status: H = D_cached / D_required ---------------------------------
@dataclass(slots=True)
class CacheStatus:
    shard_status: dict
    bytes_total: int
    bytes_present: int
    missing: list

    @property
    def hit_ratio(self):
        return self.bytes_present / self.bytes_total if self.bytes_total else 0.0

    @property
    def bytes_missing(self):
        return self.bytes_total - self.bytes_present

    @property
    def runnable(self):
        return self.bytes_present == self.bytes_total and self.bytes_total > 0

    def eta_seconds(self, mb_per_s):
        return self.bytes_missing / (mb_per_s * 1e6) if mb_per_s > 0 else float("inf")

    def to_dict(self):
        return {"shard_status": self.shard_status, "bytes_total": self.bytes_total,
                "bytes_present": self.bytes_present, "bytes_missing": self.bytes_missing,
                "hit_ratio": round(self.hit_ratio, 6), "runnable": self.runnable,
                "missing": [s.name for s in self.missing]}


def scan_local():
    return {p.name: p.stat().st_size for p in SHM.iterdir()
            if p.is_file() and p.name.endswith(".gguf")} if SHM.is_dir() else {}


def cache_status(shards, total):
    present = scan_local()
    st, miss, have = {}, [], 0
    for s in shards:
        got = present.get(s.name)
        if got is None:
            st[s.name] = MISSING
            miss.append(s)
        elif got != s.size_bytes:
            st[s.name] = SIZE_MISMATCH
            miss.append(s)
        else:
            st[s.name] = PRESENT
            have += s.size_bytes
    return CacheStatus(st, total, have, miss)


# --- acquisition: fetch ONLY missing shards, resume-safe ---------------------
def acquire(shards, total, base):
    SHM.mkdir(parents=True, exist_ok=True)
    before = cache_status(shards, total)
    log(f"H_restart(before)={before.hit_ratio:.3f} missing {before.bytes_missing/1e9:.1f}GB "
        f"({len(before.missing)} shards) runnable={before.runnable}")
    t0, per = time.time(), {}
    for s in before.missing:
        dest = SHM / s.name
        ts = time.time()
        subprocess.run(f"curl -L --fail --retry 15 --retry-delay 5 --retry-all-errors --http1.1 "
                       f"-C - -o {dest} '{base}/{s.hf_path}'", shell=True, check=False, timeout=7200)
        dt = time.time() - ts
        got = dest.stat().st_size if dest.exists() else 0
        per[s.name] = {"seconds": round(dt, 1), "mb_per_s": round(got / 1e6 / dt, 1) if dt else 0,
                       "ok": got == s.size_bytes}
        log(f"  {'OK' if got == s.size_bytes else 'FAIL'} {s.name} {got:,}/{s.size_bytes:,} "
            f"{dt:.0f}s {per[s.name]['mb_per_s']} MB/s")
    t_cold = time.time() - t0
    after = cache_status(shards, total)
    log(f"H_after={after.hit_ratio:.3f} runnable={after.runnable} T_cold={t_cold/60:.1f}min")
    return t_cold, {"before": before.to_dict(), "after": after.to_dict(),
                    "per_shard": per, "t_cold_seconds": round(t_cold, 1)}


# --- build + serve (reuse runbook) -------------------------------------------
def ensure_build():
    server = LLAMA / "build" / "bin" / "llama-server"
    if not server.exists():
        subprocess.run("apt-get install -y -qq cmake build-essential 2>&1 | tail -1", shell=True, check=False)
        if not LLAMA.exists():
            sh(f"git clone --depth 1 https://github.com/ggerganov/llama.cpp {LLAMA}")
        sh(f"cmake -B {LLAMA}/build {LLAMA} -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=OFF 2>&1 | tail -1")
        sh(f"cmake --build {LLAMA}/build -j 32 --target llama-server 2>&1 | tail -1")
    return server


def start_server(server):
    subprocess.run("pkill -f llama-server", shell=True, capture_output=True)
    time.sleep(2)
    first = sorted(SHM.glob("*.gguf"))[0]
    subprocess.Popen(f"{server} -m {first} --mmap -c 4096 -t {THREADS} --host 127.0.0.1 --port 8080",
                     shell=True, stdout=open("/tmp/lls.log", "w"), stderr=subprocess.STDOUT)
    t0 = time.time()
    for _ in range(180):
        time.sleep(1)
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=2) as r:
                if json.loads(r.read()).get("status") == "ok":
                    return time.time() - t0
        except Exception:
            pass
    raise RuntimeError("server timeout, see /tmp/lls.log")


def time_first_token(prompt, n=200):
    body = json.dumps({"model": "m3", "stream": True, "max_tokens": n, "cache_prompt": True,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0, ttft, toks = time.time(), None, 0
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            delta = json.loads(data)["choices"][0].get("delta", {})
            if delta.get("content") or delta.get("reasoning_content"):
                if ttft is None:
                    ttft = time.time() - t0
                toks += 1
    total = time.time() - t0
    gen = toks / (total - (ttft or 0)) if total > (ttft or 0) else 0
    return {"prompt": prompt, "t_first_token_s": round(ttft or total, 2),
            "t_total_s": round(total, 2), "tokens": toks, "gen_tok_s": round(gen, 2)}


def push_snapshot(path):
    if not RCLONE_DEST:
        return "SKIPPED (no AFA_RCLONE_DEST)"
    b64 = os.environ.get("RCLONE_CONFIG_B64")
    if not b64:
        try:
            from kaggle_secrets import UserSecretsClient
            b64 = UserSecretsClient().get_secret("RCLONE_CONFIG_B64")
        except Exception:
            return "SKIPPED (no RCLONE_CONFIG_B64)"
    import base64
    conf = Path.home() / ".config" / "rclone" / "rclone.conf"
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_bytes(base64.b64decode(b64))
    conf.chmod(0o600)
    if not RCLONE.exists():
        sh("curl -sL https://downloads.rclone.org/rclone-current-linux-amd64.zip -o /tmp/r.zip")
        sh("cd /tmp && unzip -q -o r.zip")
        sh(f"cp /tmp/rclone-v*/rclone {RCLONE} && chmod +x {RCLONE}")
    dest = f"{RCLONE_DEST.rstrip('/')}/{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}/"
    subprocess.run(f"{RCLONE} copy {path} '{dest}' --config {conf}", shell=True, check=False, timeout=120)
    return dest


def main():
    shards, total, base = manifest_from_hf()
    rec = {"kind": "afa_hotcache_run", "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "env": {"cpu": os.cpu_count(), "shm_gb": round(shutil.disk_usage("/dev/shm").total / 1024**3, 1),
                   "threads": THREADS},
           "model": {"quant": QUANT, "shards": len(shards), "total_gb": round(total / 1e9, 1)}}
    t_cold, cache = acquire(shards, total, base)
    rec["cache"] = cache
    if not cache["after"]["runnable"]:
        rec["verdict"] = "INCOMPLETE_CACHE"
    elif os.environ.get("AFA_SKIP_INFER"):
        rec["verdict"] = "CACHE_READY_INFER_SKIPPED"
    else:
        server = ensure_build()
        rec["t_server_ready_s"] = round(start_server(server), 1)
        log(f"server ready {rec['t_server_ready_s']}s")
        rec["infer"] = [time_first_token("Berapa 12 x 15? Jawab singkat.", 200),
                        time_first_token("Sebutkan 3 ibu kota di Asia Tenggara.", 200)]
        for m in rec["infer"]:
            log(f"  TTFT={m['t_first_token_s']}s total={m['t_total_s']}s gen={m['gen_tok_s']} tok/s")
        rec["verdict"] = "OK"
    out = WORK / f"hotcache_run_{rec['started_at'].replace(':', '').replace('-', '')}.json"
    out.write_text(json.dumps(rec, indent=2))
    log(f"record: {out} verdict={rec['verdict']}")
    log(f"push: {push_snapshot(out)}")
    print(json.dumps(rec, indent=2))


if __name__ == "__main__":
    main()
