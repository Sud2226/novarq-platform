# Agent Lab (proof of concept)

Four agents from [Shubhamsaboo/awesome-llm-apps](https://github.com/Shubhamsaboo/awesome-llm-apps)
(commit `4e7cb56`, Apache License 2.0, see `LICENSE-awesome-llm-apps`), hosted on the NOVARQ server
behind platform sign-in at `/agents`. Access needs the **agents** grant (super admins have it).

| Path | Agent | Upstream folder | Keys |
|---|---|---|---|
| `/agents/outreach/` | Email GTM Outreach (Agno, Streamlit) | `advanced_ai_agents/multi_agent_apps/ai_email_gtm_outreach_agent` | OPENAI_API_KEY, EXA_API_KEY |
| `/agents/adk/` → *sales_intelligence* | Sales Intelligence battle cards (Google ADK) | `advanced_ai_agents/multi_agent_apps/agent_teams/ai_sales_intelligence_agent_team` | GOOGLE_API_KEY |
| `/agents/adk/` → *seo_audit* | SEO Audit team (Google ADK + Firecrawl MCP) | `advanced_ai_agents/multi_agent_apps/agent_teams/ai_seo_audit_team` | GOOGLE_API_KEY, FIRECRAWL_API_KEY |
| `/agents/voice/` | Customer Support Voice (OpenAI Agents SDK, Qdrant, Streamlit) | `voice_ai_agents/customer_support_voice_agent` | OPENAI_API_KEY, FIRECRAWL_API_KEY |

## Switch it on

```bash
sudo bash /opt/novarq-platform/deploy/update.sh platform   # registry entry + /agents gateway routes
sudo bash /opt/novarq-platform/deploy/update.sh agents     # first run creates deploy/env/agents.env
sudo nano /opt/novarq-platform/deploy/env/agents.env        # add the keys you have
sudo bash /opt/novarq-platform/deploy/update.sh agents     # builds, starts, adds the tile to the launcher
```
Undo: `sudo bash deploy/rollback.sh agents` (switches it off when there's no earlier version; volumes are kept).

## Changes from upstream (kept small, marked `NOVARQ:` in the code)
- Server keys from `deploy/env/agents.env` are used without being put in the page. Upstream pre-filled password
  fields with them, which sends the keys to every visitor's browser. Without a server key the field still appears.
- Voice agent: Qdrant defaults to the private `agents-qdrant` container (no key); fastembed models cache in the volume.
- SEO Audit: uses the image's pinned `firecrawl-mcp` (3.47.0) instead of downloading it with `npx -y` on every run.
- Streamlit runs with `--server.baseUrlPath`, ADK with `--url_prefix`, so all of it lives under `/agents`.

## Limits of a proof of concept
- The ADK web UI is Google's development UI; sessions are in memory and reset when the container restarts.
- One process serves every signed-in user. If a user types a key into the Outreach page (no server key set), that
  key is set for the whole process until restart, so set keys on the server instead.
- Models are the upstream defaults (Gemini 3 previews, OpenAI `gpt-6.2-sol`); availability depends on your accounts.
- Memory caps: outreach 512 MB, ADK 768 MB, voice 1 GB, Qdrant 512 MB.
