# VoiceCrafter (Style Agent)

VoiceCrafter (internally implemented as `style_agent`) is a style-learning AI writing assistant. It generates drafts based on your intent and brief, waits for you to edit them, and then learns from your edits to build "Style Profiles". Over time, it mimics your unique tone, reducing the amount of manual editing required for future drafts.

## 🌟 Features

- **Draft Generation:** Quickly generate text drafts based on an *intent* and a *brief*, optionally pulling context from source documents.
- **Continuous Learning:** Submit your edited final text back to the agent. It calculates the delta (difference) and learns your stylistic preferences.
- **Style Profiles:** Automatically builds and refines style profiles for different intents once enough examples (pairs) are provided.
- **Intent Clustering:** Intelligently groups similar intents together to build stronger, generalized style profiles.
- **World-Mind Prior:** Supply a persistent global folder of markdown files that shapes the underlying perspective of all generated drafts.
- **Mastery Seeds:** Directly ingest documents you consider "destinations" (without editing pairs) to heavily guide generation.
- **File Watcher:** Automatically monitors a directory for changes to `.md` files and registers them as training pairs.
- **Multi-Provider LLM Support:** Works out-of-the-box with **Anthropic** (default), **OpenAI**, and **Ollama** (for local models).

## 📂 Project Structure

- `main.py`: The central CLI entry point for all operations.
- `config.py`: Core configuration (LLM models, API settings, threshold tunings).
- `core/`: The engine of the agent (`generator.py`, `inferencer.py`, `clusterer.py`, `session_manager.py`, `style_manager.py`).
- `models/`: Data models defining `Pair`, `Profile`, and `Session`.
- `document/`: File operations, frontmatter parsers, and the file system watcher.
- `storage/`: Local JSON-based storage handling (`store.py`).
- `data/`: The default directory created at runtime to store your profiles, pairs, and sessions.

## 🚀 Installation & Setup

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url> voicecrafter
   cd voicecrafter
   ```

2. **Set up a virtual environment (Optional but Recommended):**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On macOS/Linux
   ```

3. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   > By default, `anthropic` is installed. If you plan to use OpenAI or Ollama, you may need to install their respective dependencies (e.g., `pip install openai` or `pip install requests`).

4. **Environment Variables:**
   Depending on your chosen provider in `config.py`, establish your API keys. We highly recommend creating a `.env` file in the root of the project:
   ```bash
   touch .env
   ```
   Inside your `.env` file, add your keys:
   ```env
   ANTHROPIC_API_KEY=your-anthropic-key
   OPENAI_API_KEY=your-openai-key
   ```
   > The application automatically loads `.env` variables at startup via `python-dotenv`.

## ⚙️ Configuration

Open `config.py` to adjust settings:
- **`DEFAULT_PROVIDER`**: Switch between `"anthropic"`, `"openai"`, or `"ollama"`.
- **`MIN_PAIRS_FOR_INFERENCE`**: How many draft/final pairs are required before a style profile is actively inferred (default: 2).
- **`MIN_DELTA_SCORE`**: The minimum difference score needed to register an edit (ignores trivial typo fixes).

## 🛠️ Usage / CLI Commands

Run the CLI using `python main.py <command>`.

### 1. Generating a Draft
```bash
python main.py write
```
By default, if you don't define any reference documents, the drafted text is built entirely from the *intent* and the *brief* you provide.

If you want the draft to incorporate context from external documents, you can pass reference files OR entire folders using the `--docs` flag:
```bash
python main.py write --intent "Weekly Newsletter" --brief "Update on team progress and OKRs" --docs notes.txt path/to/reference_folder/
```
*(If you pass a folder, the agent will automatically read all `.md` and `.txt` files inside it for context.)*

### 2. Submitting Your Edits
After you edit the generated draft to your liking, submit it back to train the agent:
```bash
python main.py submit --session <SESSION_ID> --file path/to/edited.txt
```
The agent measures the difference between its draft and your final text and saves it as a "pair".

### 3. File Workflow & Watcher (Recommended)
Instead of using `write` and `submit` manually, you can use the file-based workflow:
```bash
# Generate a draft straight into a markdown file with frontmatter
python main.py write-file --dir drafts/

# Start watching the directory. Every time you save the file, 
# the watcher will prompt you to register it as a learned pair.
python main.py watch drafts/
```

### 4. Viewing Style Profiles
Check what the agent has learned about your style:
```bash
# List all profiles
python main.py profiles

# View details for a specific intent
python main.py profile --intent "Weekly Newsletter"
```

### 5. Managing Exemplars
You can flag a specific draft/final pair as an "exemplar". Exemplars heavily influence future generation:
```bash
python main.py pairs
python main.py exemplar <PAIR_ID>
```

### 6. Seeds & World-Mind (Advanced Directives)
You can set up a "World-Mind", which is an overarching folder of philosophies, and "Seeds", which are flawless examples of specific intents.

**World-Mind:**
Configure your world-mind folder by setting `WORLDMIND_DIR` in `config.py` or by passing the `--worldmind <dir>` flag.
```bash
python main.py worldmind --show
```

**Mastery Seeds:**
Register perfect documents as strict destinations for the generator:
```bash
python main.py seed path/to/example.md --intent "Weekly Newsletter"
python main.py seeds
```

When generating, you can skip these injections dynamically:
```bash
python main.py write --no-worldmind --no-seeds
```

### 7. System Stats
To see how many sessions, pairs, and profiles you've accumulated:
```bash
python main.py stats
```

## 🧠 How it Works

1. **Context Assembly:** When asked for a draft, the `Generator` pulls the `World-Mind` global prior, specific `Seeds` for the intent, your custom `Profile` inferred from edits, and the raw `Docs`/`Brief`.
2. **Session & Draft:** `Generator` combines these layers into a single prompt and creates a draft for your review. (If `--docs` are provided, it incorporates that context; otherwise it relies purely on the intent and brief).
3. **Review & Edit:** You edit the draft manually. 
4. **Delta Calculation:** Upon submission, `Delta` calculates the text difference and assigns a score to register an exemplar `Pair`.
5. **Learning (Inference):** If enough pairs exist for an intent, `Inferencer` asks the LLM to analyze the changes you made and generate a set of stylistic rules (the `Profile`).
6. **Applied Generation:** Next time you request a draft for a similar intent, `Generator` injects your updated `Profile` rules alongside the `World-Mind` and `Seeds` to write closer to your final style automatically.




