# Sales Intelligence + SEO Audit agent teams (Google ADK dev UI) served at /agents/adk behind the NOVARQ gateway.
FROM node:22-bookworm-slim AS node

FROM python:3.12-slim
# Node 22.18+ for the Firecrawl MCP server the SEO Audit team starts (pinned, so nothing downloads at run time).
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && npm install -g firecrawl-mcp@3.47.0 && npm cache clean --force
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOME=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && useradd -r -u 10001 -d /data agent && mkdir -p /data && chown agent /data
COPY agents /app/agents
USER agent
WORKDIR /data
EXPOSE 8000
# Usage-data sharing with Google stays off (the dev UI would otherwise ask every new visitor).
CMD ["sh", "-c", "adk telemetry disable >/dev/null 2>&1; exec adk web --host=0.0.0.0 --port=8000 --url_prefix=/agents/adk /app/agents"]
