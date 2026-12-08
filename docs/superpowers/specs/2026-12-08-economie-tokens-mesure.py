import json, os, sys, glob, collections, time
root = os.path.expanduser("~/.claude/projects")
cut = time.time() - 14*86400
by = collections.defaultdict(lambda: collections.Counter())   # (kind, model) -> counters
tools_sub = collections.Counter()      # (model, tool) in subagents
agent_calls = collections.Counter()    # main-session Agent calls: model param or missing, subagent_type
sub_meta = collections.Counter()
files = [f for f in glob.glob(root + "/**/*.jsonl", recursive=True) if os.path.getmtime(f) > cut]
big_reads = 0; reads = 0
for f in files:
    kind = "sub" if os.sep + "subagents" + os.sep in f or "/subagents/" in f.replace("\\", "/") else "main"
    model_of_file = None; toolset = collections.Counter(); turns = 0
    seen = set()
    for line in open(f, encoding="utf-8", errors="replace"):
        try: d = json.loads(line)
        except Exception: continue
        m = d.get("message") or {}
        if d.get("type") == "assistant" and isinstance(m, dict):
            mid = m.get("id")
            u = m.get("usage") or {}
            model = m.get("model", "?")
            if mid and mid in seen:  # streamed chunks share usage
                pass
            else:
                if mid: seen.add(mid)
                c = by[(kind, model)]
                c["msgs"] += 1
                for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"):
                    c[k] += u.get(k, 0) or 0
                model_of_file = model; turns += 1
            for b in m.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    name = b.get("name", "")
                    inp = b.get("input") or {}
                    if kind == "sub": toolset[name] += 1
                    if name in ("Agent", "Task") and kind == "main":
                        agent_calls[(inp.get("model") or "(hérité)", inp.get("subagent_type") or "general-purpose")] += 1
                    if name == "Read":
                        reads += 1
                        if not inp.get("limit") and not inp.get("offset"): big_reads += 1
    if kind == "sub" and model_of_file:
        for t, n in toolset.items(): tools_sub[(model_of_file, t)] += n
        sub_meta[(model_of_file, "agents")] += 1
        sub_meta[(model_of_file, "turns")] += turns
        if toolset and set(toolset) <= {"WebSearch", "WebFetch", "Read", "Grep", "Glob"} and turns <= 6:
            sub_meta[(model_of_file, "petites_taches_lecture")] += 1
print("fichiers", len(files))
print("\n== tokens par type de session et modèle (14 j) ==")
for (k, mo), c in sorted(by.items(), key=lambda x: -(x[1]["cache_read_input_tokens"] + x[1]["input_tokens"])):
    if c["msgs"] < 5: continue
    print(f"{k:4} {mo:28} msgs={c['msgs']:6} in={c['input_tokens']:>11,} cache_lu={c['cache_read_input_tokens']:>14,} cache_ecrit={c['cache_creation_input_tokens']:>12,} out={c['output_tokens']:>10,}")
print("\n== appels Agent depuis la session principale (modèle demandé, type) ==")
for k, n in agent_calls.most_common(15): print(n, k)
print("\n== sous-agents par modèle ==")
for (mo, key), n in sorted(sub_meta.items()): print(mo, key, n)
print("\n== outils des sous-agents (top) ==")
for k, n in tools_sub.most_common(20): print(n, k)
print("\nRead sans limite:", big_reads, "/", reads)
