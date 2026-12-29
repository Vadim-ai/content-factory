FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir openpyxl
COPY ecar_factory /app/ecar_factory
COPY conveyor_v2 /app/conveyor_v2
COPY Интеграции/ozon_dict.py /app/Интеграции/ozon_dict.py
COPY Интеграции/learn.py /app/Интеграции/learn.py
COPY ["Специалист по формированию выгрузок excel для МП/Автомобиль_22.10.2026.xlsx", "/app/Специалист по формированию выгрузок excel для МП/Автомобиль_22.10.2026.xlsx"]
COPY ["Специалист по формированию выгрузок excel для МП/22.10.2026_07.02_Автомобили новые.xlsx", "/app/Специалист по формированию выгрузок excel для МП/22.10.2026_07.02_Автомобили новые.xlsx"]
COPY ["Специалист по формированию выгрузок excel для МП/Справочник Ozon/ozon_dict.json", "/app/Специалист по формированию выгрузок excel для МП/Справочник Ozon/ozon_dict.json"]
EXPOSE 8080
CMD ["python3", "ecar_factory/app.py", "--host", "0.0.0.0", "--port", "8080"]
