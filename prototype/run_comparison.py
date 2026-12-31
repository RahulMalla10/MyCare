import argparse
from functools import lru_cache
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from approaches import (
    SYSTEM_PROMPT,
    evidence_text,
    fts_rag,
    naive_rag,
    read_questions,
    read_pages,
    retrieve_sweep,
    structured_rag,
    whole_corpus_evidence,
)

ROOT = Path(__file__).resolve().parent
MODEL = ROOT.parent / "models/Qwen3.5-4B-Q4_K_M.gguf"
EMBED_MODEL = ROOT.parent / "models/nomic-embed-text-v1.5.Q8_0.gguf"
CONTEXT_SIZE = 8192
MAX_OUTPUT_TOKENS = 350


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def health(url):
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=1):
            return True
    except Exception:
        return False


def start_server(model, port, extra):
    server = shutil.which("llama-server")
    if not server:
        raise RuntimeError("llama-server not found")
    cmd = [
        server,         "-m", str(model), "-c", str(CONTEXT_SIZE), "-np", "1", "--jinja",
        "--reasoning", "off", "--cache-ram", "0", "--ctx-checkpoints", "1",
        "--host", "127.0.0.1", "--port", str(port),
    ]
    cmd.extend(extra)
    process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 90
    while time.time() < deadline:
        if health(f"http://127.0.0.1:{port}"):
            return process
        if process.poll() is not None:
            raise RuntimeError(f"llama-server exited on port {port}")
        time.sleep(0.5)
    process.terminate()
    raise RuntimeError(f"llama-server did not become ready on port {port}")


def chat(url, question, evidence):
    prompt = SYSTEM_PROMPT + "\n\nEVIDENCE:\n" + evidence_text(evidence)
    payload = {
        "model": "mycare",
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": question},
        ],
        "temperature": 0,
        "seed": 42,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as response:
        data = json.load(response)
        first = time.perf_counter()
    total = time.perf_counter() - start
    content = data["choices"][0]["message"]["content"].strip()
    return content, first - start, total


