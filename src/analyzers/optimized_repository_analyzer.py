
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List
import time

from src.analyzers.repository_analyzer import RepositoryAnalyzer


class _Cache:
    def __init__(self, ttl_ms: int = 3600000) -> None:
        self._ttl = ttl_ms
        self._store: Dict[str, Any] = {}

    def set(self, key: str, value: Any) -> None:
        self._store[key] = {"value": value, "ts": time.time() * 1000.0}

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if not item:
            return None
        if (time.time() * 1000.0) - item["ts"] > self._ttl:
            self._store.pop(key, None)
            return None
        return item["value"]

    def clear(self) -> None:
        self._store.clear()


class OptimizedRepositoryAnalyzer(RepositoryAnalyzer):
    def __init__(self, repo_path: str, *, verbose: bool = False, cache_ttl: int | None = None,
                 max_file_size: int | None = None, max_files_to_analyze: int | None = None,
                 sample_rate: float | None = None) -> None:
        super().__init__(repo_path, verbose=verbose)
        self.cache = _Cache(cache_ttl or 3600000)
        self.max_file_size = max_file_size or (1024 * 1024)
        self.max_files_to_analyze = max_files_to_analyze or 100
        self.sample_rate = sample_rate or 0.3

    async def analyze(self) -> Dict[str, Any]:
        cache_key = f"analysis_{self.repo_path}"
        cached = self.cache.get(cache_key)
        if cached:
            self.log("Using cached analysis")
            return cached

        self.log(f"Starting optimized analysis of {self.repo_path}")
        if str(self.repo_path).startswith("http"):
            await self.clone_repository()

        # Run structure & dependencies in parallel (conceptually; using sequential await for simplicity)
        structure = await self.analyze_structure()
        dependencies = await self.analyze_dependencies()

        # Dependent analyses
        database = await self.analyze_database()
        api = await self.analyze_api()
        frontend = await self.analyze_frontend()
        patterns = await self.analyze_patterns()

        analysis = {
            "structure": structure,
            "database": database,
            "api": api,
            "frontend": frontend,
            "patterns": patterns,
            "dependencies": dependencies,
        }

        self.cache.set(cache_key, analysis)
        self.log("Analysis complete and cached", analysis)

        if self.temp_path:
            self.cleanup()

        return analysis

    # Overrides for sampling/limits could be added similarly to JS implementation if needed.
