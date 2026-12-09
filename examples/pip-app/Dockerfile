ARG PYTHON_VERSION=3.13
FROM python:${PYTHON_VERSION}-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pyproject.toml .
COPY app ./app
RUN pip install --no-cache-dir --no-deps .
CMD ["python", "-c", "from app.checks import main; main()"]