@lru_cache(maxsize=512)
def model_token_count(text, url):
    request = urllib.request.Request(
        url.rstrip("/") + "/tokenize",
        data=json.dumps({"content": text}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    tokens = data.get("tokens") if isinstance(data, dict) else None
    if not isinstance(tokens, list):
        raise ValueError("llama-server tokenize response did not contain a token list")
    return len(tokens)


def fit_evidence_to_budget(evidence, model_url, limit=1500):
    while evidence:
        token_count = model_token_count(evidence_text(evidence), model_url)
        if token_count <= limit:
            return evidence, token_count
        evidence.pop()
    return evidence, 0


def listener_pids(port):
    result = subprocess.run(
        ["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"Could not identify listener on port {port}: {result.stderr.strip()}")
    return {int(pid) for pid in result.stdout.splitlines() if pid.strip()}


class FootprintSampler:
    def __init__(self, pids, roles=None, interval=1.0):
        self.pids = sorted(set(pids))
        self.roles = roles or {}
        self.interval = interval
        self.samples = []
        self.errors = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._started = False
        self._stopped = False

    def start(self):
        self._sample()
        self._thread.start()
        self._started = True

    def stop(self):
        if self._stopped:
            return
        self._stop.set()
        if self._started:
            self._thread.join()
        self._sample()
        self._stopped = True

    def _sample(self):
        processes = {}
        with tempfile.TemporaryDirectory(prefix="mycare-footprint-") as temp_dir:
            for pid in self.pids:
                json_path = Path(temp_dir) / f"{pid}.json"
                result = subprocess.run(
                    [
                        "footprint", "--json", str(json_path), "--noCategories",
                        "--pid", str(pid),
                    ],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                try:
                    data = json.loads(json_path.read_text())
                    target = next(
                        (process for process in data["processes"] if process.get("pid") == pid),
                        None,
                    )
                    if target is None:
                        raise ValueError(f"footprint output did not include PID {pid}")
                    auxiliary = target.get("auxiliary", {})
                    current = auxiliary.get("phys_footprint")
                    peak = auxiliary.get("phys_footprint_peak")
                    if current is None:
                        raise ValueError(f"footprint output had no phys_footprint for PID {pid}")
                    processes[str(pid)] = {
                        "name": target.get("name", "unknown"),
                        "current_bytes": int(current),
                        "peak_bytes": int(peak if peak is not None else current),
                    }
                    if result.returncode:
                        self.errors.append({
                            "pid": pid,
                            "message": result.stderr.strip() or f"footprint exited {result.returncode}",
                        })
                except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
                    self.errors.append({"pid": pid, "message": str(error)})
        if processes:
            self.samples.append({
                "timestamp": time.time(),
                "processes": processes,
                "combined_current_bytes": sum(
                    process["current_bytes"] for process in processes.values()
                ),
            })

    def _run(self):
        while not self._stop.wait(self.interval):
            self._sample()

    def report(self):
        pids = {
            pid
            for sample in self.samples
            for pid in sample["processes"]
        }
        by_process = {}
        for pid in pids:
            samples = [
                sample["processes"][pid]
                for sample in self.samples
                if pid in sample["processes"]
            ]
            by_process[pid] = {
                "name": samples[-1]["name"],
                "role": self.roles.get(int(pid), "other"),
                "sampled_peak_bytes": max(item["current_bytes"] for item in samples),
                "process_peak_bytes": max(item["peak_bytes"] for item in samples),
            }
        return {
            "sample_interval_seconds": self.interval,
            "sample_count": len(self.samples),
            "combined_sampled_peak_bytes": max(
                (sample["combined_current_bytes"] for sample in self.samples),
                default=0,
            ),
            "processes": by_process,
            "errors": self.errors,
        }


def _source_metadata(item):
    return {
        key: item[key]
        for key in (
            "citation_id", "source_type", "document", "page",
            "patient_entry_id", "snippet",
        )
        if key in item
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-url", default="http://127.0.0.1:8081")
    parser.add_argument("--embedding-url", default="http://127.0.0.1:8082")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--start-servers", action="store_true")
    args = parser.parse_args()

    processes = []
    sampler = None
    results_written = False
    try:
        if args.start_servers:
            if not health(args.model_url):
                processes.append(start_server(MODEL, 8081, []))
            if not health(args.embedding_url):
                processes.append(start_server(
                    EMBED_MODEL, 8082, ["--embedding", "--pooling", "mean"],
                ))
        if not health(args.model_url) or not health(args.embedding_url):
            raise RuntimeError("Both local llama-server endpoints must be ready")

        roles = {os.getpid(): "Python comparison runner"}
        pids = set(roles)
        pids.update(process.pid for process in processes)
        language_pids = listener_pids(8081)
        embedding_pids = listener_pids(8082)
        roles.update({pid: "Qwen language model server" for pid in language_pids})
        roles.update({pid: "Nomic embedding server" for pid in embedding_pids})
        pids.update(language_pids)
        pids.update(embedding_pids)
        sampler = FootprintSampler(pids, roles)
        sampler.start()

        sweep = retrieve_sweep(args.embedding_url)
        model_results = {}
        questions = read_questions()
        full_corpus = whole_corpus_evidence()
        corpus_pages = {
            (item["document"], item["page"])
            for item in full_corpus
            if item["source_type"] == "DOCUMENT_EXTRACTED"
        }
        expected_pages = {
            (doc["document"], page["page"])
            for doc, _ in read_pages()
            for page in doc["pages"]
        }
        if corpus_pages != expected_pages:
            raise RuntimeError("Approach C evidence is missing one or more corpus pages")
        if sum(item["source_type"] == "PATIENT_ENTERED" for item in full_corpus) != 4:
            raise RuntimeError("Approach C evidence is missing seeded patient entries")
        c_prompt_estimate = (
            max(
                model_token_count(
                    SYSTEM_PROMPT + "\n\nEVIDENCE:\n" + evidence_text(full_corpus)
                    + "\n\nQUESTION:\n" + question["question"],
                    args.model_url,
                )
                for question in questions
            )
            + MAX_OUTPUT_TOKENS
        )
        if c_prompt_estimate > CONTEXT_SIZE:
            raise RuntimeError(
                f"Whole-corpus evidence does not fit context estimate ({c_prompt_estimate}/{CONTEXT_SIZE})"
            )

        for approach in ("A", "B", "C"):
            outputs = []
            for run in range(args.runs):
                for question in questions:
                    if approach == "A":
                        evidence = naive_rag(
                            question["question"], args.embedding_url,
                            k=sweep["k"], size=sweep["chunk_size"],
                            overlap=sweep["overlap"],
                        )
                    elif approach == "B":
                        evidence = structured_rag(question["question"])
                    else:
                        evidence = full_corpus

                    if approach != "C":
                        evidence, evidence_tokens = fit_evidence_to_budget(
                            evidence, args.model_url,
                        )
                    else:
                        evidence_tokens = model_token_count(
                            evidence_text(evidence), args.model_url,
                        )
                    if sum(item["source_type"] == "PATIENT_ENTERED" for item in evidence) != 4:
                        raise RuntimeError(f"Approach {approach} omitted seeded patient entries")
                    if evidence_tokens > 1500 and approach != "C":
                        raise RuntimeError(f"Approach {approach} exceeded the evidence-token budget")
                    answer, first_latency, total_latency = chat(
                        args.model_url, question["question"], evidence,
                    )
                    outputs.append({
                        "run": run + 1,
                        "question_id": question["id"],
                        "answer": answer,
                        "evidence_ids": [item["citation_id"] for item in evidence],
                        "evidence": [_source_metadata(item) for item in evidence],
                        "evidence_tokens": evidence_tokens,
                        "first_latency_s": round(first_latency, 3),
                        "total_latency_s": round(total_latency, 3),
                    })
            model_results[approach] = outputs

        absent_ids = {"Q18", "Q21", "Q22", "Q25"}
        fts_recalls = []
        for question in questions:
            expected_documents = set(question["documents"])
            if not expected_documents or question["id"] in absent_ids:
                continue
            retrieved_documents = {
                item.get("document")
                for item in fts_rag(question["question"], k=10)
                if item["source_type"] == "DOCUMENT_EXTRACTED"
            }
            fts_recalls.append(
                len(expected_documents & retrieved_documents) / len(expected_documents)
            )

        sampler.stop()
        memory = sampler.report()
        version_result = subprocess.run(
            ["llama-server", "--version"],
            text=True,
            capture_output=True,
            check=True,
        )
        version = (version_result.stdout or version_result.stderr).strip()
        results = {
            "configuration": {
                "model": MODEL.name,
                "quantisation": "Q4_K_M",
                "file_size_bytes": MODEL.stat().st_size,
                "sha256": sha256(MODEL),
                "embedding_model": EMBED_MODEL.name,
                "embedding_sha256": sha256(EMBED_MODEL),
                "context": CONTEXT_SIZE,
                "temperature": 0,
                "seed": 42,
                "max_output_tokens": MAX_OUTPUT_TOKENS,
                "llama_server_version": version,
                "macos": platform.mac_ver()[0],
                "retrieval_sweep": sweep,
                "fts5_ablation": {
                    "k": 10,
                    "query_mode": "synonym-expanded OR with Porter stemming and stop-word filtering",
                    "retrieval_relevance": sum(fts_recalls) / len(fts_recalls) if fts_recalls else 0,
                    "questions_included": len(fts_recalls),
                },
                "approach_c": {
                    "whole_corpus_page_count": len(corpus_pages),
                    "whole_corpus_characters": sum(
                        len(item["text"]) for item in full_corpus
                        if item["source_type"] == "DOCUMENT_EXTRACTED"
                    ),
                    "whole_corpus_evidence_tokens": model_token_count(
                        evidence_text(full_corpus), args.model_url,
                    ),
                    "max_prompt_tokens_plus_output": c_prompt_estimate,
                    "evidence_budget_exemption": "Whole-corpus control; all page text included, within shared 8192 context.",
                },
                "memory_footprint": memory,
            },
            "runs": model_results,
        }
        (ROOT / "data/results.json").write_text(json.dumps(results, indent=2) + "\n")
        results_written = True
        print(json.dumps({
            "sweep": sweep,
            "memory_footprint": memory,
            "approach_c": results["configuration"]["approach_c"],
            "outputs": {key: len(value) for key, value in model_results.items()},
        }, indent=2))
    finally:
        if sampler is not None:
            sampler.stop()
            results_path = ROOT / "data/results.json"
            if results_written and results_path.exists():
                memory = sampler.report()
                results = json.loads(results_path.read_text())
                results["configuration"]["memory_footprint"] = memory
                results_path.write_text(json.dumps(results, indent=2) + "\n")
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
