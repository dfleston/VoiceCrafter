# VoiceCrafter Quickstart Guide

This rapid guide gets you writing, editing, and training your `style_agent` immediately.

## 1. Environment Setup

VoiceCrafter supports **Anthropic**, **OpenAI**, **Gemini**, and **Ollama** (Local).

1. Open your terminal in the `voicecrafter` project.
2. Install the core requirements:
   ```bash
   pip install -r requirements.txt
   ```
   *(If you want to use OpenAI or Gemini, also run `pip install openai` or `pip install google-generativeai` respectively).*
3. Create a `.env` file for your API keys:
   ```bash
   touch .env
   ```
4. Add your preferred API keys and define your primary provider inside the `.env` file:
   ```env
   PROVIDER=gemini # or "anthropic", "openai", "ollama"
   ANTHROPIC_API_KEY=your-anthropic-key
   OPENAI_API_KEY=your-openai-key
   GEMINI_API_KEY=your-gemini-key
   ```

## 2. Choosing Your Model 

In `config.py`, under the `PROVIDER_CONFIGS` dictionary, you define the EXACT model for each provider your `.env` connects to. For example, for Gemini:
```python
    "gemini": {
        "model": "gemini-2.5-flash", # You can change this to "gemini-1.5-pro", etc.
        "max_tokens": 4096,
    },
```

## 3. Your First Draft (The Watcher Workflow)

The easiest way to integrate VoiceCrafter into your flow is to use the **watcher**. The agent outputs a markdown file, you edit it directly in your IDE, and upon saving, the agent automatically "learns" from your edits.

1. Create a folder to hold your work:
   ```bash
   mkdir drafts
   ```
2. Open a separate terminal and start the watcher:
   ```bash
   python main.py watch drafts/
   ```
   *(Leave this running in the background).*
3. Generate your first draft:
   ```bash
   python main.py write-file --intent "Client Update Email" --brief "Tell the client the new UI is finished and ask for their review." --dir drafts/
   ```
   or more beautifully wriiten
   ```bash
   python main.py write-file \
   --intent "Article for personal site/Blog" \
   --brief "Thoughts on the construction of a federated blockchain for Africa" \
   --dir drafts/ \
   --docs "/Users/leston/code/Brain/Macro/La nueva realidad. Una dirección..md"
   ```


## 4. Editing and Learning 🧠

Once the command above completes, look inside your `drafts/` folder. You will find a new `.md` file!

1. Open it. At the top is the "frontmatter" (metadata for the agent). Below `---` is the generated draft.
2. The agent's native tone might be generic. **Rewrite the draft the way YOU would naturally write it.**
3. Save the file.
4. Check your watcher terminal. It noticed the file changed! It will ask if you want to submit it as a finalized pair. Type `y`.

**That's it!** The agent has recorded its original draft vs your final edit, and calculated a mathematical score representing how heavily you changed it.

## 5. Building the Profile

VoiceCrafter needs **2 pairs** (by default in `config.py`) to confidently map a pattern.

1. Repeat Step 3 and 4 once more with the same intent ("Client Update Email"), but a different brief.
2. Submit your edited draft.
3. The agent notices you hit the minimum pair threshold. It runs its **Inference Engine** to distill your stylistic quirks into concrete rules.

Next time you draft a "Client Update Email", it automatically injects those rules into its prompt. You'll find you need to edit the draft far less!

## Useful Commands Checklist
- `python main.py stats`: Review system health and learning progress.
- `python main.py profiles`: Print all your inferred stylistic rules.
- `python main.py pairs`: List all draft/edit instances.
