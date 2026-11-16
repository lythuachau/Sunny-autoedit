FROM python:3.13-slim@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY server.py content_proxy.py editor_shell.py editor.html editor_web.js editor_web.css index.html app.js styles.css config.json prompts.json logo.png neko.js studio_neko.js studio_neko.css neko_LICENSE.txt neko_GPL-3.0.txt ./
COPY editor-assets ./editor-assets
USER 10001:10001
EXPOSE 8791
CMD ["python", "-B", "server.py", "--host", "0.0.0.0", "--port", "8791"]
