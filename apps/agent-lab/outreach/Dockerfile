# Email GTM Outreach Agent (Streamlit) served at /agents/outreach behind the NOVARQ gateway.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOME=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && useradd -r -u 10001 -d /data agent && mkdir -p /data && chown agent /data
COPY ai_email_gtm_outreach_agent.py .
USER agent
WORKDIR /data
EXPOSE 8501
CMD ["streamlit", "run", "/app/ai_email_gtm_outreach_agent.py", "--server.port=8501", "--server.address=0.0.0.0", \
     "--server.baseUrlPath=agents/outreach", "--server.headless=true", "--browser.gatherUsageStats=false"]
