
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


@dataclass
class RepoOptions:
    verbose: bool = False


class RepositoryAnalyzer:
    def __init__(self, repo_path: str, *, verbose: bool = False) -> None:
        self.repo_path = repo_path
        self.temp_path: Path | None = None
        self.project_name = Path(repo_path).name
        self.verbose = verbose

    def log(self, message: str, data: Any = None) -> None:
        if self.verbose:
            print(f"[RepositoryAnalyzer] {message}")
            if data is not None:
                try:
                    print(json.dumps(data, indent=2, ensure_ascii=False))
                except Exception:
                    print(str(data))

    async def analyze(self) -> Dict[str, Any]:
        self.log(f"Starting analysis of {self.repo_path}")

        # Clone if URL
        if str(self.repo_path).startswith("http"):
            await self.clone_repository()

        analysis = {
            "structure": await self.analyze_structure(),
            "database": await self.analyze_database(),
            "api": await self.analyze_api(),
            "frontend": await self.analyze_frontend(),
            "patterns": await self.analyze_patterns(),
            "dependencies": await self.analyze_dependencies(),
        }

        self.log("Analysis complete", analysis)

        # Cleanup
        if self.temp_path:
            self.cleanup()

        return analysis

    async def clone_repository(self) -> None:
        temp_dir = Path("/tmp") / f"{self.project_name}-{os.getpid()}"
        if os.path.exists(temp_dir):
            self.temp_path = temp_dir
            self.repo_path = str(temp_dir)            
        else:
            self.log(f"Cloning repository to {temp_dir}")
            try:
                subprocess.run(["git", "clone", self.repo_path, str(temp_dir)], check=True, capture_output=True, text=True)
                self.temp_path = temp_dir
                self.repo_path = str(temp_dir)
                self.log("Repository cloned successfully")
            except subprocess.CalledProcessError as e:
                print("Failed to clone repository:", e.stderr or e.stdout)
                raise

    async def analyze_structure(self) -> Dict[str, Any]:
        structure: Dict[str, Any] = {"type": "unknown", "framework": None, "languages": [], "directories": []}
        base = Path(self.repo_path)
        files = [p.name for p in base.iterdir()]

        if "package.json" in files:
            pkg = json.loads((base / "package.json").read_text(encoding="utf-8"))
            structure["type"] = "node"
            structure["languages"].extend(["JavaScript", "TypeScript"])
            deps = {}
            deps.update(pkg.get("dependencies") or {})
            deps.update(pkg.get("devDependencies") or {})
            if "next" in deps:
                structure["framework"] = "Next.js"
            elif "react" in deps:
                structure["framework"] = "React"
            elif "vue" in deps:
                structure["framework"] = "Vue"
            elif "express" in deps:
                structure["framework"] = "Express"
            elif "fastify" in deps:
                structure["framework"] = "Fastify"
            elif "@nestjs/core" in deps:
                structure["framework"] = "NestJS"

        if "requirements.txt" in files or "setup.py" in files:
            structure["type"] = "python"
            structure["languages"].append("Python")

        if "pom.xml" in files:
            structure["type"] = "java"
            structure["framework"] = "Maven"
            structure["languages"].append("Java")

        if "build.gradle" in files:
            structure["type"] = "java"
            structure["framework"] = "Gradle"
            structure["languages"].append("Java")

        structure["directories"] = [
            f.name for f in base.iterdir() if f.is_dir() and not f.name.startswith(".")
        ]
        self.log("Structure analysis:", structure)
        return structure

    async def analyze_database(self) -> Dict[str, Any]:
        base = Path(self.repo_path)
        db = {"type": None, "tables": [], "schemas": [], "migrations": []}

        prisma_path = base / "prisma"
        if prisma_path.exists():
            db["type"] = "prisma"
            schema_file = prisma_path / "schema.prisma"
            if schema_file.exists():
                content = schema_file.read_text(encoding="utf-8")
                models = re.findall(r"model\s+(\w+)\s*{", content, flags=re.MULTILINE)
                if models:
                    db["tables"] = models

        models_path = base / "models"
        if models_path.exists():
            for file in models_path.iterdir():
                if file.suffix in (".js", ".ts"):
                    try:
                        content = file.read_text(encoding="utf-8")
                        if "sequelize.define" in content or "DataTypes" in content:
                            db["type"] = db["type"] or "sequelize"
                            db["tables"].append(file.stem)
                    except Exception:
                        pass

        entities_path = base / "entities"
        if entities_path.exists():
            for file in entities_path.iterdir():
                if file.name.endswith(".entity.ts"):
                    db["type"] = db["type"] or "typeorm"
                    db["tables"].append(file.name.replace(".entity.ts", ""))

        # Raw SQL schemas
        sql_files = self.find_files(self.repo_path, ".sql")
        for sql_file in sql_files:
            try:
                content = Path(sql_file).read_text(encoding="utf-8", errors="ignore")
                tables = self.extract_sql_tables(content)
                db["schemas"].extend(tables)
            except Exception:
                pass

        # Migrations
        migrations_path = base / "migrations"
        if migrations_path.exists():
            db["migrations"] = [f.name for f in migrations_path.iterdir() if f.suffix in (".js", ".sql")]

        # Dedup
        db["tables"] = sorted(set(db["tables"] + db["schemas"]))
        self.log("Database analysis:", db)
        return db

    async def analyze_api(self) -> Dict[str, Any]:
        base = Path(self.repo_path)
        api = {"type": "REST", "routes": [], "controllers": [], "services": []}
        route_patterns = ["routes", "api", "controllers", "endpoints"]
        for pattern in route_patterns:
            route_path = base / pattern
            if route_path.exists():
                files = self.get_files_recursive(str(route_path))
                for f in files:
                    try:
                        content = Path(f).read_text(encoding="utf-8", errors="ignore")
                        routes = self.extract_routes(content)
                        api["routes"].extend(routes)
                        if "controller" in f:
                            api["controllers"].append(Path(f).name)
                        if "service" in f:
                            api["services"].append(Path(f).name)
                    except Exception:
                        pass

        # GraphQL
        if self.find_files(self.repo_path, ".graphql") or self.find_files(self.repo_path, "schema.gql"):
            api["type"] = "GraphQL"

        # gRPC
        if self.find_files(self.repo_path, ".proto"):
            api["type"] = "gRPC"

        api["routes"] = sorted(set(api["routes"]))
        api["controllers"] = sorted(set(api["controllers"]))
        api["services"] = sorted(set(api["services"]))

        self.log("API analysis:", api)
        return api

    async def analyze_frontend(self) -> Dict[str, Any]:
        base = Path(self.repo_path)
        frontend = {"framework": None, "components": [], "pages": [], "state": None, "styling": None}

        components = base / "components"
        src = base / "src"
        pages = base / "pages"
        app = base / "app"

        if components.exists():
            frontend["components"] = [
                p.name for p in self.get_files_recursive(str(components))
                if p.endswith(".jsx") or p.endswith(".tsx")
            ]

        if src.exists():
            src_files = [
                Path(p).name for p in self.get_files_recursive(str(src))
                if (p.endswith(".jsx") or p.endswith(".tsx")) and "component" in p
            ]
            frontend["components"].extend(src_files)

        if pages.exists():
            frontend["pages"] = [
                Path(p).name for p in self.get_files_recursive(str(pages))
                if p.endswith(".jsx") or p.endswith(".tsx") or p.endswith(".js")
            ]

        if app.exists():
            frontend["pages"] = [
                Path(p).name for p in self.get_files_recursive(str(app)) if "page." in p
            ]

        # State
        store_files = self.find_files(self.repo_path, "store")
        if store_files:
            try:
                content = Path(store_files[0]).read_text(encoding="utf-8", errors="ignore")
                if "redux" in content:
                    frontend["state"] = "Redux"
                elif "zustand" in content:
                    frontend["state"] = "Zustand"
                elif "mobx" in content:
                    frontend["state"] = "MobX"
                elif "recoil" in content:
                    frontend["state"] = "Recoil"
            except Exception:
                pass

        # Styling
        if self.find_files(self.repo_path, ".scss"):
            frontend["styling"] = "SCSS"
        elif self.find_files(self.repo_path, "tailwind.config"):
            frontend["styling"] = "Tailwind CSS"
        elif self.find_files(self.repo_path, "styled-components"):
            frontend["styling"] = "Styled Components"
        elif self.find_files(self.repo_path, ".css"):
            frontend["styling"] = "CSS"

        self.log("Frontend analysis:", frontend)
        return frontend

    async def analyze_patterns(self) -> Dict[str, Any]:
        base = Path(self.repo_path)
        patterns = {"architecture": "monolithic", "testing": None, "ci": None, "containerization": False, "authentication": None}

        if (base / "services").exists() or (base / "packages").exists():
            patterns["architecture"] = "microservices"

        test_files = self.find_files(self.repo_path, ".test.") or self.find_files(self.repo_path, ".spec.")
        if test_files:
            try:
                content = Path(test_files[0]).read_text(encoding="utf-8", errors="ignore")
                if "jest" in content:
                    patterns["testing"] = "Jest"
                elif "mocha" in content:
                    patterns["testing"] = "Mocha"
                elif "vitest" in content:
                    patterns["testing"] = "Vitest"
                elif "pytest" in content:
                    patterns["testing"] = "Pytest"
            except Exception:
                pass

        if (base / ".github" / "workflows").exists():
            patterns["ci"] = "GitHub Actions"
        elif (base / ".gitlab-ci.yml").exists():
            patterns["ci"] = "GitLab CI"
        elif (base / "Jenkinsfile").exists():
            patterns["ci"] = "Jenkins"

        if (base / "Dockerfile").exists() or (base / "docker-compose.yml").exists():
            patterns["containerization"] = True

        for pattern in ["auth", "login", "jwt", "oauth", "passport"]:
            auth_files = self.find_files(self.repo_path, pattern)
            if auth_files:
                try:
                    content = Path(auth_files[0]).read_text(encoding="utf-8", errors="ignore")
                    if "jwt" in content:
                        patterns["authentication"] = "JWT"
                    elif "oauth" in content:
                        patterns["authentication"] = "OAuth"
                    elif "passport" in content:
                        patterns["authentication"] = "Passport"
                    else:
                        patterns["authentication"] = "Custom"
                    break
                except Exception:
                    pass

        self.log("Patterns analysis:", patterns)
        return patterns

    async def analyze_dependencies(self) -> Dict[str, Any]:
        base = Path(self.repo_path)
        deps = {"total": 0, "production": {}, "development": {}}

        pkg_path = base / "package.json"
        if pkg_path.exists():
            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            deps["production"] = pkg.get("dependencies") or {}
            deps["development"] = pkg.get("devDependencies") or {}
            deps["total"] = len(deps["production"]) + len(deps["development"])

        self.log("Dependencies analysis:", {"total": deps["total"]})
        return deps

    # Helpers
    def find_files(self, dir_path: str, pattern: str) -> List[str]:
        files = self.get_files_recursive(dir_path)
        return [f for f in files if pattern in f]

    def get_files_recursive(self, dir_path: str) -> List[str]:
        results: List[str] = []
        try:
            for root, dirs, files in os.walk(dir_path):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "dist", "build")]
                for name in files:
                    results.append(str(Path(root) / name))
        except Exception:
            pass
        return results

    def extract_sql_tables(self, content: str) -> List[str]:
        tables = re.findall(r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`"]?(\w+)[`"]?', content, flags=re.IGNORECASE)
        return tables

    def extract_routes(self, content: str) -> List[str]:
        routes: List[str] = []
        patterns = [
            r"app\.(get|post|put|delete|patch)\(['\"]([^'\"]+)['\"]",
            r"router\.(get|post|put|delete|patch)\(['\"]([^'\"]+)['\"]",
            r"@(Get|Post|Put|Delete|Patch)\(['\"]([^'\"]+)['\"]",
            r"route:\s*['\"]([^'\"]+)['\"]",
        ]
        for pat in patterns:
            for match in re.finditer(pat, content, flags=re.IGNORECASE):
                grp = match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1)
                if grp and "*" not in grp:
                    routes.append(grp)
        return routes

    def cleanup(self) -> None:
        if self.temp_path and self.temp_path.exists():
            try:
                shutil.rmtree(self.temp_path, ignore_errors=True)
                self.log(f"Cleaned up temporary directory: {self.temp_path}")
            except Exception as e:
                print("Failed to cleanup temp directory:", str(e))
