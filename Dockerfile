FROM python:3.11-slim
WORKDIR /app
COPY residualdesk /app/residualdesk
COPY pilot /app/pilot
COPY tests /app/tests
COPY cases /app/cases
COPY requirements.txt /app/requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-B", "pilot/desk.py"]
CMD ["--help"]
