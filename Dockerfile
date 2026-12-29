FROM python:3.13-slim
WORKDIR /bench
COPY amrtest/ amrtest/
COPY scenarios/ scenarios/
COPY tests/ tests/
COPY examples/ examples/
USER 65532:65532
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python","-m","unittest","discover","-s","tests","-v"]
