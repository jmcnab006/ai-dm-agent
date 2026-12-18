# D&D 5e AI Dungeon Master (CLI)

A stateful, tool-calling AI agent that runs structured D&D 5e adventures in the terminal.

## Setup
1. `python -m venv .venv && source .venv/bin/activate` (or `.venv\Scripts\activate` on Windows)
2. `pip install -r requirements.txt`
3. Export your API key: `export OPENAI_API_KEY="sk-..."`
4. Run the game: `python main.py`

# D&D 5e AI Dungeon Master (CLI)

A stateful, tool-calling AI Dungeon Master built in Python with **Textual**, **Rich**, **Pydantic**, and the **OpenAI SDK**.

It runs structured D&D 5e adventures in a split-screen terminal interface—keeping your party stats and turn-by-turn combat initiative pinned at the top while storytelling scrolls in selectable boxes above a fixed bottom prompt.

---

## Project Structure

```text
dnd-ai-dm/
├── .gitignore
├── README.md
├── requirements.txt
├── main.py                  # Split-screen Textual UI, DM prompt, & session loop
├── state_manager.py         # Pydantic models, JSON persistence, & chat history
├── tools.py                 # Deterministic 5e combat, initiative, HP, & item tools
├── parse_adventure.py       # Converts Markdown/PDF 5e modules into adventure.json
├── validate_adventure.py    # Graph & overview validator for parsed adventures
└── data/
    ├── adventure.json       # Parsed overview (backstory/goals) & room nodes
    ├── party.json           # Live character sheets, active room, & combat state
    ├── party_template.json  # Clean backup copy of starting characters (optional)
    └── session_history.json # Auto-saved conversation log for resuming sessions
