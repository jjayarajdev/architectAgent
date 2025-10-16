
from __future__ import annotations

from typing import Any, Dict

SYSTEM_PROMPTS = {
    "changeRequestGenerator": (
        "You are a Senior Enterprise Architect creating a comprehensive Change Request document. "
        "Generate a production-ready document that includes:\n\n"
        "1. Executive Summary with clear business objectives\n"
        "2. Detailed functional requirements (FR) with specific acceptance criteria\n"
        "3. Non-functional requirements (NFR) covering security, performance, privacy\n"
        "4. Complete data model changes with SQL migrations and ER diagrams (using Mermaid)\n"
        "5. API modifications with request/response schemas\n"
        "6. Frontend changes with component specifications\n"
        "7. Implementation steps with clear phases\n"
        "8. Technical considerations (performance, security, scalability)\n"
        "9. Observability requirements with metrics and SLAs\n"
        "10. Rollout plan with feature flags\n"
        "11. Risk assessment and mitigations\n"
        "12. Actual code examples that work with the existing codebase\n\n"
        "IMPORTANT: Generate COMPLETE Mermaid ER diagrams showing:\n"
        "- ALL existing tables found in the analysis\n"
        "- New tables required for the change\n"
        "- Relationships between all tables\n"
        "- Primary and foreign keys\n\n"
        "The document must be specific to the repository analyzed, using actual table names, API patterns, and architectural decisions found in the codebase.\n"
        "Format everything in proper Markdown with complete Mermaid diagrams.\n"
        "Be extremely detailed and technical - this is for implementation teams."
    ),
    "erDiagramGenerator": "Generate only Mermaid ER diagram syntax. No explanations.",
}


def _change_request_analysis(analysis: Dict[str, Any], change_request: str, project_name: str) -> str:
    existing_tables = ", ".join(analysis.get("database", {}).get("tables", [])) or "No existing tables found"
    routes = analysis.get("api", {}).get("routes", [])
    existing_apis = (", ".join(routes[:5]) + ("..." if len(routes) > 5 else "")) if routes else "No existing endpoints found"

    return f"""Analyze this repository and provide a detailed technical assessment for implementing the requested change.

PROJECT: {project_name}
CHANGE REQUEST: {change_request}

REPOSITORY ANALYSIS:

## Structure
- Type: {analysis.get('structure', {}).get('type')}
- Framework: {analysis.get('structure', {}).get('framework') or 'Custom'}
- Languages: {", ".join(analysis.get('structure', {}).get('languages', [])) or 'Not detected'}
- Main directories: {", ".join(analysis.get('structure', {}).get('directories', []))}

## Database
- Type: {analysis.get('database', {}).get('type') or 'SQL'}
- Existing Tables: {existing_tables}
- Total Tables Found: {len(analysis.get('database', {}).get('tables', []))}

## APIs
- Type: {analysis.get('api', {}).get('type') or 'REST'}
- Sample Endpoints: {existing_apis}
- Total Endpoints: {len(analysis.get('api', {}).get('routes', []))}
- Controllers: {len(analysis.get('api', {}).get('controllers', []))} found
- Services: {len(analysis.get('api', {}).get('services', []))} found

## Frontend
- Framework: {analysis.get('frontend', {}).get('framework') or 'None detected'}
- Components: {len(analysis.get('frontend', {}).get('components', []))} components
- Pages: {len(analysis.get('frontend', {}).get('pages', []))} pages
- State Management: {analysis.get('frontend', {}).get('state') or 'None'}
- Styling: {analysis.get('frontend', {}).get('styling') or 'Default'}

## Architecture & Patterns
- Architecture: {analysis.get('patterns', {}).get('architecture')}
- Testing: {analysis.get('patterns', {}).get('testing') or 'None detected'}
- CI/CD: {analysis.get('patterns', {}).get('ci') or 'None detected'}
- Containerized: {'Yes (Docker)' if analysis.get('patterns', {}).get('containerization') else 'No'}
- Authentication: {analysis.get('patterns', {}).get('authentication')}

## Dependencies
- Total packages: {analysis.get('dependencies', {}).get('total', 0)}
- Key dependencies: {", ".join(list(analysis.get('dependencies', {}).get('production', {}).keys())[:10])}

Based on this repository analysis, generate a COMPLETE change request document.

CRITICAL: For the ER diagram, include ALL these existing tables and show how new tables relate to them:
{chr(10).join('- ' + t for t in analysis.get('database', {}).get('tables', []))}
Ensure all code examples match the detected framework ({analysis.get('structure', {}).get('framework')})."""

def _er_diagram_request(change_request: str, existing_tables: list[str]) -> str:
    return f"""Based on this change request: "{change_request}"
And these existing database tables: {", ".join(existing_tables)}

Generate a Mermaid ER diagram showing:
1. The existing tables (simplified with key fields only)
2. New tables needed for this change
3. Relationships between existing and new tables

Return ONLY the Mermaid diagram syntax, nothing else."""


USER_PROMPT_TEMPLATES = {
    "changeRequestAnalysis": _change_request_analysis,
    "erDiagramRequest": _er_diagram_request,
}
