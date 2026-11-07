# AI machine setup (real AI + real speech)

This guide turns on the **real** AI and speech-to-text on a powerful machine. The server code is already written; this is only setup.

Until you do this, the server runs with `LLM_PROVIDER=fake`. That means there is no AI model, and every feature uses its simple fallback:
- **Kahani:** questions come from a fixed bank.
- **Kaabil Card:** skills are found by word matching.
- **Future Self:** answers are template sentences.

## What runs where

| Piece | Runs on | Setting |
|---|---|---|
| Kaabil server (FastAPI) | Laptop or the AI machine | `uvicorn app.main:app` |
| AI model (Ollama) | **GPU machine** | `LLM_PROVIDER=local`, `LLM_BASE_URL`, `LLM_MODEL` |
| Speech-to-text (faster-whisper) | **Inside the server process**, so run the server on the GPU machine for speed | `ASR_PROVIDER=local`, `ASR_MODEL`, `ASR_DEVICE` |
| Career matching (bge-m3) | Inside the server process | `EMBEDDING_PROVIDER=bge-m3` |

Simplest setup: run everything (server, Ollama and Whisper) on the one GPU machine, and point phones and the portal at it.

## What the GPU machine needs
- An NVIDIA GPU (8 GB or more of VRAM is comfortable for a 7B model plus Whisper turbo), and recent NVIDIA drivers with CUDA 12.
- Python 3.11, git, and ffmpeg (for decoding phone audio such as `.m4a`).
- About 15 GB of free disk for the models.

## Step 1: Get the code
```bash
git clone https://github.com/manusingh090/kaabil
cd kaabil
pip install -e "server[dev,asr,ml]"
```
- `asr` installs faster-whisper.
- `ml` installs sentence-transformers for bge-m3.

If faster-whisper on GPU complains about cuDNN or cuBLAS, install the CUDA 12 runtime libraries; see the faster-whisper README section on GPU.

## Step 2: Install the AI model with Ollama
1. Install Ollama from https://ollama.com.
2. Pull a model. Try 2–3 and keep the best for Hindi and English. Candidates:
   ```bash
   ollama pull qwen2.5:7b
   ollama pull gemma2:9b
   ollama pull llama3.1:8b
   ```
3. Check that Ollama's OpenAI-compatible API answers:
   ```bash
   curl http://localhost:11434/v1/models
   ```

To let other machines on the network use it, start Ollama with `OLLAMA_HOST=0.0.0.0`.

vLLM also works, since the server speaks the OpenAI chat API. Point `LLM_BASE_URL` at vLLM's `/v1`.

## Step 3: Settings (`infra/.env`)
Copy `infra/.env.example` to `infra/.env` and set:
```
# AI
LLM_PROVIDER=local
LLM_BASE_URL=http://localhost:11434/v1     # or http://<gpu-machine-ip>:11434/v1
LLM_MODEL=qwen2.5:7b

# Speech-to-text
ASR_PROVIDER=local
ASR_MODEL=large-v3-turbo                   # small if the machine is slow
ASR_DEVICE=cuda                            # cpu on a machine without an NVIDIA GPU

# Career matching
EMBEDDING_PROVIDER=bge-m3
```
Everything else can stay at the dev defaults.

## Step 4: Load data and start the server
```bash
cd server
python -m scripts.seed --demo
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- `seed` loads `data/` and the demo district, and computes career embeddings.
- **The first speech request downloads the Whisper model** (about 1.6 GB for `large-v3-turbo`), so it is slow once.
- The first seed with bge-m3 downloads that model too (about 2 GB).

## Step 5: Run the smoke test
From another terminal (`server/` folder):
```bash
python -m scripts.ai_smoke_test --api http://localhost:8000 --audio path/to/hindi_clip.m4a
```
It signs in as a test student and walks the whole chain:
1. Speech to text
2. The Kahani next question
3. The Kaabil Card
4. Career suggestions
5. Future Self

For each step it prints the result, how long it took, and whether the **real AI** (`llm`) or a **fallback** produced it.

Leave out `--audio` to use the built-in sample Hindi story.

## What "working" looks like
- **Speech:** the Hindi text is right, and a 15-second clip takes about 1–2 s on a GPU.
- **Kahani:** `source: llm`, and the question follows up on what the student said.
- **Kaabil Card:** `source: llm`, and every skill's quote appears word for word in the story. The script checks this.
- **Careers:** 3 fits plus up to 2 wildcards.
- **Future Self:** `source: llm`, and every sentence cites a record id.

If a step shows a fallback (`question_bank`, `offline_tagger` or `template`), the AI call failed or returned bad JSON. Check the server log. The usual causes are a wrong `LLM_BASE_URL` or `LLM_MODEL`, Ollama not running, or a model too small to follow the JSON format.

## Choosing the model
Run the smoke test once per model (change `LLM_MODEL`, then restart the server) on the same 5–10 sample stories. Compare these, and note the winner in `CLAUDE.md`:
1. Are the Hindi questions natural?
2. Are the skills correct, and are the quotes real?
3. How fast is it?

## Known gaps
- Audio longer than 30 seconds is not split into chunks yet. Keep test clips under 30 s.
- The prompts in `server/app/prompts/` have only been tried with the fake AI, and will likely need tuning with real stories.
- The wages, training costs, durations and demand levels in `data/careers.csv` are **rough team estimates** so the demo has numbers. Before showing them to real students, workstream E must check them against official sources (DGT, NCS, PLFS) and update them.
