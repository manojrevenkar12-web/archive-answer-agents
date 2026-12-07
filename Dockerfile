# The agent container for Amazon Bedrock AgentCore Runtime (arm64, listens on 8080).
FROM --platform=linux/arm64 public.ecr.aws/docker/library/python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src src
COPY configs configs
RUN pip install --no-cache-dir ".[runtime]"
EXPOSE 8080
CMD ["python", "-m", "aaa.runtime.agentcore_app"]
