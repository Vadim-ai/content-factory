FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir openpyxl
COPY ecar_factory /app/ecar_factory
EXPOSE 8080
ENV ECAR_FACTORY_SECRET=change-me-on-hixx
CMD ["python3", "ecar_factory/app.py", "--host", "0.0.0.0", "--port", "8080"]
