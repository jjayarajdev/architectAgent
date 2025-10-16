
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from src.analyzers.repository_analyzer import RepositoryAnalyzer
from src.llm.llm_analyzer import LLMAnalyzer


@dataclass
class EAGeneratorOptions:
    verbose: bool = False
    openai_api_key: Optional[str] = None
    model: Optional[str] = None
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    output_dir: Optional[str] = "./output"


class EAGenerator:
    def __init__(self, *, verbose: bool = False, openai_api_key: Optional[str] = None,
                 model: Optional[str] = None, max_tokens: Optional[int] = None,
                 temperature: Optional[float] = None, output_dir: Optional[str] = "./output") -> None:
        self.verbose = verbose
        self.output_dir = output_dir or "./output"
        self.llm_analyzer: Optional[LLMAnalyzer] = None

        if openai_api_key:
            self.llm_analyzer = LLMAnalyzer(
                api_key=openai_api_key,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                verbose=verbose,
            )

    def log(self, message: str, data: Any = None) -> None:
        if self.verbose:
            print(f"[EAGenerator] {message}")
            if data is not None:
                try:
                    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
                except Exception:
                    print(str(data))

    async def generate(self, repo_path: str, change_request: str, options: Dict[str, Any] | None = None) -> Dict[str, Any]:
        options = options or {}
        try:
            self.log(f"Starting EA generation for {repo_path}")
            self.log(f"Change request: {change_request}")

            # Step 1: Analyze repository
            analyzer = RepositoryAnalyzer(repo_path, verbose=self.verbose)
            analysis = await analyzer.analyze()

            project_name = Path(repo_path.replace('.git', '')).name

            # Step 2: LLM
            if not self.llm_analyzer:
                raise RuntimeError("OpenAI API key not configured. Please set OPENAI_API_KEY environment variable.")

            assessment = await self.llm_analyzer.generate_change_request(
                analysis=analysis,
                change_request=change_request,
                project_name=project_name
            )

            # Step 3: ER diagram (if any tables)
            er_diagram = None
            if analysis.get("database", {}).get("tables"):
                self.log("Generating ER diagram…")
                er_diagram = await self.llm_analyzer.generate_er_diagram(
                    change_request=change_request,
                    existing_tables=analysis["database"]["tables"]
                )

            # Step 4: Optional artifacts
            artifacts: Dict[str, Any] = {}

            if options.get("generateImplementationPlan"):
                self.log("Generating implementation plan…")
                artifacts["implementationPlan"] = await self.llm_analyzer.generate_implementation_plan(
                    analysis, change_request
                )

            if options.get("generateTestStrategy"):
                self.log("Generating test strategy…")
                artifacts["testStrategy"] = await self.llm_analyzer.generate_test_strategy(
                    analysis, change_request
                )

            # Step 5: Compose document
            final_document = self.compose_document(
                project_name=project_name,
                change_request=change_request,
                analysis=analysis,
                assessment=assessment,
                er_diagram=er_diagram,
                artifacts=artifacts,
            )

            # Step 6: Save
            output_path = await self.save_output(project_name, final_document)
            self.log(f"Assessment generated successfully: {output_path}")

            return {
                "success": True,
                "outputPath": output_path,
                "analysis": analysis,
                "document": final_document,
            }

        except Exception as e:
            print("Error generating EA assessment:", e)
            return {"success": False, "error": str(e)}

    def compose_document(self, *, project_name: str, change_request: str, analysis: Dict[str, Any],
                         assessment: str, er_diagram: Optional[str], artifacts: Dict[str, Any]) -> str:
        document = []
        document.append(f"# Enterprise Architecture Assessment: {project_name}\n")
        document.append(f"**Generated:** {datetime.utcnow().isoformat()}")
        document.append(f"**Change Request:** {change_request}\n")

        # TOC
        document.append("## Table of Contents\n")
        document.append("1. [Repository Analysis](#repository-analysis)")
        document.append("2. [Change Request Assessment](#change-request-assessment)")
        if er_diagram:
            document.append("3. [Database Schema & ER Diagram](#database-schema--er-diagram)")
        if artifacts.get("implementationPlan"):
            document.append("4. [Implementation Plan](#implementation-plan)")
        if artifacts.get("testStrategy"):
            document.append("5. [Test Strategy](#test-strategy)")
        document.append("\n---\n")

        # Repository analysis
        s = analysis.get("structure", {})
        d = analysis.get("database", {})
        api = analysis.get("api", {})
        fe = analysis.get("frontend", {})
        pat = analysis.get("patterns", {})

        document.append("## Repository Analysis\n")
        document.append("### Structure")
        document.append(f"- **Type:** {s.get('type')}")
        document.append(f"- **Framework:** {s.get('framework') or 'Custom'}")
        document.append(f"- **Languages:** {', '.join(s.get('languages', []))}\n")

        document.append("### Database")
        document.append(f"- **Type:** {d.get('type') or 'Not detected'}")
        tables = d.get("tables", [])
        document.append(f"- **Tables:** {len(tables)} tables")
        if tables:
            shown = tables[:10]
            more = len(tables) - len(shown)
            document.append(f"- **Existing Tables:** {', '.join(shown)}" + (f" (and {more} more)" if more > 0 else ""))
        document.append("")

        document.append("### API")
        document.append(f"- **Type:** {api.get('type')}")
        document.append(f"- **Endpoints:** {len(api.get('routes', []))} routes")
        document.append(f"- **Controllers:** {len(api.get('controllers', []))}")
        document.append(f"- **Services:** {len(api.get('services', []))}\n")

        document.append("### Frontend")
        document.append(f"- **Framework:** {fe.get('framework') or 'Not detected'}")
        document.append(f"- **Components:** {len(fe.get('components', []))}")
        document.append(f"- **Pages:** {len(fe.get('pages', []))}")
        document.append(f"- **State Management:** {fe.get('state') or 'None'}")
        document.append(f"- **Styling:** {fe.get('styling') or 'Default'}\n")

        document.append("### Architecture Patterns")
        document.append(f"- **Architecture:** {pat.get('architecture')}")
        document.append(f"- **Testing:** {pat.get('testing') or 'Not detected'}")
        document.append(f"- **CI/CD:** {pat.get('ci') or 'Not configured'}")
        document.append(f"- **Containerization:** {'Yes' if pat.get('containerization') else 'No'}")
        document.append(f"- **Authentication:** {pat.get('authentication') or 'Not detected'}\n")

        document.append("---\n")
        document.append("## Change Request Assessment\n")
        document.append(assessment + "\n")

        if er_diagram:
            document.append("---\n")
            document.append("## Database Schema & ER Diagram\n")
            document.append(er_diagram + "\n")

        if artifacts.get("implementationPlan"):
            document.append("---\n")
            document.append("## Implementation Plan\n")
            document.append(artifacts["implementationPlan"] + "\n")

        if artifacts.get("testStrategy"):
            document.append("---\n")
            document.append("## Test Strategy\n")
            document.append(artifacts["testStrategy"] + "\n")

        return "\n".join(document)

    async def save_output(self, project_name: str, document: str) -> str:
        out_dir = Path(self.output_dir or "./output")
        out_dir.mkdir(parents=True, exist_ok=True)

        project_dir = out_dir / project_name
        project_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.utcnow().isoformat().replace(":", "-").split(".")[0]
        filename = f"assessment-{timestamp}.md"
        filepath = project_dir / filename

        filepath.write_text(document, encoding="utf-8")
        (project_dir / "latest.md").write_text(document, encoding="utf-8")
        return str(filepath)
