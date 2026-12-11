# Going Live with AIIN & AIIN Clinical (MedGemma Open-Source)

AIIN runs 100% locally out of the box AND ships with production deployment configs so a wider global audience can access `/`, `/clinical`, `/portal`, `/onboard`, `/embed`, and `/social-toolkit` over HTTPS.

---

## Option 1 — Instant Public HTTPS Link From Your Workstation (Zero Cost, 30 Seconds)
1. Start AIIN locally (`start_aiin.bat` or `start_aiin.ps1`) so port `8080` is listening.
2. Expose port `8080` via an HTTPS tunnel:
   - **Cloudflare Quick Tunnel (Recommended — No interstitial page):**
     ```powershell
     cloudflared tunnel --url http://127.0.0.1:8080
     ```
   - **OpenSSH Reverse Tunnel (Built into Windows — Zero Install):**
     ```powershell
     ssh -R 80:127.0.0.1:8080 nokey@localhost.run
     ```
3. Paste the generated `https://...` URL into **Web & Media Share → Public Base URL** so all embed snippets, `/portal` links, `/clinical` links, and **Instagram / LinkedIn Social Toolkit** graphics stamp your live domain automatically!

---

## Option 2 — Permanent 24/7 Cloud Hosting (Render / Fly.io / Railway / Docker VPS)

### Deploy on Render.com (Blueprint Ready)
1. Push this folder to a GitHub repository.
2. Go to Render → **New + → Blueprint** and select the repo (`render.yaml` is preconfigured with a 10 GB persistent disk at `/app/data` and `/healthz`).

### Deploy on Fly.io
```bash
fly launch --copy-config --no-deploy
fly volumes create aiin_data --size 10
fly deploy
```

### Deploy on Any VPS / Cloud GPU Server with Docker Compose
```bash
# Core AIIN + AIIN Clinical
docker compose up -d --build

# Include local Ollama sidecar for open-source MedGemma
docker compose --profile medgemma up -d --build
docker exec -it aiin-medgemma-ollama ollama pull alibayram/medgemma:4b
```

---

## Option 3 — Connecting Open-Source MedGemma GPU Server to AIIN Clinical
Deploy Google's open-source MedGemma (`google/medgemma-4b-it` or `google/medgemma-27b-text-it`) on any GPU host (RunPod, Modal, GCP L4/A100, or on-premise GPU) with vLLM:
```bash
vllm serve google/medgemma-4b-it --host 0.0.0.0 --port 8001 --dtype bfloat16
```
Then open `/clinical` → **MedGemma Runtime** tab (or set `AIIN_MEDGEMMA_API_URL=https://your-gpu-host:8001`) to route all clinical queries over your uploaded medical documents directly through open-source MedGemma.
