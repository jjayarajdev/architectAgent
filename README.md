
# EA Generator (FastAPI)

A Python/FastAPI port of your Node.js EA Generator stack.

## Project Layout
```
ea_generator_fastapi/
├─ app/
│  └─ main.py
├─ src/
│  ├─ analyzers/
│  │  ├─ repository_analyzer.py
│  │  └─ optimized_repository_analyzer.py
│  ├─ generators/
│  │  └─ ea_generator.py
│  ├─ llm/
│  │  └─ llm_analyzer.py
│  └─ prompts/
│     └─ system_prompts.py
├─ web-ui/
│  └─ dist/          # served in production
├─ requirements.txt
├─ .env.example
└─ README.md
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env  # add your OpenAI key
uvicorn app.main:app --host 0.0.0.0 --port 3000
```

### Generate
POST `/api/generate` with JSON:
```json
{
  "repositoryUrl": "https://github.com/you/repo",
  "changeRequest": "Add feature X",
  "generateImplementationPlan": false,
  "generateTestStrategy": false,
  "generateERDiagram": true
}
```
