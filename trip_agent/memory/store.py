"""Small JSON/JSONL stores for semantic, episodic, and procedural memory."""
from __future__ import annotations
import json
from pathlib import Path
import re
from typing import Any


class MemoryStore:
    """Read compact relevant facts and record completed trip episodes."""
    def __init__(self, root: str | Path = "trip_agent/memory/data") -> None:
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.semantic_path = self.root / "semantic.json"
        self.episodic_path = self.root / "episodic.jsonl"
        self.procedural_path = self.root / "procedures.md"
        if not self.semantic_path.exists(): self.semantic_path.write_text('{"home_city":"SET_ME","traffic_buffer":1.3,"usual_mode":"driving"}\n', encoding="utf-8")
        if not self.episodic_path.exists(): self.episodic_path.write_text("", encoding="utf-8")
        if not self.procedural_path.exists(): self.procedural_path.write_text("Check opening hours before ordering stops. Apply the configured traffic buffer. When infeasible, consider optional stops first and never drop a must stop without approval.", encoding="utf-8")

    def semantic(self) -> dict[str, Any]:
        return json.loads(self.semantic_path.read_text(encoding="utf-8"))

    def remember(self, key: str, value: Any) -> bool:
        facts = self.semantic(); overwritten = key in facts; facts[key] = value
        self.semantic_path.write_text(json.dumps(facts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return overwritten

    def procedures(self) -> str:
        return self.procedural_path.read_text(encoding="utf-8")

    def record_episode(self, request: str, outcome: str, issue: str = "", fix: str = "") -> None:
        row = {"request":request,"outcome":outcome,"issue":issue,"fix":fix}
        with self.episodic_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def relevant_episodes(self, query: str, top_k: int = 3) -> list[str]:
        tokens = set(re.findall(r"[a-z0-9]+", query.casefold()))
        scored: list[tuple[int, str]] = []
        for line in self.episodic_path.read_text(encoding="utf-8").splitlines():
            if not line: continue
            row = json.loads(line); text = " · ".join(str(v) for v in row.values()); overlap = len(tokens & set(re.findall(r"[a-z0-9]+", text.casefold())))
            if overlap: scored.append((overlap, text[:300]))
        scored.sort(reverse=True)
        return [text for _, text in scored[:top_k]]
