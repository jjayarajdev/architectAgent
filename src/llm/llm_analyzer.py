
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

try:
    from openai import OpenAI  # new SDK
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore

from src.prompts.system_prompts import SYSTEM_PROMPTS, USER_PROMPT_TEMPLATES


class LLMAnalyzer:
    def __init__(self, api_key: str, *, model: Optional[str] = None, max_tokens: Optional[int] = None,
                 temperature: Optional[float] = None, verbose: bool = False, retry_attempts: int = 3, retry_delay_ms: int = 1000) -> None:
        if OpenAI is None:
            raise RuntimeError("openai package is required. Install with `pip install openai`")
        self.openai = OpenAI(api_key=api_key)
        self.model = model or "gpt-4o"
        self.max_tokens = max_tokens or 16000
        self.temperature = 0.7 if temperature is None else temperature
        self.verbose = verbose
        self.retry_attempts = retry_attempts
        self.retry_delay_ms = retry_delay_ms

    def log(self, message: str, data: Any = None) -> None:
        if self.verbose:
            print(f"[LLMAnalyzer] {message}")
            if data is not None:
                print(data)

    async def _call_llm_with_retry(self, system_prompt: str, user_prompt: str, task_name: str) -> str:
        attempt = 1
        while attempt <= self.retry_attempts:
            try:
                self.log(f"Attempt {attempt}: Generating {task_name}...")
                resp = self.openai.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                )
                content = resp.choices[0].message.content  # type: ignore[attr-defined]
                if not isinstance(content, str):
                    content = str(content)
                self.log(f"Successfully generated {task_name} ({len(content)} characters)")
                return content
            except Exception as e:
                self.log(f"Attempt {attempt} failed: {e}")
                if attempt == self.retry_attempts:
                    raise RuntimeError(f"Failed to generate {task_name} after {self.retry_attempts} attempts: {e}")
                delay = (self.retry_delay_ms * (2 ** (attempt - 1))) / 1000.0
                await asyncio.sleep(delay)
                attempt += 1
        # Should not reach
        raise RuntimeError("LLM retry loop exhausted unexpectedly")

    async def generate_change_request(self, analysis: Dict[str, Any], change_request: str, project_name: str) -> str:
        user_prompt = USER_PROMPT_TEMPLATES["changeRequestAnalysis"](analysis, change_request, project_name)
        return await self._call_llm_with_retry(SYSTEM_PROMPTS["changeRequestGenerator"], user_prompt, "change request")

    async def generate_er_diagram(self, change_request: str, existing_tables: list[str]) -> str:
        user_prompt = USER_PROMPT_TEMPLATES["erDiagramRequest"](change_request, existing_tables)
        return await self._call_llm_with_retry(SYSTEM_PROMPTS["erDiagramGenerator"], user_prompt, "ER diagram")

    async def analyze_code_quality(self, code_snippet: str, language: str = "javascript") -> str:
        system_prompt = f"""You are a code quality analyst. Analyze the provided {language} code for:
- Security vulnerabilities
- Performance issues
- Best practice violations
- Potential bugs
Provide specific, actionable recommendations."""
        user_prompt = f"Analyze this {language} code:\n\n```{language}\n{code_snippet}\n```"
        return await self._call_llm_with_retry(system_prompt, user_prompt, "code quality analysis")

    async def generate_implementation_plan(self, analysis: Dict[str, Any], requirement: str) -> str:
        system_prompt = """You are a technical architect creating an implementation plan. Based on the repository analysis and requirement, create a detailed plan including:
1. Development phases with clear milestones
2. Technical tasks breakdown
3. Dependencies and prerequisites
4. Risk mitigation strategies
5. Testing approach
6. Rollout strategy"""
        user_prompt = f"""Repository: {analysis.get('structure', {}).get('framework') or 'Custom'} {analysis.get('structure', {}).get('type')} application
Database: {analysis.get('database', {}).get('type')} with {len(analysis.get('database', {}).get('tables', []))} tables
API: {analysis.get('api', {}).get('type')} with {len(analysis.get('api', {}).get('routes', []))} endpoints

Requirement: {requirement}

Create a detailed implementation plan."""
        return await self._call_llm_with_retry(system_prompt, user_prompt, "implementation plan")

    async def generate_test_strategy(self, analysis: Dict[str, Any], change_request: str) -> str:
        system_prompt = """You are a QA architect. Create a comprehensive test strategy including:
- Unit test requirements
- Integration test scenarios
- E2E test cases
- Performance test criteria
- Security test requirements
Format as actionable test cases with clear acceptance criteria."""
        user_prompt = f"""Application Type: {analysis.get('structure', {}).get('framework') or analysis.get('structure', {}).get('type')}
Testing Framework: {analysis.get('patterns', {}).get('testing') or 'None detected'}
Change Request: {change_request}

Generate a complete test strategy."""
        return await self._call_llm_with_retry(system_prompt, user_prompt, "test strategy")
